"""Guard the reviewed workflow. No GitHub or deployment credentials are needed."""
from pathlib import Path
import re

import yaml


def test_only_local_checks_are_configured():
    workflows = Path(__file__).resolve().parents[1] / ".github" / "workflows"
    files = [p for p in workflows.iterdir() if p.suffix in (".yml", ".yaml")]
    assert {p.name for p in files} == {"vortex-checks.yml", "deploy-production.yml"}
    source = (workflows / "vortex-checks.yml").read_text()
    # BaseLoader keeps the GitHub Actions 'on' key as text.
    workflow = yaml.load(source, Loader=yaml.BaseLoader)
    if "${{" in source or set(workflow) != {"name", "on", "permissions", "jobs"}:
        raise AssertionError("Unexpected evaluation or workflow setting")
    assert workflow["on"] == {event: {"branches": ["main"]} for event in ("pull_request", "push")}
    assert workflow["permissions"] == {"contents": "read"}
    assert set(workflow["jobs"]) == {"verify"}
    job = workflow["jobs"]["verify"]
    assert set(job) == {"runs-on", "timeout-minutes", "services", "env", "steps"}
    assert job["runs-on"] == "ubuntu-latest"
    assert set(job["services"]) == {"postgres"}
    db = job["services"]["postgres"]
    assert set(db) == {"image", "env", "ports", "options"}
    assert db["image"] == "postgres:15" and db["ports"] == ["127.0.0.1:5432:5432"]
    assert db["env"]["POSTGRES_DB"] == "socialmedia_test"
    assert job["env"]["DATABASE_HOSTNAME"] == "127.0.0.1"
    assert job["env"]["RESEND_API_KEY"] == "disabled"
    assert job["env"]["API_URL"] == "http://127.0.0.1:8000"
    assert job["env"]["FRONTEND_URL"] == "http://127.0.0.1:5500"

    steps = job["steps"]
    for step, action, inputs in zip(steps[:3], ("checkout", "setup-python", "setup-node"),
                                    ({"persist-credentials": "false"}, {"python-version": "3.12"},
                                     {"node-version": "24"}), strict=True):
        assert set(step) == {"uses", "with"}
        assert re.fullmatch(r"actions/" + action + r"@[a-f0-9]{40}", step["uses"])
        assert step["with"] == inputs
    commands = [
        "python -m pip install -r requirements.txt",
        """python -c 'import secrets; print("SECRET_KEY=" + secrets.token_hex(32))' >> "$GITHUB_ENV" """.strip(),
        "python -m pytest -q tests",
        "node --test tests/config.test.js",
        'CHROME="$(command -v google-chrome)" python -m pytest -q tests/browser_smoke.py',
    ]
    if steps[3:-1] != [{"run": command} for command in commands]:
        raise AssertionError("Unexpected workflow command. Review for deployment side effects.")
    compose = steps[-1]
    assert set(compose) == {"name", "env", "run"}
    assert compose["env"] == {"VORTEX_API_IMAGE": "example.invalid/vortex:ci", "VORTEX_PROXY_IP": "127.0.0.1"}
    if compose["run"].splitlines() != [
        f"docker compose --env-file .env.example -f docker-compose-{environment}.yml config --quiet"
        for environment in ("dev", "prod")
    ]:
        raise AssertionError("Compose must only validate configuration")


def test_deploy_is_separate_from_ci():
    source = (Path(__file__).resolve().parents[1] / ".github/workflows/deploy-production.yml").read_text()
    workflow = yaml.load(source, Loader=yaml.BaseLoader)
    assert set(workflow) == {"name", "on", "permissions", "jobs"}
    assert workflow["name"] == "Deploy production"
    assert workflow["on"] == {
        "workflow_run": {"workflows": ["Vortex checks"], "types": ["completed"], "branches": ["main"]},
        "workflow_dispatch": "",
    }
    assert workflow["permissions"] == {"contents": "read", "actions": "read"}
    assert list(workflow["jobs"]) == ["deploy"]
    job = workflow["jobs"]["deploy"]
    assert set(job) == {"runs-on", "environment", "if", "timeout-minutes", "steps", "concurrency"}
    assert job["runs-on"] == "ubuntu-latest" and job["environment"] == "testing"
    assert job["concurrency"] == {"group": "vortex-production", "cancel-in-progress": "false"}
    # The gate covers both events at job level, before any step or environment access.
    assert " ".join(job["if"].split()) == (
        "vars.VORTEX_V2_CUTOVER_VERIFIED == 'a4ee8b202fc9fef7d41b5f5331745d01d5f82cfa' && "
        "github.repository == 'EdisXT/socialmediaserver' && github.ref == 'refs/heads/main' && "
        "(github.event_name == 'workflow_dispatch' || (github.event_name == 'workflow_run' && "
        "github.event.workflow_run.event == 'push' && github.event.workflow_run.head_branch == 'main' && "
        "github.event.workflow_run.head_repository.full_name == github.repository && "
        "github.event.workflow_run.head_sha == github.sha && github.event.workflow_run.conclusion == 'success'))"
    )
    checkout, verify, deploy = job["steps"]
    assert checkout == {
        "uses": "actions/checkout@08eba0b27e820071cde6df949e0beb9ba4906955",
        "with": {"ref": "${{ github.sha }}", "persist-credentials": "false"},
    }
    assert set(verify) == set(deploy) == {"name", "run", "env"}
    assert verify["run"] == "python3 -I -B .github/deploy/check_run.py"
    assert verify["env"] == {"GH_TOKEN": "${{ github.token }}"}
    assert deploy["run"] == "bash .github/deploy/send.sh"
    assert deploy["env"] == {k: "${{ secrets." + k + " }}" for k in ("PROD_HOST", "PROD_USERNAME", "PROD_PASSWORD")}
