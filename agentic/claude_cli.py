"""Exploratory Claude Code transport. Only the harness executes shell commands."""
import json
import math
import os
import shutil
import subprocess
import tempfile
import time

from scripts.experiment import Reply

USAGE = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


class CallFailed(RuntimeError):
    """The CLI ended with an error. output is what it printed."""

    def __init__(self, output=b""):
        super().__init__("Claude CLI failed. Reconcile usage before retrying.")
        self.output = output

    @property
    def refused(self):
        """The status if the API refused the call for now and used no tokens, such as 429 at a usage limit. Else None."""
        try:
            data = json.loads(self.output)
            status, usage = data["api_error_status"], data["usage"]
            unused = not data["modelUsage"] and not any(usage[k] for k in USAGE)
        except (ValueError, KeyError, TypeError):
            return None
        return status if unused and type(status) is int and (status == 429 or status >= 500) else None


def invoke(args, *, prompt="", seconds=15):
    # A dedicated account holds the subscription. Never forward provider credentials,
    # repository paths, CI secrets, custom endpoints or inherited session settings.
    env = {key: os.environ[key] for key in ("HOME", "PATH", "LANG", "USER", "SYSTEMROOT",
                                          "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP")
           if key in os.environ}
    env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
    with tempfile.TemporaryDirectory(prefix="srb-client-") as work:
        result = subprocess.run(args, input=prompt.encode(), cwd=work, env=env,
                                timeout=seconds, capture_output=True)
    if result.returncode:
        raise CallFailed(result.stdout)
    return result.stdout.decode("utf8").strip()


def parse_result(data, model):
    if (data.get("type") != "result" or data.get("subtype") != "success"
            or data.get("is_error") is not False or data.get("num_turns") != 1
            or not isinstance(data.get("result"), str) or not data["result"].strip()
            or data.get("stop_reason") != "end_turn"):
        raise ValueError("Incomplete or unexpected Claude response")
    if list(data.get("modelUsage", {})) != [model]:
        raise ValueError("Unexpected Claude model or fallback")
    usage = data.get("usage", {})
    if any(type(usage.get(k)) is not int or usage[k] < 0 for k in USAGE):
        raise ValueError("Missing or invalid CLI usage")
    tokens = {k: usage[k] for k in USAGE}
    inputs = sum(tokens[k] for k in USAGE[:3])
    cost = data.get("total_cost_usd")
    if (not inputs or not tokens["output_tokens"] or type(cost) not in (int, float)
            or not math.isfinite(cost) or cost < 0):
        raise ValueError("Invalid CLI token counts or price estimate")
    return Reply(data["result"], inputs, tokens["output_tokens"], cost), tokens


SYSTEM = "Respond with one shell script for the isolated editor or DONE."


class ClaudeCLI:
    def __init__(self, model, system=SYSTEM):
        if not model.startswith("claude-") or not model.replace("-", "").isalnum():
            raise ValueError("Specify the full model ID")
        self.binary = shutil.which("claude")
        if not self.binary:
            raise RuntimeError("Install Claude Code on the Linux controller")
        self.model = model
        self.system = system
        self.version = invoke([self.binary, "--version"])
        help_text = invoke([self.binary, "--help"])
        for flag in ("--restricted", "--tools", "--strict-mcp-config", "--no-session-persistence",
                     "--disable-slash-commands", "--effort", "--system-prompt"):
            if flag not in help_text:
                raise RuntimeError(f"Claude CLI lacks {flag}")
        self.turns = []
        self.blocked = False

    def check_subscription(self, seconds=15):
        status = json.loads(invoke([self.binary, "auth", "status", "--json"], seconds=seconds))
        if (status.get("loggedIn") is not True or status.get("authMethod") != "claude.ai"
                or status.get("subscriptionType") != "pro" or status.get("apiProvider") != "firstParty"):
            raise RuntimeError("Claude Pro subscription authentication required")

    def __call__(self, request):
        if self.blocked:
            raise RuntimeError("Reconcile the previous CLI request")
        self.blocked = True
        deadline = time.monotonic() + request.seconds
        self.check_subscription(min(15, request.seconds))
        args = [self.binary, "--print", "--output-format", "json", "--model", self.model,
                "--effort", "high", "--restricted", "--strict-mcp-config", "--tools", "",
                "--no-session-persistence", "--disable-slash-commands", "--no-chrome",
                "--system-prompt", self.system]
        seconds = deadline - time.monotonic()
        if seconds <= 0:
            raise TimeoutError("No time left after authentication")
        data = json.loads(invoke(args, prompt=request.prompt, seconds=seconds))
        reply, counts = parse_result(data, self.model)
        self.turns.append(dict(model=self.model, **counts, estimated_usd=reply.cost_usd))
        self.blocked = False
        return reply
