"""Reject stale automatic runs and untested manual dispatches before using SSH."""
import json
import os
import re
import subprocess
from pathlib import Path

REPO = "EdisXT/socialmediaserver"
WORKFLOW = "vortex-checks.yml"


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def api(path):
    result = subprocess.run(["gh", "api", f"repos/{REPO}/{path}"], capture_output=True)
    require(result.returncode == 0, "GitHub verification unavailable")
    return json.loads(result.stdout)


def verify(event, payload, sha):
    require(re.fullmatch("[0-9a-f]{40}", sha), "Invalid commit")
    require(event in {"workflow_run", "workflow_dispatch"}, "Unexpected deployment trigger")
    response = api(f"actions/workflows/{WORKFLOW}/runs?branch=main&event=push&head_sha={sha}&per_page=1")
    runs = response.get("workflow_runs", [])
    require(len(runs) == 1, "No push check for this commit")
    run = runs[0]
    expected = dict(head_branch="main", head_sha=sha, event="push", status="completed",
                    conclusion="success", path=f".github/workflows/{WORKFLOW}", name="Vortex checks")
    require(all(run.get(k) == v for k, v in expected.items()), "Checks incomplete or mismatched")
    for field in ("repository", "head_repository"):
        require(run[field]["full_name"] == REPO, "Untrusted workflow source")
    if event == "workflow_run":
        source = payload["workflow_run"]
        require(all(source[k] == run[k] for k in ("id", "run_attempt", "head_sha", "workflow_id")),
                "Stale or unrelated workflow run")
    require(api("git/ref/heads/main")["object"]["sha"] == sha, "Main advanced since this run")


if __name__ == "__main__":
    sha = os.environ["GITHUB_SHA"]
    require(os.environ["GITHUB_REPOSITORY"] == REPO and os.environ["GITHUB_REF"] == "refs/heads/main",
            "Only the original main branch can deploy")
    require(subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() == sha,
            "Checkout does not match the requested commit")
    verify(os.environ["GITHUB_EVENT_NAME"], json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_bytes()), sha)
    print("Verified successful main push", sha)
