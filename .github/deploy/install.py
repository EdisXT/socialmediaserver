"""Deploy only tracked application files to the existing systemd and Nginx roots."""
import fcntl
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import time


class Stop(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Stop(reason)


def run(*command):
    return subprocess.check_output(command, stderr=subprocess.DEVNULL, timeout=45).decode().strip()


def bundle(data, digest):
    require(hashlib.sha256(data).hexdigest() == digest, "Archive integrity check failed")
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        for member in archive:
            path = Path(member.name)
            require(not path.is_absolute() and all(not x.startswith(".") for x in path.parts),
                    "Unsafe archive path")
            if member.isdir():
                continue
            require(member.isfile() and path not in files and (
                path == Path("requirements.txt") or
                (path.parts[0] == "app" and path.suffix == ".py") or
                (path.parts[0] == "travelsocial" and path.suffix in {".html", ".css", ".js", ".png"})
            ), "Unexpected deployment file")
            content = archive.extractfile(member).read()
            if path.suffix == ".py":
                compile(content, member.name, "exec")
            files[path] = content
    for name in ("app/main.py", "app/worker.py", "requirements.txt", "travelsocial/index.html",
                 "travelsocial/reset-password/index.html", "travelsocial/js/bootstrap.js"):
        require(files.get(Path(name)), "Incomplete release")
    return files


def sql(database, statement):
    return run("runuser", "-u", "postgres", "--", "psql", "-XqAtw", "-h", "/var/run/postgresql",
               "-p", "5432", "-d", database, "-v", "ON_ERROR_STOP=1", "-c", statement)


def layout(files):
    def unit(field):
        return run("systemctl", "show", "api", "-p", field, "--value")

    root = Path(unit("WorkingDirectory"))
    if root == Path("/home/edis/app/src"):
        web = Path("/var/www/travelsocial")
        config = Path("/home/edis/.env")
    else:
        require(re.fullmatch(r"/opt/vortex/releases/[a-f0-9]{40}", str(root)), "Unknown API root")
        web = Path("/var/www/vortex-" + root.name)
        require(Path("/var/www/vortex-current").resolve() == web, "Unexpected static root")
        config = Path("/etc/vortex/api.env")
    require(all(p.is_dir() and p.resolve() == p for p in (root, web)) and
            (web / "index.html").is_file() and (root / "app/main.py").is_file(), "Invalid targets")
    require(not Path("/etc/nginx/vortex-maintenance").exists(), "Owner maintenance in progress")
    require(unit("User") == "edis" and "app.worker.VortexWorker" in unit("ExecStart") and
            "127.0.0.1:8000" in unit("ExecStart"), "Upgraded API service required")
    require(config.is_file() and config.resolve() == config and config.stat().st_mode & 0o077 == 0
            and str(config) in unit("EnvironmentFiles"), "Protected service environment required")
    env = dict(pair.split("=", 1) for pair in
               Path("/proc", unit("MainPID"), "environ").read_text().split("\0") if "=" in pair)
    db = env.get("DATABASE_NAME", "")
    require(re.fullmatch(r"[a-zA-Z_]\w{0,62}", db) and env.get("DATABASE_USERNAME") == "vortex_runtime"
            and env.get("DATABASE_HOSTNAME") in {"127.0.0.1", "localhost", "::1"}
            and env.get("DATABASE_PORT") == "5432" and env.get("REQUIRE_LIVE_SETTINGS") == "true"
            and env.get("ALLOW_LOCAL_MEDIA") == "false", "Secure runtime settings required")
    require(sql(db, "SELECT version_num FROM public.alembic_version") == "1a5ec1408e23" and
            sql(db, "SELECT count(*) FROM pg_roles WHERE rolname='vortex_runtime' AND rolcanlogin "
                    "AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)") == "1",
            "Schema or role requires owner review")
    require((root / "requirements.txt").read_bytes() == files.pop(Path("requirements.txt")),
            "Dependency changes require an owner release")
    run("nginx", "-t")
    return root, web, db


def restart(db):
    run("systemctl", "restart", "api")
    for _ in range(30):
        try:
            def status(route):
                return run("curl", "-q", "--noproxy", "*", "-s", "--max-time", "3",
                           "-o", "/dev/null", "-w", "%{http_code}", "http://127.0.0.1:8000" + route)
            if (status("/") == "200" and status("/posts/") == "401" and
                sql(db, "SELECT count(*) FROM pg_stat_activity WHERE usename='vortex_runtime' "
                        "AND application_name='vortex_messages_listener' AND datname=current_database()") == "4"):
                return
        except subprocess.CalledProcessError:
            pass
        time.sleep(1)
    raise Stop("API or messaging health failed")


def replace(path, data, original):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    try:
        if original is not None:
            os.chown(tmp.name, original.st_uid, original.st_gid)
        os.chmod(tmp.name, original.st_mode & 0o777 if original else 0o644)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def deploy(files, root, web, db):
    # Never clean a directory. Only replace named files, with entry pages last.
    changed = []
    backend_started = False
    try:
        for part in ("app", "travelsocial"):
            for rel in sorted(files, key=lambda p: (p.name == "index.html", p)):
                if rel.parts[0] != part:
                    continue
                dest = root / rel if part == "app" else web / rel.relative_to(part)
                require(dest.resolve() == dest and not dest.is_symlink(), "Refusing linked destination")
                dest.parent.mkdir(parents=True, exist_ok=True)
                original = dest.stat() if dest.exists() else None
                previous = dest.read_bytes() if original else None
                if previous == files[rel]:
                    continue
                replace(dest, files[rel], original)
                changed.append((dest, previous, original))
            if part == "app":
                backend_started = True
                restart(db)
                print("API and four listeners healthy")
        for path, contents in files.items():
            if path.parts[0] == "travelsocial":
                require((web / path.relative_to("travelsocial")).read_bytes() == contents,
                        "Static verification failed")
    except Exception:
        print("Deployment failed. Restoring only changed application files.", file=sys.stderr)
        for dest, previous, original in reversed(changed):
            if previous is None:
                dest.unlink(missing_ok=True)
            else:
                replace(dest, previous, original)
        if backend_started:
            restart(db)
        print("Previous files restored", file=sys.stderr)
        raise


if __name__ == "__main__":
    try:
        digest, sha, archive = sys.argv[1:]
        require(os.geteuid() == 0 and re.fullmatch("[a-f0-9]{40}", sha), "Invalid invocation")
        os.umask(0o022)
        with open("/run/vortex-deploy.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            files = bundle(Path(archive).read_bytes(), digest)
            root, web, db = layout(files)
            deploy(files, root, web, db)
        print("Installed", sha)
    except Stop as exc:
        sys.exit(str(exc))
    except Exception:
        sys.exit("Deployment incomplete. Inspect service health privately.")
