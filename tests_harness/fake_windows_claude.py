"""Stands in for agentic/windows_cli.py on Windows. The installed CLI talks to a fake API on loopback.

It reads replies.json from its own folder and picks the reply from the number of turns in the prompt.
The CLI gets an empty profile and a placeholder key, so it cannot reach the real account.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

setup = json.loads(Path(__file__).with_name("replies.json").read_text(encoding="utf8"))
sys.path.insert(0, setup["root"])
from agentic import claude_cli  # noqa: E402


class API(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path.split("?")[0] != "/v1/messages" or data["model"] != setup["model"] or data.get("tools"):
            self.send_error(400)
            return
        text = setup["replies"][json.dumps(data["messages"]).count("Next command or DONE:")]
        if isinstance(text, dict):  # refuse once, as the API does at the usage limit, and answer the next try
            marker = Path(__file__).with_name("refused")
            if not marker.exists():
                marker.touch()
                body = json.dumps(dict(type="error", error=dict(type="rate_limit_error", message="limit reached"))).encode()
                self.send_response(429)
                for name, value in (("Content-Type", "application/json"), ("Content-Length", len(body)), ("retry-after", 7200),
                                    ("anthropic-ratelimit-unified-status", "rejected"),
                                    ("anthropic-ratelimit-unified-reset", int(time.time()) + 7200)):
                    self.send_header(name, str(value))
                self.end_headers()
                self.wfile.write(body)
                return
            text = text["refuse_once"]
        usage = dict(input_tokens=12, output_tokens=1, cache_creation_input_tokens=0, cache_read_input_tokens=0)
        message = dict(id="msg_test", type="message", role="assistant", model=setup["model"], stop_reason=None,
                       stop_sequence=None, content=[], usage=usage)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for event in (dict(type="message_start", message=message),
                      dict(type="content_block_start", index=0, content_block=dict(type="text", text="")),
                      dict(type="content_block_delta", index=0, delta=dict(type="text_delta", text=text)),
                      dict(type="content_block_stop", index=0),
                      dict(type="message_delta", delta=dict(stop_reason="end_turn", stop_sequence=None), usage=dict(output_tokens=2)),
                      dict(type="message_stop")):
            self.wfile.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())


def main():
    args = sys.argv[1:]
    if args[0] == "auth":
        print(json.dumps(dict(loggedIn=True, authMethod="claude.ai", subscriptionType="pro", apiProvider="firstParty")))
        return
    server = ThreadingHTTPServer(("127.0.0.1", 0), API)
    Thread(target=server.serve_forever, daemon=True).start()
    execute = subprocess.run
    with tempfile.TemporaryDirectory(prefix="srb-fake-") as home:
        def offline(command, **kwargs):
            env = kwargs["env"]
            leaked = [name for name in env if name.startswith(("ANTHROPIC", "CLAUDE")) and name != "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"]
            if leaked:
                raise SystemExit(f"Inherited settings reached the CLI: {leaked}")
            env.update(USERPROFILE=home, HOME=home, CLAUDE_CONFIG_DIR=home, ANTHROPIC_API_KEY="offline-placeholder",
                       ANTHROPIC_BASE_URL=f"http://127.0.0.1:{server.server_port}")
            return execute(command, **kwargs)
        subprocess.run = offline
        prompt = sys.stdin.buffer.read().decode("utf8")
        try:
            answer = claude_cli.invoke([shutil.which("claude"), *args], prompt=prompt, seconds=60)
        except claude_cli.CallFailed as error:
            sys.stdout.buffer.write(error.output)
            sys.stdout.flush()
            sys.exit(1)
    sys.stdout.buffer.write(answer.encode("utf8"))


if __name__ == "__main__":
    main()
