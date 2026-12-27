#!/bin/bash
# Mac, from the repository. This command only reads remote state.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $(git branch --show-current) == vortex-upgrade ]]
[[ $(git rev-parse HEAD) == a4765a733e40fc845549378e6511959e70de79fd ]]
if current=$(GIT_TERMINAL_PROMPT=0 git ls-remote --exit-code origin refs/heads/main refs/heads/vortex-upgrade 2>/dev/null); then
    for branch in main vortex-upgrade; do
        live=$(printf '%s\n' "$current" | awk -v name="refs/heads/$branch" '$2==name {print $1}')
        if [[ $live == "$(git rev-parse "origin/$branch")" ]]; then
            echo "$branch: matches local tracking ref"
        else
            echo "$branch: changed. Hold merge preparation."
        fi
    done
else
    echo 'GitHub refs unknown. Verify before merge preparation.'
fi
for site in emberlylife.net api.emberlylife.net; do
    printf '%s ' "$site"
    curl -q -sI --max-time 10 -o /dev/null -w 'HTTP %{http_code}, TLS %{ssl_verify_result}\n' "https://$site/" || echo 'TLS/HTTP check failed'
done
if pg_restore --version 2>/dev/null | grep -Eq 'PostgreSQL\) (1[6-9]|[2-9][0-9])\.'; then
    echo 'Mac restore client: compatible major'
else
    echo 'Mac restore client: verify PostgreSQL 16+ is on PATH'
fi
read -rs -p 'Existing SSH alias or root@host (hidden): ' dest
printf '\n'
[[ "$dest" =~ ^[a-zA-Z0-9][a-zA-Z0-9_@.:-]*$ ]]
# No remote file, no password passed to the script, no agent forwarding or SSH config updates.
ssh -q -a -T -S none -o ClearAllForwardings=yes -o StrictHostKeyChecking=yes \
    -o UpdateHostKeys=no -o ConnectTimeout=10 "$dest" \
    'exec /usr/bin/python3 -I -B - inventory' <release-kit/server.py |
    awk '/^VORTEX: /{print; if ($0=="VORTEX: end") ok=1} END{if(!ok){print "STOP: incomplete report. Check the trusted root SSH session.";exit 1}}'
