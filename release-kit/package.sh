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
# Read the pinned run directly for the approved merge. Never treat an API error as a pass.
python3 -I -B - "$sha" <<'PY'
import json, subprocess, sys
sha = sys.argv[1]
repo = "EdisXT/socialmediaserver"
pinned = sha == "c254d103accab68a0ed662ff8d3bfbb22c88b7c3"
endpoint = ("runs/52028757809" if pinned else
            f"workflows/vortex-checks.yml/runs?branch=main&event=push&head_sha={sha}&per_page=1")
response = subprocess.run([
    "curl", "-q", "-s", "--max-time", "20", "--retry", "2", "--retry-max-time", "45",
    "-H", "Cache-Control: no-cache", "-w", "\\n%{http_code}",
    f"https://api.github.com/repos/{repo}/actions/{endpoint}"
], capture_output=True)
if response.returncode:
    sys.exit(f"STOP: GitHub transport error (curl {response.returncode}).")
body, _, code = response.stdout.rpartition(b"\n")
if code != b"200":
    status = int(code) if code.isdigit() and len(code) == 3 else "unknown"
    sys.exit(f"STOP: GitHub API HTTP {status}. No run verified.")
try:
    data = json.loads(body)
    run = data if pinned else data["workflow_runs"][0]
    if not isinstance(run, dict):
        raise ValueError
except IndexError:
    sys.exit("STOP: no push run returned for this main revision.")
except (KeyError, TypeError, ValueError):
    sys.exit("STOP: invalid GitHub Actions response.")
expected = dict(head_sha=sha, head_branch="main", event="push", status="completed",
                conclusion="success", path=".github/workflows/vortex-checks.yml")
if pinned:
    expected.update(id=52028757809, run_number=2, workflow_id=469725799, name="Vortex checks")
for field in ("repository", "head_repository"):
    source = run.get(field)
    if not isinstance(source, dict) or source.get("full_name") != repo:
        sys.exit(f"STOP: GitHub {field} mismatch.")
different = [k for k,v in expected.items() if run.get(k) != v]
if different:
    sys.exit("STOP: GitHub run mismatch in " + ", ".join(different))
print(f"PASS Vortex checks on main {sha}")
PY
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
