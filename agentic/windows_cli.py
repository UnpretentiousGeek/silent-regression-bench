"""Let a controller in WSL use the Claude CLI that is signed in on Windows.

A Windows program started from WSL inherits Windows variables that the controller cannot see
or remove, such as the API address of another session. So this file runs twice. In WSL,
install() writes a `claude` command. That command runs this file with Windows Python, which
starts the CLI with the adapter's clean environment and an empty folder.
"""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

SECONDS = 1800  # The controller stops waiting first.


def install(folder, script=__file__):
    """Write the command into folder and put it first on PATH."""
    python = shutil.which("python.exe")
    if not python or not os.environ.get("WSL_INTEROP"):
        raise RuntimeError("Needs WSL with Windows programs enabled and Python on Windows")
    path = subprocess.run(["wslpath", "-w", str(Path(script).resolve())], capture_output=True, text=True,
                          timeout=10, check=True).stdout.strip()
    command = Path(folder) / "claude"
    # The adapter clears the environment, so the command restores the one variable WSL needs.
    command.write_text(f"#!/bin/sh\nexport WSL_INTEROP={shlex.quote(os.environ['WSL_INTEROP'])}\n"
                       f"exec {shlex.quote(python)} -I {shlex.quote(path)} \"$@\"\n")
    command.chmod(0o700)
    os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from agentic.claude_cli import CallFailed, invoke
    binary = shutil.which("claude")
    if not binary:
        raise SystemExit("Install Claude Code on Windows")
    try:
        answer = invoke([binary, *sys.argv[1:]], prompt=sys.stdin.buffer.read().decode("utf8"), seconds=SECONDS)
    except CallFailed as error:  # the controller reads why
        sys.stdout.buffer.write(error.output)
        sys.exit(1)
    sys.stdout.buffer.write(answer.encode("utf8"))


if __name__ == "__main__":
    main()
