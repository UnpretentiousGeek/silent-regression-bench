"""Linux Docker service launcher. Only two fixed HTTP endpoints are bridged."""
import contextlib
import os
from pathlib import Path
import select
import socket
import socketserver
import stat
import subprocess
import sys
import tempfile
import threading
from urllib.parse import urlsplit
import uuid

IMAGE = "python:3.12-slim@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b"


class Relay(socketserver.BaseRequestHandler):
    def handle(self):
        try:
            with self.server.connect() as peer:
                ends = (self.request, peer)
                for sock in ends:
                    sock.settimeout(20)
                while True:
                    ready, _, _ = select.select(ends, [], [], 20)
                    if not ready:
                        return
                    for sock in ready:
                        data = sock.recv(65536)
                        if not data:
                            return
                        destination = peer if sock is self.request else self.request
                        destination.sendall(data)
        except OSError:
            return  # Startup, intentional dropped response or service restart.


def unix(path):
    # Pin the socket inode. Never follow a symlink from the writable state mount.
    fd = os.open(path, os.O_PATH | os.O_NOFOLLOW)
    try:
        if not stat.S_ISSOCK(os.fstat(fd).st_mode):
            raise OSError("Expected Unix socket")
        sock = socket.socket(socket.AF_UNIX)
        sock.settimeout(5)
        try:
            sock.connect(f"/proc/self/fd/{fd}")
            return sock
        except OSError:
            sock.close()
            raise
    finally:
        os.close(fd)


class TCPRelay(socketserver.ThreadingTCPServer):
    allow_reuse_address = True


def relay(stack, address, connect):
    kind = TCPRelay if isinstance(address, tuple) else socketserver.ThreadingUnixStreamServer
    server = stack.enter_context(kind(address, Relay))
    server.daemon_threads = True
    server.connect = connect
    thread = threading.Thread(target=server.serve_forever, args=(.05,), daemon=True)
    thread.start()
    stack.callback(server.shutdown)
    return server.server_address


def inside():
    with contextlib.ExitStack() as stack:
        url = relay(stack, ("127.0.0.1", 0), lambda: unix("/bridge/provider"))
        relay(stack, "/state/service", lambda: socket.create_connection(("127.0.0.1", 8181), 5))
        env = dict(PORT="8181", DB_PATH="/state/payments.db", PROVIDER_TIMEOUT="1",
                   PROVIDER_URL=f"http://127.0.0.1:{url[1]}", PYTHONDONTWRITEBYTECODE="1")
        return subprocess.call([sys.executable, "/app.py"], env=env)


class Container:
    """Each restart gets a new container, retaining only this run's state."""
    def __init__(self, app, db, provider, port):
        if os.getuid() == 0:
            raise RuntimeError("Run the launcher as a non-root user")
        self.name = "srb-" + uuid.uuid4().hex
        state = Path(db).parent / "container-state"
        state.mkdir(mode=0o700, exist_ok=True)
        (state / "service").unlink(missing_ok=True)
        target = urlsplit(provider)
        if target.hostname != "127.0.0.1" or not target.port:
            raise ValueError("Expected local provider")
        self.stack = contextlib.ExitStack()
        with self.stack as setup:
            bridge = Path(setup.enter_context(tempfile.TemporaryDirectory()))
            relay(setup, str(bridge / "provider"),
                  lambda: socket.create_connection(("127.0.0.1", target.port), 5))
            relay(setup, ("127.0.0.1", port), lambda: unix(state / "service"))
            command = ["docker", "run", "--rm", "--pull=never", "--name", self.name,
                       "--network=none", "--read-only", "--cap-drop=ALL",
                       "--security-opt=no-new-privileges", "--user", f"{os.getuid()}:{os.getgid()}",
                       "--pids-limit=64", "--memory=256m", "--cpus=1", "--log-driver=none",
                       "--ulimit", "fsize=16777216:16777216", "--tmpfs=/tmp:size=16m,noexec"]
            for src, dest in [(app, "/app.py"), (Path(__file__).resolve(), "/relay.py"),
                              (bridge, "/bridge"), (state, "/state")]:
                suffix = "" if dest == "/state" else ",readonly"
                command.extend(["--mount", f"type=bind,src={src},dst={dest}{suffix}"])
            self.proc = subprocess.Popen(command + [IMAGE, "python", "-I", "-B", "/relay.py"],
                                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL)
            self.stack = setup.pop_all()

    def poll(self):
        return self.proc.poll()

    def kill(self):
        if self.proc.poll() is None:
            subprocess.run(["docker", "rm", "-f", self.name], timeout=15,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    def wait(self):
        try:
            return self.proc.wait(timeout=15)
        finally:
            self.stack.close()


if __name__ == "__main__":
    sys.exit(inside())
