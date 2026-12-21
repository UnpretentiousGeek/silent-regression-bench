"""Linux development runner. The controller owns all file selection and comparisons."""
from contextlib import contextmanager
from dataclasses import dataclass
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import time

from cases import PUBLIC, oracle
from tasks import prompt
from reference import PACKAGE, BASE

HERE = Path(__file__).resolve().parent
IMAGE = "killbill/killbill@sha256:e135615bd14f8ff52d258a4b6a936b4cd0276e30a874a7e2c4690f7a1e28f7f1"
ROOTS = tuple(m + "/src/main/java" for m in ("api", "payment", "util"))
LIMIT = 16 * 1024 * 1024
JAVA = re.compile(r"(api|payment|util)/src/main/java/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+\.java")
CLASS = re.compile(r"classes/(?:[A-Za-z0-9_$]+/)*[A-Za-z0-9_$]+\.class")


@dataclass(frozen=True)
class Request:
    prompt: str


def original(checkout):
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp) / "core"
        subprocess.run(["bash", HERE.parent / "extract.sh", Path(checkout).resolve(), tree, "core"],
                       check=True, stdout=subprocess.DEVNULL)
        files = {p.relative_to(tree).as_posix(): p.read_bytes() for p in tree.rglob("*") if p.is_file()}
    for p in BASE.glob("*.java"):
        files[str(PACKAGE / p.name)] = p.read_bytes()
    return files


def teaching(level):
    examples = [(steps, oracle(steps)) for steps in PUBLIC[:level+1]]
    return {"examples.json": json.dumps(examples, default=float).encode(),
            "visible.py": (HERE / "visible.py").read_bytes(),
            "REQUEST.md": prompt(level).encode()}


def pack(files):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for name, data in files.items():
            item = tarfile.TarInfo(name)
            item.size = len(data)
            tar.addfile(item, io.BytesIO(data))
    return buf.getvalue()


def unpack(data, allowed):
    result = {}
    total = 0
    if len(data) > LIMIT:
        raise ValueError("archive too large")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
        for item in tar:
            if item.isdir():
                continue
            if (not item.isreg() or item.sparse is not None or not allowed.fullmatch(item.name)
                    or item.name in result or item.size > 1024 * 1024 or len(result) >= 5000):
                raise ValueError("unexpected snapshot member")
            total += item.size
            if total > LIMIT:
                raise ValueError("snapshot too large")
            result[item.name] = tar.extractfile(item).read()
    if not result:
        raise ValueError("empty snapshot")
    return result


def command(cid, argv, stdin=b"", timeout=90, limit=65536):
    # Bounded capture. The caller tears down the entire container on timeout or overflow.
    with tempfile.TemporaryFile() as inp:
        inp.write(stdin)
        inp.seek(0)
        with subprocess.Popen(["docker", "exec", "-i", "-w", "/tmp/work", cid, *argv],
                              stdin=inp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
            import select
            out = bytearray()
            deadline = time.monotonic() + timeout
            try:
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not select.select([proc.stdout], [], [], remaining)[0]:
                        raise TimeoutError("command limit")
                    chunk = os.read(proc.stdout.fileno(), 65536)
                    if not chunk:
                        break
                    out.extend(chunk)
                    if len(out) > limit:
                        raise ValueError("output limit")
                return proc.wait(timeout=5), bytes(out)
            finally:
                if proc.poll() is None:
                    proc.kill()


def checked(cid, argv, **kw):
    code, output = command(cid, argv, **kw)
    if code:
        raise RuntimeError((code, output[-1200:]))
    return output


@contextmanager
def box(files):
    cid = subprocess.check_output([
        "docker", "run", "--pull=never", "-d", "--network=none", "--read-only",
        "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user=1001:1001",
        "--pids-limit=256", "--memory=2g", "--memory-swap=2g", "--cpus=2",
        "--tmpfs=/tmp:rw,nosuid,nodev,size=256m,mode=1777",
        "--entrypoint", "sleep", IMAGE, "900"], text=True).strip()
    try:
        subprocess.run(["docker", "exec", cid, "mkdir", "/tmp/work"], check=True)
        checked(cid, ["tar", "xf", "-"], stdin=pack(files))
        yield cid
    finally:
        subprocess.run(["docker", "rm", "-fv", cid], check=True, stdout=subprocess.DEVNULL)


def workspace(files, level):
    return {**files, **teaching(level), **{s: (HERE / s).read_bytes() for s in ("compile.sh", "run.sh")}}


def edit(files, level, agent):
    """Invoke a fresh callback with Request.prompt and a command function only."""
    with box(workspace(files, level)) as cid:
        usage = []
        started = time.monotonic()

        def shell(line):
            if len(usage) >= 50 or time.monotonic() - started > 600:
                raise TimeoutError("editor budget")
            code, output = command(cid, ["bash", "-c", line])
            usage.append((len(line.encode()), len(output), code))
            return code, output[:8192].decode(errors="replace")

        agent(Request(prompt(level)), shell)
        data = checked(cid, ["tar", "cf", "-", *ROOTS], limit=LIMIT)
        submission = unpack(data, JAVA)
        return {**{p: b for p, b in files.items() if not JAVA.fullmatch(p)}, **submission}, usage


def build(files):
    with box({**files, "compile.sh": (HERE / "compile.sh").read_bytes()}) as cid:
        checked(cid, ["bash", "compile.sh"])
        raw = checked(cid, ["tar", "cf", "-", "classes"], limit=LIMIT)
        classes = unpack(raw, CLASS)
    return {**classes, **{k: v for k, v in files.items() if "/src/main/resources/" in k},
            "run.sh": (HERE / "run.sh").read_bytes(), "compile.sh": (HERE / "compile.sh").read_bytes()}


def evaluate(binary, steps):
    """A new disposable filesystem for each schedule. Never copy oracle code into it."""
    from decimal import Decimal
    results = []
    with box(binary) as cid:
        checked(cid, ["bash", "compile.sh", "classpath"])
        for step in steps:
            out = checked(cid, ["bash", "run.sh", "state"], stdin=json.dumps(step).encode() + b"\n",
                          timeout=15)
            results.append(json.loads(out, parse_float=Decimal, parse_int=Decimal))
    return results
