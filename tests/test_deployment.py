"""Offline checks with temporary application roots. No local or live DB required."""
import hashlib
from importlib.util import module_from_spec, spec_from_file_location
import io
from pathlib import Path
import tarfile

import pytest


def load(name):
    spec = spec_from_file_location(name, Path(__file__).resolve().parents[1] / ".github/deploy" / (name + ".py"))
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate = load("check_run")
installer = load("install")
SHA = "1" * 40


@pytest.mark.parametrize("event", ["workflow_run", "workflow_dispatch"])
@pytest.mark.parametrize("case", ["valid", "no_run", "failure", "queued", "pr", "fork", "branch", "sha", "other_workflow", "stale"])
def test_exact_successful_push_only(monkeypatch, event, case):
    repo = {"full_name": gate.REPO}
    run = dict(id=9, run_attempt=1, workflow_id=3, name="Vortex checks", path=".github/workflows/vortex-checks.yml",
               status="completed", conclusion="success", event="push", head_branch="main", head_sha=SHA,
               repository=repo, head_repository=repo)
    trigger = {"workflow_run": dict(run)}
    run.update({"failure": dict(conclusion="failure"), "queued": dict(status="in_progress"),
                "pr": dict(event="pull_request"), "fork": dict(head_repository={"full_name": "other/repo"}),
                "branch": dict(head_branch="feature"), "sha": dict(head_sha="2"*40),
                "other_workflow": dict(path=".github/workflows/other.yml")}.get(case, {}))

    def api(path):
        if path == "git/ref/heads/main":
            return {"object": {"sha": SHA if case != "stale" else "3" * 40}}
        assert path == f"actions/workflows/vortex-checks.yml/runs?branch=main&event=push&head_sha={SHA}&per_page=1"
        return {"workflow_runs": [] if case == "no_run" else [run]}

    monkeypatch.setattr(gate, "api", api)
    if case == "valid":
        gate.verify(event, trigger, SHA)
        trigger["workflow_run"]["run_attempt"] = 2
        with pytest.raises(SystemExit):
            gate.verify("workflow_run", trigger, SHA)
    else:
        with pytest.raises(SystemExit):
            gate.verify(event, trigger, SHA)


@pytest.mark.parametrize("bad", [".env", "app/.env", "app/../other.py", "/abs", "travelsocial/data.sql", "app/link.py"])
def test_unsafe_archive(bad):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        entry = tarfile.TarInfo(bad)
        if bad.endswith("link.py"):
            entry.type = tarfile.SYMTYPE
        archive.addfile(entry)
    data = buffer.getvalue()
    with pytest.raises(installer.Stop, match="Unsafe|Unexpected"):
        installer.bundle(data, hashlib.sha256(data).hexdigest())


@pytest.mark.parametrize("failure", ["none", "backend", "frontend"])
def test_switch_and_recovery(tmp_path, monkeypatch, failure):
    root, web = tmp_path / "src", tmp_path / "web"
    (root / "app").mkdir(parents=True)
    web.mkdir()
    backend, index = root / "app/main.py", web / "index.html"
    for path in (backend, index, root / ".env", web / "uploads.jpg"):
        path.write_bytes(b"old")
    backend.chmod(0o640)
    if failure == "frontend":
        (web / "index.html").unlink()
        index.symlink_to(web / "uploads.jpg")
    files = {Path("app/main.py"): b"new", Path("travelsocial/new.js"): b"new",
             Path("travelsocial/index.html"): b"new"}
    calls = []

    def restart(db):
        calls.append(backend.read_bytes())
        assert index.read_bytes() == b"old"
        if failure == "backend" and len(calls) == 1:
            raise installer.Stop("simulated failure")

    monkeypatch.setattr(installer, "restart", restart)
    if failure == "none":
        installer.deploy(files, root, web, "unused")
        assert calls == [b"new"] and index.read_bytes() == b"new"
    else:
        with pytest.raises(installer.Stop):
            installer.deploy(files, root, web, "unused")
        assert calls == [b"new", b"old"]
        assert index.read_bytes() == b"old" and not (web / "new.js").exists()
    assert backend.stat().st_mode & 0o777 == 0o640
    assert (root / ".env").read_bytes() == (web / "uploads.jpg").read_bytes() == b"old"
