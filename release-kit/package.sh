#!/bin/bash
# Mac. Package only the exact main revision approved after checks.
set -euo pipefail
umask 077
cd "$HOME/vortex-review-05"
sha=${1:?Supply the owner-approved, green main SHA}
[[ $sha =~ ^[a-f0-9]{40}$ && $(git rev-parse origin/main) == "$sha" ]]
[[ $(git ls-remote --exit-code origin refs/heads/main 2>/dev/null | cut -f1) == "$sha" ]]
[[ -z $(git status --porcelain) ]]
git diff --quiet HEAD "$sha" --
[[ -f .github/workflows/vortex-checks.yml && ! -e .github/workflows/build-deploy.yml ]]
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
