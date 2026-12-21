"""Launch the separately approved incremental Claude CLI exploration."""
import argparse
import json
import os
from pathlib import Path
import subprocess

from agentic.claude_cli import ClaudeCLI
from agentic.run import study
from scripts.experiment import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, help="Exact Claude model ID, no alias")
    parser.add_argument("--output", required=True, type=Path, help="New private directory outside Git")
    parser.add_argument("--confirm-subscription-only", action="store_true",
                        help="Confirm approval, included usage and disabled extra billing")
    args = parser.parse_args()
    dest = args.output.resolve()
    if dest.is_relative_to(ROOT):
        parser.error("Keep private reports outside the checkout")
    if not args.confirm_subscription_only:
        parser.error("Confirm approval and subscription-only usage before starting")
    if (os.name != "posix" or os.getuid() == 0 or os.getenv("SRB_ISOLATE") != "1"
            or os.getenv("DOCKER_HOST") or os.getenv("DOCKER_CONTEXT")
            or subprocess.check_output(["docker", "context", "show"], text=True).strip() != "default"):
        parser.error("Use an isolated Linux worker with the default local Docker engine")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT):
        parser.error("Use a clean checkout of the approved revision")
    os.umask(0o077)
    dest.mkdir(mode=0o700)
    agent = ClaudeCLI(args.model)

    def save(report):
        report["git_revision"] = revision
        temp = dest / "pending.json"
        temp.write_text(json.dumps(report), encoding="utf8")
        temp.replace(dest / "report.json")

    study(agent, checkpoint=save)


if __name__ == "__main__":
    main()
