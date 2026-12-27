#!/bin/bash
# Mac only. Inspect and reuse the named server backup. Never create a new dump.
set -euo pipefail
umask 077
kit=$(cd "$(dirname "$0")" && pwd)
name=${1:-backup-islm5s6s}
[[ "$name" =~ ^backup-[A-Za-z0-9_-]+$ ]]
base="$HOME/VortexRecovery"
dest="$base/$name"
trap 'echo "STOP: recovery incomplete. Keep existing copies private. Do not cut over." >&2' ERR
for tool in initdb pg_ctl createdb pg_restore psql; do
    command -v "$tool" >/dev/null
done
[[ $(pg_restore --version | awk '{print int($3)}') -ge 16 ]]
read -r -p 'Trusted dump source and encrypted, private, unsynced Mac home? Type SAFE: ' ok
[[ $ok == SAFE ]] || exit 1
host=${VORTEX_RECOVERY_HOST:-}
if [[ -z $host ]]; then
    read -rs -p 'Trusted root SSH alias or root@host (hidden): ' host
    printf '\n'
fi
[[ $host =~ ^[a-zA-Z0-9][a-zA-Z0-9_@.:-]*$ ]]
opts=(-q -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o ClearAllForwardings=yes -o ForwardAgent=no -o ConnectTimeout=12)
if [[ -n ${VORTEX_CONTROL:-} ]]; then opts+=(-o "ControlPath=$VORTEX_CONTROL"); fi
proof=$(ssh "${opts[@]}" -T "$host" "exec /usr/bin/python3 -I -B - inspect-backup $name pipe" <"$kit/server.py")
[[ $proof =~ ^PROOF[[:space:]]([a-f0-9]{64})[[:space:]]([a-f0-9]{64})[[:space:]]([0-9]+)$ ]]
manifest=${BASH_REMATCH[1]}
signature=${BASH_REMATCH[2]}
echo "PASS protected server backup, checksums, database identity and schema. Age in hours: ${BASH_REMATCH[3]}"
if [[ ! -e $base ]]; then mkdir -m 700 "$base"; fi
[[ -d $base && ! -L $base && -O $base && $(stat -f %Lp "$base") == 700 ]]
if [[ ! -e $dest ]]; then
    partial=$(mktemp -d "$base/incoming.XXXXXXXX")
    scp "${opts[@]}" -rp "$host:/root/vortex-release/$name" "$partial/"
    [[ -d $partial/$name && ! -L $partial/$name && ! -e $dest && ! -L $dest ]]
    mv "$partial/$name" "$dest"
    rmdir "$partial"
fi
[[ -d $dest && ! -L $dest && -O $dest && $(stat -f %Lp "$dest") == 700 ]]
[[ -f $dest/SHA256SUMS && ! -L $dest/SHA256SUMS ]]
[[ $(shasum -a 256 <"$dest/SHA256SUMS" | awk '{print $1}') == "$manifest" ]]
VORTEX_EXPECTED_DATA="$signature" bash "$kit/drill.sh" "$dest"
echo 'PASS backup recovery and live comparison. No production changes.'
