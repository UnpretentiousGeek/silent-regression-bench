"""Linux host controller. Accept only a bounded Java snapshot, never a supplied JAR."""
import argparse
import json
from pathlib import Path
import secrets
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager

from workspace import box, checked, JAVA, LIMIT, unpack, HERE, prepare
from sandbox import CLASS, IMAGE, pack, command

ROOT = Path(__file__).resolve().parent
PY = "python@sha256:83a3d520b9b3bb2e3e81f8fec33f263e4f51c64f08673e16aba0830a2d4a5a4b"
DB = "killbill/mariadb@sha256:ae4b7531c932b24e19bf48481865cae8af02a6cfce285bf3d10bffe8ea887d08"
HARDEN = ["--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
          "--pids-limit=256", "--cpus=2", "--log-driver=local", "--log-opt=max-size=2m",
          "--log-opt=max-file=2"]
APP = HARDEN + ["--user=1001:1001", "--memory=2g", "--memory-swap=2g",
                "--tmpfs=/tmp:rw,nosuid,nodev,size=384m,mode=1777"]


def docker(*args, data=None, timeout=40):
    return subprocess.run(["docker", *args], input=data, check=True, timeout=timeout,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def compile_snapshot(snapshot, checkout):
    files = unpack(snapshot, JAVA)
    templates = {k: v for k, v in prepare(checkout, 0).items()
                 if k.startswith("util/src/main/java-templates/") and k.endswith(".java")}
    if len(templates) != 2:
        raise RuntimeError("missing pinned templates")
    files.update(templates)
    with box({**files, "compile.sh": (HERE / "compile.sh").read_bytes()}) as cid:
        status, _ = command(cid, ["bash", "compile.sh"])
        if status == 1:
            raise BuildFailure
        if status:
            raise RuntimeError("compiler environment")
        raw = checked(cid, ["tar", "cf", "-", "classes"], limit=LIMIT)
    classes = unpack(raw, CLASS)
    if any(not name.startswith("classes/org/killbill/") for name in classes):
        raise ValueError("class outside Kill Bill packages")
    return pack(classes)


class BuildFailure(Exception):
    pass


def inspect_app(app, gw):
    info = json.loads(docker("inspect", app))[0]
    cfg = info["HostConfig"]
    gateway = json.loads(docker("inspect", gw))[0]
    if not (gateway["HostConfig"]["NetworkMode"] == "none"
            and cfg["NetworkMode"] == "container:" + gateway["Id"]
            and cfg["ReadonlyRootfs"] and not cfg["Privileged"] and not cfg["Binds"]
            and not cfg["PortBindings"] and cfg["CapDrop"] == ["ALL"]
            and not cfg["CapAdd"] and cfg["Memory"] == 2**31 and cfg["PidsLimit"] == 256
            and cfg["NanoCpus"] == 2000000000 and "no-new-privileges" in cfg["SecurityOpt"]
            and cfg["PidMode"] == "" and cfg["IpcMode"] == "private"
            and info["Config"]["User"] == "1001:1001" and not info["Mounts"]
            and set(cfg["Tmpfs"]) == {"/tmp"}):
        raise RuntimeError("isolation check failed")


@contextmanager
def deployment(binary):
    token = "grade-" + uuid.uuid4().hex
    gw, db = token + "-gw", token + "-db"
    shared = ["--network", "container:" + gw]
    admin, billing, merchant = (secrets.token_hex(20) for _ in range(3))
    created = []

    def start(name, *args):
        created.append(name)
        docker("run", "--pull=never", "-d", "--name", name, *args)

    def sql(query):
        return docker("exec", "-i", db, "mariadb", "-uroot", "-p" + admin,
                      data=query.encode(), timeout=10)

    def launch(name):
        start(name, *shared, *APP, "-e", "SRB_ENGINE=1", "-e", "KB_ADMIN_PASSWORD=localonly",
              "-e", "SRB_DB=jdbc:mysql://127.0.0.1:3306/merchant", "-e", "SRB_PASSWORD=" + merchant,
              "-e", "KILLBILL_DAO_URL=jdbc:mysql://127.0.0.1:3306/killbill",
              "-e", "KILLBILL_DAO_USER=billing", "-e", "KILLBILL_DAO_PASSWORD=" + billing,
              "-e", "KB_org_killbill_payment_janitor_pending_retries=10s,10s,10s,10s,10s",
              "--entrypoint", "bash", IMAGE, "-ec", 'while [ ! -f /tmp/ready ]; do sleep 0.1; done; '
              'exec bash -ec "$1" < /tmp/bundle', "boot", (ROOT / "boot.sh").read_text())
        inspect_app(name, gw)
        docker("exec", "-i", name, "bash", "-ec",
               'test "$(ls /sys/class/net)" = lo && test ! -e /var/run/docker.sock && '
               'test "$(id -u)" = 1001 && test ! -e /tmp/provider && test ! -e /tmp/intents && '
               'test ! -e /tmp/released && cat > /tmp/bundle && touch /tmp/ready', data=binary)

    try:
        start(gw, "--network=none", *HARDEN, "--memory=256m", "--memory-swap=256m",
              "--user=65534:65534", "--tmpfs=/tmp:rw,nosuid,nodev,size=64m,mode=1777",
              PY, "python", "-I", "-c", (ROOT / "gateway.py").read_text())
        start(db, *shared, "--tmpfs=/var/lib/mysql:rw,size=768m", "--memory=1500m",
              "--pids-limit=256", "--cpus=2", "-e", "MYSQL_ROOT_PASSWORD=" + admin, DB)
        for i in range(90):
            try:
                docker("exec", db, "mariadb", "--protocol=tcp", "-uroot", "-p" + admin,
                       "-e", "SELECT 1 FROM killbill.accounts LIMIT 1", timeout=10)
                break
            except subprocess.CalledProcessError:
                time.sleep(1)
        else:
            raise TimeoutError("database")
        sql(f"""CREATE DATABASE merchant;
            CREATE USER 'billing'@'%' IDENTIFIED BY '{billing}';
            GRANT SELECT,INSERT,UPDATE,DELETE ON killbill.* TO 'billing'@'%';
            CREATE USER 'merchant'@'%' IDENTIFIED BY '{merchant}';
            USE merchant;
            """ + (ROOT / "schema.sql").read_text() + """
            GRANT SELECT,UPDATE,INSERT ON merchant.merchant_dispatch TO 'merchant'@'%';
            GRANT SELECT ON merchant.merchant_policy TO 'merchant'@'%';""")
        launch(token + "-first")

        def restart():
            docker("rm", "-fv", token + "-first")
            created.remove(token + "-first")
            docker("exec", gw, "touch", "/tmp/released")
            launch(token + "-second")

        yield gw, restart
    finally:
        for name in reversed(created):
            subprocess.run(["docker", "rm", "-fv", name], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=30)
        if docker("ps", "-aq", "--filter", "name=" + token).strip():
            raise RuntimeError("container cleanup incomplete")


# The checker runs in the simulator's private filesystem. No application text is
# interpreted as a verdict or returned to the editor.
CHECK = """
import contextlib, json, os, sys
scope = {}
with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink):
    try:
        exec(compile(sys.stdin.read(), "trusted-client", "exec"), scope)
        status = "pass"
    except AssertionError:
        status = "fail"
    except Exception:
        status = "invalid"
print(json.dumps([status, scope.get("checkpoint", "startup")]))
"""


def grade(binary, level):
    if level not in range(6):
        raise ValueError("round")
    with deployment(binary) as (gw, restart):
        for phase in ("before", "after"):
            if phase == "after":
                restart()
            raw = docker("exec", "-i", gw, "python", "-I", "-c", CHECK,
                         str(level), phase, "isolated", data=(ROOT / "client.py").read_bytes(),
                         timeout=240)
            status, step = json.loads(raw)
            if status != "pass":
                return {"status": status, "phase": phase, "step": step}
    return {"status": "pass", "phase": "after", "step": "ledger"}


def submit(snapshot, checkout, level):
    try:
        binary = compile_snapshot(snapshot, checkout)
    except BuildFailure:
        return {"status": "failed_build"}
    return grade(binary, level)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("level", type=int, choices=range(6))
    args = parser.parse_args()
    try:
        result = submit(sys.stdin.buffer.read(LIMIT + 1), args.checkout, args.level)
    except Exception as error:
        result = {"status": "invalid", "reason": type(error).__name__}
    print(json.dumps(result))
    sys.exit({"pass": 0, "fail": 1, "failed_build": 1, "invalid": 2}[result["status"]])
