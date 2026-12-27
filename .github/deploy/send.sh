#!/bin/bash
# The runner has OpenSSH. Passwords travel only through askpass and SSH stdin.
set -euo pipefail
umask 077
: "${PROD_HOST:?Missing PROD_HOST}" "${PROD_USERNAME:?Missing PROD_USERNAME}" "${PROD_PASSWORD:?Missing PROD_PASSWORD}"
[[ $PROD_HOST =~ ^[a-zA-Z0-9][a-zA-Z0-9.:-]*$ && $PROD_USERNAME =~ ^[a-zA-Z_][a-zA-Z0-9_-]*$ ]]
[[ $GITHUB_SHA =~ ^[a-f0-9]{40}$ && $PROD_PASSWORD != *$'\n'* ]]
# Automatic releases never apply database migrations.
if [[ $(git rev-parse "$GITHUB_SHA:alembic/versions") != 49a61c805214d78a479c82feae4c262426cc15d0 ]]; then
    echo 'Migration changes require a separate owner release.' >&2
    exit 1
fi
dir=$(mktemp -d)
trap 'rm -f "$dir/askpass" "$dir/site.tar"; rmdir "$dir"' EXIT
cat > "$dir/askpass" <<'ASK'
#!/bin/sh
printf '%s\n' "$PROD_PASSWORD"
ASK
chmod 700 "$dir/askpass"
export SSH_ASKPASS="$dir/askpass" SSH_ASKPASS_REQUIRE=force DISPLAY=:0

git archive --format=tar "$GITHUB_SHA" -- app travelsocial requirements.txt > "$dir/site.tar"
digest=$(sha256sum "$dir/site.tar" | cut -d' ' -f1)
# Keep the program out of the writable upload directory. Only the checked tar
# is read from it, in one operation, before unpacking any application bytes.
remote=$(python3 -I -B - "$digest" "$GITHUB_SHA" <<'PY'
import shlex, sys
from pathlib import Path
command = ["python3", "-I", "-B", "-c", Path(".github/deploy/install.py").read_text(), *sys.argv[1:]]
print("""set -eu
umask 077
IFS= read -r password
archive=$(mktemp)
trap 'rm -f "$archive"' EXIT
cat > "$archive"
if [ "$(id -u)" = 0 ]; then
    set --
else
    set -- sudo -k -S -p ''
fi
printf '%s\\n' "$password" | "$@" """ + shlex.join(command) + ' "$archive"')
PY
)
{ printf '%s\n' "$PROD_PASSWORD"; cat "$dir/site.tar"; } |
    ssh -F /dev/null -T -o BatchMode=no -o ConnectTimeout=15 -o NumberOfPasswordPrompts=1 \
        -o PreferredAuthentications=password -o StrictHostKeyChecking=yes \
        -o HostKeyAlgorithms=ssh-ed25519 -o HostKeyAlias=vortex-production -o UserKnownHostsFile="$PWD/.github/deploy/known_hosts" \
        -o GlobalKnownHostsFile=/dev/null -o LogLevel=ERROR \
        -l "$PROD_USERNAME" "$PROD_HOST" "$remote"
