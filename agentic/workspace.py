"""A disposable editing container and a portable source snapshot for the v2 grader."""
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile
import tempfile
import uuid
from contextlib import contextmanager
from importlib.util import find_spec

from harness.isolated import IMAGE
from scripts.experiment import prepare

BASE = Path(__file__).parent / "service"
LIMIT = 2_000_000
SUFFIXES = {".py", ".sql", ".json", ".txt", ".toml", ".md"}


def validate(files):
    if not isinstance(files, dict) or len(files) > 512:
        raise ValueError("Invalid source tree")
    for name, content in files.items():
        path = PurePosixPath(name)
        if (path.is_absolute() or ".." in path.parts or str(path) != name
                or "\\" in name or "\0" in name or path.suffix not in SUFFIXES
                or not isinstance(content, str)):
            raise ValueError("Invalid source file")
        content.encode()
    data = json.dumps(files, sort_keys=True, ensure_ascii=False)
    if len(data.encode()) > LIMIT:
        raise ValueError("Oversize submission")
    return data


def baseline():
    return {p.relative_to(BASE).as_posix(): p.read_text(encoding="utf8")
            for p in BASE.rglob("*") if p.suffix in SUFFIXES}


def bundle(files):
    # The locked grader copies one file. Materialize the tree only inside its container.
    data = validate(files)
    return f"""import json, os, runpy, sys, tempfile
from pathlib import Path
root = Path(tempfile.mkdtemp())
for name, text in json.loads({data!r}).items():
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf8')
os.chdir(root)
sys.path.insert(0, str(root))
runpy.run_path('app.py', run_name='__main__')
"""


def export(tasks, files):
    validate(files)
    stream = io.BytesIO()
    with tempfile.TemporaryDirectory() as tmp, tarfile.open(fileobj=stream, mode="w") as tar:
        root = Path(tmp)
        prepare(root, tasks)
        shutil.rmtree(root / "service")
        (root / "service").mkdir()
        for name, content in files.items():
            target = root / "service" / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode())
        for entry in root.iterdir():
            tar.add(entry, arcname=entry.name)
        # Supply only the offline test runner and its Python dependencies.
        for name in ("pytest", "_pytest", "packaging", "pluggy", "iniconfig", "pygments", "py"):
            path = Path(find_spec(name).origin)
            src = path.parent if path.name == "__init__.py" else path
            tar.add(src, arcname=".deps/" + src.name,
                    filter=lambda item: None if "__pycache__" in item.name else item)
    return stream.getvalue()


SNAPSHOT = """
import json, pathlib, sys
root = pathlib.Path('service')
files = {}
if root.is_symlink() or not root.is_dir():
    print('{}')
    sys.exit()
for p in root.rglob('*'):
    if p.is_symlink():
        sys.exit(2)
    if p.is_file() and p.suffix in %r and '__pycache__' not in p.parts:
        files[str(p.relative_to(root))] = p.read_bytes().decode()
data = json.dumps(files, ensure_ascii=False)
if len(data.encode()) > %d:
    sys.exit(2)
print(data, end='')
""" % (sorted(SUFFIXES), LIMIT)


@contextmanager
def sandbox(tasks, files):
    if os.getenv("SRB_ISOLATE") != "1" or os.name != "posix" or os.getuid() == 0:
        raise ValueError("Use an unprivileged Linux Docker worker with SRB_ISOLATE=1")
    name = "srb-edit-" + uuid.uuid4().hex
    archive = export(tasks, files)
    subprocess.run(["docker", "run", "--pull=never", "--rm", "-d", "--name", name,
                    "--network=none", "--read-only", "--cap-drop=ALL", "--log-driver=none",
                    "--security-opt=no-new-privileges", "--user=65534:65534", "--pids-limit=64",
                    "--cpus=1", "--memory=512m", "--tmpfs=/tmp:size=64m,noexec",
                    "--tmpfs=/work:size=32m,mode=1777,noexec", "-w", "/work",
                    "-e", "PYTHONPATH=/work/.deps", IMAGE, "sleep", "infinity"],
                   stdout=subprocess.DEVNULL, timeout=30, check=True)
    try:
        cmd = ["docker", "exec", "-i", name]
        subprocess.run(cmd + ["tar", "xf", "-", "--no-same-owner"], input=archive,
                       timeout=20, check=True)

        def shell(command, seconds):
            # Truncate in the container before crossing the Docker boundary.
            wrapper = ('timeout -k 1 "$1" sh -c "$2" 2>&1; printf "\\nexit=%s\\n" "$?"')
            wrapper = "{ " + wrapper + "; } | head -c 8192"
            result = subprocess.run(cmd + ["sh", "-c", wrapper, "tool", str(min(60, seconds)), command],
                                    capture_output=True, timeout=min(60, seconds) + 3, check=True)
            return result.stdout.decode(errors="replace")

        def snapshot():
            result = subprocess.run(cmd + ["python", "-I", "-c", SNAPSHOT],
                                    capture_output=True, timeout=15, check=True)
            tree = json.loads(result.stdout)
            validate(tree)
            return tree

        yield shell, snapshot
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=20, check=True)
