#!/bin/bash
# Public smoke after owner opens traffic. No application credentials or writes.
set -euo pipefail
sha=${1:?Approved main SHA required}
[[ $sha =~ ^[a-f0-9]{40}$ ]]
cd "$HOME/vortex-review-07"
[[ $(git rev-parse origin/main) == "$sha" ]]
read -r -p 'Canonical frontend (APEX or WWW): ' host
case $host in
    APEX) site=https://emberlylife.net ;;
    WWW) site=https://www.emberlylife.net ;;
    *) exit 1 ;;
esac
api=https://api.emberlylife.net
status() {
    [[ $(curl -q -s --max-time 12 -o /dev/null -w '%{http_code}' "$1") == "$2" ]]
}
status "$api/" 200
status "$api/posts/" 401
echo 'PASS API and unauthenticated rejection'
for path in index.html js/bootstrap.js js/app.js js/config.js views/auth.html views/home.html reset-password/index.html js/reset-password.js css/auth.css js/messages.js views/create.html images/auth-background.png; do
    case "$path" in
        index.html) url="$site/" ;;
        reset-password/index.html) url="$site/reset-password/" ;;
        images/*) url="$site/$path" ;;
        *) url="$site/$path?v=08-profile" ;;
    esac
    expected=$(git show "$sha:travelsocial/$path" | shasum -a 256)
    actual=$(curl -q -sf --max-time 12 "$url" | shasum -a 256)
    if [[ "$expected" != "$actual" ]]; then
        echo "STOP: unexpected body for $path. Check cache and edge transformations."
        exit 1
    fi
done
echo 'PASS HTTPS and 12 released assets. Complete browser canaries.'
