#!/bin/bash
# Run as an ordinary Mac user, with a dedicated encrypted local backup directory.
set -euo pipefail
umask 077
kit=$(cd "$(dirname "$0")" && pwd)
cd "${1:?Pass the path of the new backup directory}"
[[ $(stat -f %u .) == "$EUID" && $(stat -f %Lp .) == 700 ]]
[[ $EUID != 0 && -f app.dump && -f SHA256SUMS && -f counts.txt && -f roles.sql ]]
for f in app.dump SHA256SUMS counts.txt counts.sql roles.sql; do
    [[ -f $f && ! -L $f ]]
    [[ $(awk -v name="$f" '$2==name{n++} END{print n+0}' SHA256SUMS) == 1 ]]
done
[[ $(grep -Ec '^[a-f0-9]{64}  (app.dump|roles.sql|counts.txt|counts.sql)$' SHA256SUMS) == 4 ]]
[[ $(wc -l <SHA256SUMS) -eq 4 ]]
shasum -a 256 --check SHA256SUMS >/dev/null
for tool in initdb pg_ctl createdb pg_restore psql; do
    command -v "$tool" >/dev/null
done
[[ $(pg_restore --version | awk '{print int($3)}') -ge 16 ]]
# Never inherit connection targets, startup commands or a remote service.
while read -r key; do unset "$key"; done < <(compgen -e | grep '^PG' || true)
# Keep restored user data on the same protected volume as the backup.
tmp=$(mktemp -d "$PWD/drill.XXXXXXXX")
socket=$(mktemp -d /tmp/vortex-socket.XXXXXXXX)
export PGHOST="$socket"
export PGPORT=55491 PGUSER=drill PGDATABASE=drill
initdb -D "$tmp/pg" -U drill --auth-local=trust --auth-host=reject >"$tmp/init.log" 2>&1
# Do not let the temporary postmaster take ownership of the operator's terminal.
pg_ctl -D "$tmp/pg" -o "-c listen_addresses='' -k $socket -p 55491" -l "$tmp/server.log" -w start </dev/null >"$tmp/start.log" 2>&1
trap 'pg_ctl -D "$tmp/pg" -m fast -w stop </dev/null >"$tmp/stop.log" 2>&1 || { echo "STOP: check private drill cluster shutdown" >&2; exit 1; }' EXIT
createdb -h "$socket" -p 55491 -U drill drill
[[ $(psql -XAtqc 'show data_directory') == "$(cd "$tmp/pg" && pwd -P)" || $(psql -XAtqc 'show data_directory') == "$tmp/pg" ]]
pg_restore -w --no-owner --no-privileges --exit-on-error --single-transaction -d drill app.dump >"$tmp/restore.log" 2>&1
[[ $(psql -XAtqc 'select version_num from public.alembic_version') == 1a5ec1408e23 ]]
python3 -I -B - "$kit" <<'PY' >"$tmp/query.sql"
import runpy,sys
print(runpy.run_path(sys.argv[1]+'/server.py')['counts']())
PY
psql -XqAt -v ON_ERROR_STOP=1 -f "$tmp/query.sql" >"$tmp/actual" 2>"$tmp/check.log"
cmp -s counts.txt "$tmp/actual"
[[ $(psql -XAtqc "select count(*) from pg_constraint where not convalidated and connamespace='public'::regnamespace") == 0 ]]
echo "PASS: checksums, restore, head, 11 table counts and validated constraints. Private drill files retained."
if [[ -n ${VORTEX_EXPECTED_DATA:-} ]]; then
    python3 -I -B - "$kit" <<'PY'
import os,runpy,sys
signature = runpy.run_path(sys.argv[1]+'/server.py')['data_signature']
try:
    actual = signature(['psql','-XqAtw','-v','ON_ERROR_STOP=1','-d','drill'])
except Exception:
    sys.exit('STOP: could not verify restored contents')
if actual != os.environ['VORTEX_EXPECTED_DATA']:
    sys.exit('STOP: live data differs from the backup. Review later writes and recovery coverage.')
print('PASS all 11 application tables match the live comparison snapshot.')
PY
fi
