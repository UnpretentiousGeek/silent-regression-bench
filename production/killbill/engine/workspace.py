"""Rehearse editing and compilation offline. Never deploy the returned code."""
from pathlib import Path
import sys
import tempfile

from export import export, ROOT
from requirements_engine import prompt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "study"))
from sandbox import box, checked, JAVA, ROOTS, LIMIT, unpack, HERE


def prepare(checkout, level):
    with tempfile.TemporaryDirectory() as tmp:
        tree = Path(tmp) / "engine"
        export(checkout, tree, 0)
        files = {p.relative_to(tree).as_posix(): p.read_bytes() for p in tree.rglob("*") if p.is_file()}
    files["compile.sh"] = (HERE / "compile.sh").read_bytes()
    files["REQUEST.md"] = prompt(level).encode()
    schema = Path(__file__).with_name("schema.sql").read_text()
    files["schema.sql"] = (schema.split("INSERT INTO")[0] + "CREATE TABLE merchant_dispatch"
                           + schema.split("CREATE TABLE merchant_dispatch")[1]).encode()
    return files


def rehearse(checkout):
    files = prepare(checkout, 5)
    target = str(ROOT / "core/merchant/Dispatch.java")
    with box(files) as cid:
        checked(cid, ["bash", "-ec", f"""
            test "$(ls /sys/class/net)" = lo
            test ! -e /var/run/docker.sock
            test ! -e .git
            test ! -e gateway.py
            test ! -e client.py
            test ! -e export.py
            test ! -e {ROOT}/core/merchant/Limit.java
            grep -q 'Round 5' REQUEST.md
            grep -q 'class Dispatch' {target}
            sed -i 's/int retries = 0;/int retries = Integer.valueOf(0);/' {target}
            bash compile.sh
        """])
        sources = unpack(checked(cid, ["tar", "cf", "-", *ROOTS], limit=LIMIT), JAVA)
    expected = {k: v for k, v in files.items() if JAVA.fullmatch(k)}
    expected[target] = expected[target].replace(b"int retries = 0;", b"int retries = Integer.valueOf(0);")
    assert expected[target] != files[target] and sources == expected
    print("Offline source round trip passed", len(sources))


if __name__ == "__main__":
    rehearse(sys.argv[1])
