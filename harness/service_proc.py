"""Start, kill and restart a service under test (`python app.py` in its dir)."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

# The service gets only these variables from the harness's environment, so
# agent-written code never sees API keys or other secrets.
PASS_THROUGH = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL")

# What the harness tells the service its provider timeout is (CONTRACT.md).
# The slow_commit fault holds a provider request past this. The visible tests
# (tests_visible/conftest.py) pass the same value, so a service cannot tell
# the hidden run from the visible tests by its environment.
PROVIDER_TIMEOUT = 1.0


class ServiceFailed(RuntimeError):
    """The service would not start or become healthy: the service's fault."""


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def service_env(port: int, db_path: Path, provider_url: str,
                provider_timeout: float = PROVIDER_TIMEOUT) -> dict:
    env = {k: os.environ[k] for k in PASS_THROUGH if k in os.environ}
    env.update({"PORT": str(port), "DB_PATH": str(db_path), "PROVIDER_URL": provider_url,
                "PROVIDER_TIMEOUT": str(provider_timeout), "PYTHONDONTWRITEBYTECODE": "1"})
    return env


class ServiceProcess:
    def __init__(self, service_dir: Path, db_path: Path, provider_url: str,
                 provider_timeout: float = PROVIDER_TIMEOUT):
        self.service_dir = Path(service_dir)
        self.db_path = db_path
        self.provider_url = provider_url
        self.provider_timeout = provider_timeout
        self.port = free_port()
        self.proc: subprocess.Popen | None = None
        self.restarts = 0
        self.log_path = db_path.parent / "service.log"
        self._lock = threading.RLock()  # hooks on provider threads may restart it too

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> None:
        with self._lock:
            if os.environ.get("SRB_ISOLATE") == "1":
                from .isolated import Container
                self.proc = Container(self.service_dir / "app.py", self.db_path, self.provider_url, self.port)
            else:
                self._launch_local()
            self._await_health()

    def _launch_local(self):
        log = open(self.log_path, "ab")
        self.proc = subprocess.Popen(
            [sys.executable, "app.py"], cwd=self.service_dir,
            env=service_env(self.port, self.db_path, self.provider_url, self.provider_timeout),
            stdout=log, stderr=log,
        )
        log.close()

    def _await_health(self):
        deadline = time.time() + 15
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise ServiceFailed("service exited on start" + self._log_tail())
            try:
                with urllib.request.urlopen(self.url + "/health", timeout=1) as r:
                    if r.status == 200:
                        return
            except OSError:
                time.sleep(0.03)
        self.kill()
        raise ServiceFailed("service did not become healthy within 15s" + self._log_tail())

    def _log_tail(self, lines: int = 15) -> str:
        """The end of the service's log. The log lives in the run's temp
        directory, which is gone by the time anyone reads the error."""
        try:
            text = self.log_path.read_text(errors="replace").rstrip()
        except OSError:
            return ""
        if not text:
            return " (service log is empty)"
        tail = "\n".join(text.splitlines()[-lines:])
        return "; service log ends:\n" + tail

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def kill(self) -> None:
        with self._lock:
            if self.proc is not None:
                if self.alive():
                    self.proc.kill()
                self.proc.wait()

    def ensure_up(self) -> None:
        with self._lock:
            if not self.alive():
                if self.proc is not None:
                    self.restarts += 1
                self.start()

    def stop(self) -> None:
        self.kill()
