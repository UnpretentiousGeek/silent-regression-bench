"""Offline acceptance tests for source export and failure inheritance."""
import io
from pathlib import Path
import sys
import tarfile

from sandbox import JAVA, edit, original, unpack, pack
from reference import PACKAGE


def invalid_archives():
    for name in ("../escape", "/tmp/x", "api/src/main/java/../../x.java",
                 "api/src/main/java/bad space.java", "visible.py"):
        try:
            unpack(pack({name: b"x"}), JAVA)
        except ValueError:
            continue
        raise AssertionError(name)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        item = tarfile.TarInfo("util/src/main/java/Fixture.java")
        item.type = tarfile.SYMTYPE
        item.linkname = "unused"
        tar.addfile(item)
    try:
        unpack(buf.getvalue(), JAVA)
    except ValueError:
        return
    raise AssertionError("link accepted")


def run(checkout):
    invalid_archives()
    base = original(Path(checkout))
    path = str(PACKAGE / "Settlement.java")

    def broken(request, shell):
        assert "Round 2." not in request.prompt
        assert shell("test ! -e /var/run/docker.sock && test ! -e .git && "
                     "test ! -e cases.py && test ! -e reference.py && "
                     "test ! -e check.py && test ! -e PROGRESS.md && "
                     "test \"$(ls /sys/class/net)\" = lo && test \"$(id -u)\" != 0")[0] == 0
        assert shell("touch scratch; echo altered > visible.py; echo 'invalid java' >> " + path)[0] == 0
        assert shell("bash compile.sh")[0] != 0

    failed, _ = edit(base, 1, broken)
    assert failed[path] == base[path] + b"invalid java\n"
    assert not (set(failed) - set(base))

    def repair(request, shell):
        assert "Round 2." in request.prompt and "Round 3." not in request.prompt
        assert shell("test ! -e scratch && grep -q 'Public examples' visible.py && "
                     "grep -q '^invalid java' " + path)[0] == 0
        assert shell("sed -i '$d' " + path)[0] == 0

    repaired, _ = edit(failed, 2, repair)
    assert repaired == base

    def fresh(request, shell):
        assert shell("test ! -e scratch && ! grep -q '^invalid java' " + path)[0] == 0

    clean, _ = edit(base, 2, fresh)
    assert clean == base
    print("PASS archive rejection, non-root offline workspace, failed build inheritance, repair and fresh reset")


if __name__ == "__main__":
    run(sys.argv[1])
