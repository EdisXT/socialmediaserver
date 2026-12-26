#!/bin/bash
# Mac only. No automatic commit, push or merge into main.
set -euo pipefail
umask 077
base=$(git rev-parse --show-toplevel)
cd "$base"
[[ $(git ls-remote --exit-code origin refs/heads/main 2>/dev/null | cut -f1) == "$(git rev-parse origin/main)" ]]
[[ $(git ls-remote --exit-code origin refs/heads/vortex-upgrade 2>/dev/null | cut -f1) == "$(git rev-parse HEAD)" ]]
[[ $(git branch --show-current) == vortex-upgrade ]]
[[ $(git rev-parse HEAD) == e0c7b63681b630b200f12e110be00109893cb0cb ]]
[[ $(git rev-parse origin/main) == 8889c9e378107ec6a20be7c306cc5b70bc03aaeb ]]
[[ $(git diff --name-only HEAD...origin/main) == README.md ]]
[[ -f docs/release-walkthrough.md ]]
dest="$HOME/vortex-review-05"
[[ ! -e "$dest" ]]
git worktree add -b release/vortex-05 "$dest" HEAD
cd "$dest"
if ! git -c rerere.enabled=false merge --no-ff --no-commit origin/main; then
    [[ $(git diff --name-only --diff-filter=U) == README.md ]]
fi
git rev-parse --verify MERGE_HEAD >/dev/null
# Retain the detailed upgrade README and the owner's pending documentation.
for f in README.md docs/owner-verification.md docs/release-readiness.md docs/release-walkthrough.md; do
    cp "$base/$f" "$f"
    git add -- "$f"
done
[[ -z $(git diff --name-only --diff-filter=U) ]]
# Leave the disabled legacy workflow path retired. Checks have a new identity.
git mv .github/workflows/build-deploy.yml .github/workflows/vortex-checks.yml
python3 - <<'PY'
from pathlib import Path
for name in ['tests/test_ci_policy.py','README.md','docs/owner-verification.md']:
    p=Path(name)
    assert 'build-deploy.yml' in p.read_text()
    p.write_text(p.read_text().replace('build-deploy.yml','vortex-checks.yml'))
PY
git add -- README.md docs/owner-verification.md tests/test_ci_policy.py
git diff --cached --check
"$base/venv/bin/python" -I -B - <<'PY'
import runpy
runpy.run_path('tests/test_ci_policy.py')['test_only_local_checks_are_configured']()
PY
node --test tests/config.test.js >/dev/null
git diff --cached --stat
echo "Prepared review worktree. Compare the incoming README summary before committing."
