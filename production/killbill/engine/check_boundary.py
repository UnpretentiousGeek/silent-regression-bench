"""Local acceptance controls. Run from Linux with the pinned images cached."""
import io
from pathlib import Path
import sys
import tarfile
from unittest.mock import patch

from submit import (CLASS, LIMIT, JAVA, compile_snapshot, deployment, docker, inspect_app,
                    pack, submit, unpack)
from validate_host import reference


def reject_inputs():
    for candidate in (pack({"visible.py": b""}), pack({"../Foo.java": b""}),
                      pack({"api/src/main/java/Other.class": b""}),
                      pack({"payment/src/main/java/Oversized.java": b" " * (1024**2 + 1)}),
                      bytes(LIMIT + 1)):
        try:
            unpack(candidate, JAVA)
        except ValueError:
            continue
        raise AssertionError("invalid path or size accepted")
    for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE, tarfile.REGTYPE):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode="w") as archive:
            member = tarfile.TarInfo("api/src/main/java/Fixture.java")
            member.type = kind
            member.linkname = "placeholder" if kind in (tarfile.SYMTYPE, tarfile.LNKTYPE) else ""
            archive.addfile(member)
            if kind == tarfile.REGTYPE:
                archive.addfile(member)
        try:
            unpack(stream.getvalue(), JAVA)
        except ValueError:
            continue
        raise AssertionError("invalid archive member accepted")
    print("Rejected nine malformed source snapshots", flush=True)


def run(checkout):
    reject_inputs()
    sources = reference(checkout)
    target = next(p for p in sources if p.endswith("/merchant/Dispatch.java"))
    bad = dict(sources)
    bad[target] += b"\ninvalid Java\n"
    assert submit(pack(bad), checkout, 5) == {"status": "failed_build"}
    print("Invalid Java classified separately", flush=True)
    # Use a neutral source edit, then observe isolation from a trusted controller.
    assert sources[target].count(b"int retries = 0;") == 1
    sources[target] = sources[target].replace(b"int retries = 0;", b"int retries = Integer.valueOf(0);")
    binary = compile_snapshot(pack(sources), checkout)
    assert all(name.endswith(".class") for name in unpack(binary, CLASS))
    try:
        with deployment(binary) as (gw, restart):
            name = gw[:-3]
            docker("exec", gw, "touch", "/tmp/grade-marker")
            for suffix in ("first", "second"):
                app = name + "-" + suffix
                inspect_app(app, gw)
                docker("exec", gw, "test", "-f", "/tmp/grade-marker")
                docker("exec", app, "bash", "-ec", """
                    test ! -e /tmp/grade-marker
                    test ! -e /tmp/provider
                    test ! -e /tmp/editor-marker
                    test ! -e /var/run/docker.sock
                    test "$(ls /sys/class/net)" = lo
                    grep -Eq '^CapEff:[[:space:]]+0+$' /proc/self/status
                    grep -Eq '^NoNewPrivs:[[:space:]]+1$' /proc/self/status
                    grep -Eq '^Seccomp:[[:space:]]+2$' /proc/self/status
                    touch /tmp/editor-marker
                """)
                if suffix == "first":
                    restart()
            print("Application and grader markers isolated on both boots", flush=True)
            raise InterruptedError("simulated cancellation")
    except InterruptedError:
        assert not docker("ps", "-aq", "--filter", "name=" + name).strip()
        print("Cleanup verified on interruption", flush=True)

    with patch("submit.inspect_app", side_effect=RuntimeError("deny configuration")):
        try:
            with deployment(binary):
                raise AssertionError("isolation rejection was ignored")
        except RuntimeError as error:
            assert str(error) == "deny configuration"
    print("Injected preflight rejection blocked launch", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    run(Path(sys.argv[1]))
