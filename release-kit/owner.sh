#!/bin/bash
# Run personally from the original Mac checkout. No Git or service cutover.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
[[ $# -le 1 ]] || { echo 'Usage: bash release-kit/owner.sh [backup-ID]'; exit 1; }
[[ -t 0 && -t 1 ]] || { echo "Use an interactive Mac terminal."; exit 1; }
read -rs -p 'Trusted SSH alias or root@host only (hidden): ' dest
printf '\n'
[[ $dest =~ ^[a-zA-Z0-9][a-zA-Z0-9_@.:-]*$ ]]
dir=$(mktemp -d /tmp/vortex-ssh.XXXXXXXX)
opts=(-q -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ClearAllForwardings=yes
      -o ForwardAgent=no -o ConnectTimeout=12 -o "ControlPath=$dir/control")
cleanup() {
    ssh "${opts[@]}" -O exit "$dest" >/dev/null 2>&1 || true
    rmdir "$dir" 2>/dev/null || true
}
trap cleanup EXIT
trap 'echo "STOP: step failed. No automatic retries or deployment." >&2' ERR
ssh "${opts[@]}" -MNf -o ControlPersist=10m "$dest"
VORTEX_RECOVERY_HOST="$dest" VORTEX_CONTROL="$dir/control" bash recover.sh "$@"
# No server writes above this line.
ssh "${opts[@]}" -T "$dest" 'exec /usr/bin/python3 -I -B - inventory' <server.py |
    awk '/^VORTEX: /{print; if ($0=="VORTEX: end") ok=1} END{exit !ok}'
echo 'Keep independent recovery access. Before closing direct PostgreSQL access:'
echo 'Test both pgAdmin connections. Use SSH tunnels for remote DBs, leave local development alone.'
echo 'Disconnect only the old direct clients. Account for scheduled jobs and other consumers.'
echo 'Confirm the source is trusted, backup point acceptable, existing API healthy and schema current.'
read -r -p 'All confirmed? Type ACCESS to stage tools and protect the server, or Enter to stop: ' answer
[[ $answer == ACCESS ]] || exit 0
remote=/root/vortex-release/kit-07
ssh "${opts[@]}" -T "$dest" 'set -eu
    cd /root/vortex-release
    test "$(id -u)" = 0
    test "$(stat -c %u:%a .)" = 0:700
    test ! -L kit-07
    if ! test -d kit-07; then mkdir -m 700 kit-07; fi
    test "$(stat -c %u:%a kit-07)" = 0:700'
for file in server.py switch.sh; do
    hash=$(shasum -a 256 <"$file" | awk '{print $1}')
    [[ $hash =~ ^[0-9a-f]{64}$ ]]
    ssh "${opts[@]}" -T "$dest" "set -euC; cd $remote
        umask 077
        test ! -L $file
        if ! test -e $file; then cat >$file; fi
        echo '$hash  $file' | sha256sum -c - >/dev/null" <"$file"
done
ssh "${opts[@]}" -t "$dest" "cd $remote && python3 -I -B server.py contain"
echo 'Reconnect both pgAdmin profiles and verify restricted 5432/8000 access including IPv6.'
echo 'Have a new runtime DB password and replacement Resend sending key ready.'
read -r -p 'Both work and credential steps approved? Type ROLE or Enter to stop: ' answer
[[ $answer == ROLE ]] || exit 0
ssh "${opts[@]}" -t "$dest" "cd $remote && python3 -I -B server.py role"
echo "PASS candidate settings prepared. No service switched. Continue at section 4 of RUN.md."
