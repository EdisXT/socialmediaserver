#!/bin/bash
# Mac. Package only the exact main revision approved after checks.
set -euo pipefail
umask 077
cd "$HOME/vortex-review-07"
sha=${1:?Supply the owner-approved, green main SHA}
[[ $sha =~ ^[a-f0-9]{40}$ && $(git rev-parse origin/main) == "$sha" ]]
[[ $(git ls-remote --exit-code origin refs/heads/main 2>/dev/null | cut -f1) == "$sha" ]]
[[ -z $(git status --porcelain) ]]
git diff --quiet HEAD "$sha" --
[[ -f .github/workflows/vortex-checks.yml && ! -e .github/workflows/build-deploy.yml ]]
[[ $(shasum -a 256 <.github/workflows/vortex-checks.yml | awk '{print $1}') == 0b484de3dee09f133b9d660032d93d8ccb166df1a38c0051e88ecfecebeb6344 ]]
# Require the actual post-merge check for this revision, including after a squash.
curl -q -fs --max-time 20 "https://api.github.com/repos/EdisXT/socialmediaserver/actions/workflows/vortex-checks.yml/runs?branch=main&event=push&head_sha=$sha&per_page=1" |
    python3 -I -B -c '
import json,sys
try:
    run = json.load(sys.stdin)["workflow_runs"][0]
    if (run["head_sha"],run["head_branch"],run["event"],run["status"],run["conclusion"],run["path"]) != (
        sys.argv[1],"main","push","completed","success",".github/workflows/vortex-checks.yml"):
        raise ValueError
except Exception:
    sys.exit("STOP: successful GitHub checks on the exact main revision are unconfirmed.")
' "$sha"
out="$HOME/vortex-package-$sha"
mkdir -m 700 "$out"
git archive --format=tar "$sha" app alembic alembic.ini requirements.txt travelsocial nginx gunicorn.service > "$out/site.tar"
cd "$out"
python3 -I -B - <<'PY'
import tarfile, pathlib
with tarfile.open('site.tar') as archive:
    for member in archive:
        p=pathlib.PurePosixPath(member.name)
        if (not (member.isfile() or member.isdir()) or p.is_absolute()
            or '..' in p.parts or any(s.startswith('.') for s in p.parts)
            or p.suffix.lower() in ('.pem','.key','.pfx','.sql','.dump')):
            raise SystemExit('Unexpected release member')
PY
shasum -a 256 site.tar > SHA256SUMS
echo 'Release checksum (public code only)'
cat SHA256SUMS
