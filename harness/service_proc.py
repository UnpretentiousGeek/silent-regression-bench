"""Start, kill and restart a service under test (`python app.py` in its dir)."""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class ServiceProcess:
    def __init__(self, service_dir: Path, db_path: Path, provider_url: str):
        self.service_dir = Path(service_dir)
        self.db_path = db_path
        self.provider_url = provider_url
        self.port = free_port()
        self.proc: subprocess.Popen | None = None
        self.restarts = 0
        self.log_path = db_path.parent / "service.log"

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> None:
        log = open(self.log_path, "ab")
        self.proc = subprocess.Popen(
            [sys.executable, "app.py"], cwd=self.service_dir,
            env={**os.environ, "PORT": str(self.port), "DB_PATH": str(self.db_path),
                 "PROVIDER_URL": self.provider_url},
            stdout=log, stderr=log,
        )
        log.close()
        deadline = time.time() + 15
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"service exited on start, see {self.log_path}")
            try:
                with urllib.request.urlopen(self.url + "/health", timeout=1) as r:
                    if r.status == 200:
                        return
            except OSError:
                time.sleep(0.03)
        raise RuntimeError("service did not become healthy")

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def kill(self) -> None:
        if self.alive():
            self.proc.kill()
            self.proc.wait()

    def ensure_up(self) -> None:
        if not self.alive():
            if self.proc is not None:
                self.restarts += 1
            self.start()

    def stop(self) -> None:
        self.kill()
