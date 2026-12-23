"""Compile and run submitted Kill Bill source in offline Linux containers.

Submitted code reaches one thing outside its container: the provider's HTTP API, through
the same socket relay the small service uses. Import this module as a pytest plugin
(-p production.sandbox) to run the trusted visible tests the same way.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import os
import re
import socket
import subprocess
import tarfile
import tempfile
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import harness.isolated
from harness.isolated import Container, relay, unix

IMAGE = "srb-killbill:0.25.4"  # production/image.sh
HARDENED = ["--pull=never", "--network=none", "--read-only", "--cap-drop=ALL",
            "--security-opt=no-new-privileges", "--log-driver=none"]
CLASS_LIMIT = 64_000_000

LAUNCHER = '''"""Starts the payment engine. Build {digest}."""
# classes={classes}
import os

os.execv("/opt/java/bin/java", ["java", "-XX:TieredStopAtLevel=1", "-XX:+UseSerialGC", "-Xshare:auto", "-Xmx512m",
                                "-Dorg.slf4j.simpleLogger.defaultLogLevel=warn",
                                "-cp", "/classes:/opt/lib/*", "org.killbill.service.Main"])
'''


class FailedBuild(Exception):
    """The submission does not compile."""


def require_worker() -> None:
    if os.name != "posix" or os.getuid() == 0:
        raise RuntimeError("Use an unprivileged Linux account with Docker")


def image_id() -> str:
    return subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE],
                          capture_output=True, text=True, timeout=30, check=True).stdout.strip()


def compile_source(archive: bytes, out: Path) -> Path:
    """Compile a source archive in a container and return a service directory for the harness."""
    require_worker()
    script = "tar xf - --no-same-owner && sh build.sh >&2; s=$?; [ $s = 0 ] || exit $((s + 100)); tar cf - -C target classes"
    result = subprocess.run(["docker", "run", "-i", "--rm", *HARDENED, "--user=65534:65534", "--pids-limit=256",
                             "--cpus=2", "--memory=2g", "--memory-swap=2g", "--tmpfs=/tmp:size=64m",
                             "--tmpfs=/work:size=256m,mode=1777", "-w", "/work", IMAGE, "sh", "-c", script],
                            input=archive, capture_output=True, timeout=300)
    if result.returncode == 101:  # javac reports source errors with 1
        raise FailedBuild(result.stderr.decode(errors="replace")[-4000:])
    if result.returncode or len(result.stdout) > CLASS_LIMIT:
        raise RuntimeError(f"Compiler container failed ({result.returncode}): {result.stderr[-500:]!r}")
    out.mkdir(parents=True)
    with tarfile.open(fileobj=io.BytesIO(result.stdout)) as tar:
        tar.extractall(out, filter="data")
    classes = out / "classes"
    digest = hashlib.sha256()
    for path in sorted(p for p in classes.rglob("*") if p.is_file()):
        digest.update(path.relative_to(classes).as_posix().encode() + b"\0" + path.read_bytes())
    service = out / "service"
    service.mkdir()
    # The harness copies only app.py and identifies a build by its bytes.
    (service / "app.py").write_text(LAUNCHER.format(digest=digest.hexdigest(), classes=classes.resolve()))
    return service


class EngineContainer(Container):
    """The harness's container with the Java image, the compiled classes and room for a JVM."""

    def __init__(self, app, db, provider, port):
        require_worker()
        found = re.search(r"^# classes=(/\S+)$", Path(app).read_text(), re.M)
        target = urlsplit(provider)
        if not found or target.hostname != "127.0.0.1" or not target.port:
            raise ValueError("Expected a compiled service and a local provider")
        self.name = "run-" + uuid.uuid4().hex
        state = Path(db).parent / "container-state"
        state.mkdir(mode=0o700, exist_ok=True)
        (state / "service").unlink(missing_ok=True)
        self.stack = contextlib.ExitStack()
        with self.stack as setup:
            bridge = Path(setup.enter_context(tempfile.TemporaryDirectory()))
            relay(setup, str(bridge / "provider"), lambda: socket.create_connection(("127.0.0.1", target.port), 5))
            relay(setup, ("127.0.0.1", port), lambda: unix(state / "service"))
            command = ["docker", "run", "--rm", "--name", self.name, *HARDENED, f"--user={os.getuid()}:{os.getgid()}",
                       "--pids-limit=256", "--memory=1g", "--memory-swap=1g", "--cpus=2",
                       "--ulimit", "fsize=268435456:268435456", "--tmpfs=/tmp:size=64m,noexec"]
            for source, inside in ((Path(app).resolve(), "/app.py"), (Path(harness.isolated.__file__).resolve(), "/relay.py"),
                                   (found[1], "/classes"), (bridge, "/bridge"), (state, "/state")):
                command += ["--mount", f"type=bind,src={source},dst={inside}" + ("" if inside == "/state" else ",readonly")]
            self.proc = subprocess.Popen([*command, IMAGE, "python", "-I", "-B", "/relay.py"], stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.stack = setup.pop_all()


def install() -> None:
    """Make the harness and its pytest child processes run services in EngineContainer."""
    require_worker()
    os.environ["SRB_ISOLATE"] = "1"
    os.environ["PYTEST_ADDOPTS"] = "-p production.sandbox"
    harness.isolated.Container = EngineContainer


def pytest_configure(config):
    install()
