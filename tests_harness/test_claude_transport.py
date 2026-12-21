"""Exercise the installed Claude executable against a local, credential-free fake API."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import subprocess
import shutil
from threading import Thread

import pytest

from agentic import claude_cli, run
from scripts.experiment import Request


@pytest.mark.skipif(os.getenv("SRB_TEST_CLAUDE") != "1", reason="Requires installed Claude Code")
def test_local_cli_transport(tmp_path, monkeypatch):
    requests = []
    responses = iter(["DONE", "DONE",
                      "echo offline-canary > service/marker.txt && cat service/marker.txt", "DONE"])
    model = "claude-sonnet-4-6"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.path.split("?")[0] != "/v1/messages":
                self.send_error(404)
                return
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if data["model"] != model:
                self.send_error(400)
                return
            requests.append(data)
            message = dict(id="msg_test", type="message", role="assistant", model=model,
                           stop_reason=None, stop_sequence=None, content=[],
                           usage=dict(input_tokens=12, output_tokens=1, cache_creation_input_tokens=0,
                                      cache_read_input_tokens=0))
            events = [
                dict(type="message_start", message=message),
                dict(type="content_block_start", index=0, content_block=dict(type="text", text="")),
                dict(type="content_block_delta", index=0, delta=dict(type="text_delta", text=next(responses))),
                dict(type="content_block_stop", index=0),
                dict(type="message_delta", delta=dict(stop_reason="end_turn", stop_sequence=None),
                     usage=dict(output_tokens=2)),
                dict(type="message_stop"),
            ]
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for event in events:
                self.wfile.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    execute = subprocess.run

    def local(args, **kwargs):
        if args[0] == "docker":
            return execute(args, **kwargs)
        assert args[0] == shutil.which("claude")
        if args[1] == "auth":
            status = dict(loggedIn=True, authMethod="claude.ai", apiProvider="firstParty",
                          subscriptionType="pro")
            return subprocess.CompletedProcess(args, 0, json.dumps(status).encode())
        env = kwargs["env"]
        assert not any(k.startswith("ANTHROPIC") for k in env)
        env.update(HOME=str(tmp_path), USERPROFILE=str(tmp_path),
                   CLAUDE_CONFIG_DIR=str(tmp_path / "empty-config"),
                   ANTHROPIC_API_KEY="offline-placeholder",
                   ANTHROPIC_BASE_URL=f"http://127.0.0.1:{server.server_port}")
        return execute(args, **kwargs)

    monkeypatch.setattr(subprocess, "run", local)
    try:
        agent = claude_cli.ClaudeCLI(model)
        for prompt in ("round-one-canary", "round-two-canary"):
            reply = agent(Request((), "", prompt, 100, 0, seconds=40))
            assert reply.source == "DONE" and (reply.input_tokens, reply.output_tokens) == (12, 2)
        assert len(requests) == 2
        for request in requests:
            assert request["model"] == model and not request.get("tools")
            assert len(request["messages"]) == 1
        assert "round-one-canary" not in json.dumps(requests[1])
        assert "round-two-canary" in json.dumps(requests[1])
        if os.getenv("SRB_TEST_DOCKER") == "1":
            monkeypatch.setenv("SRB_ISOLATE", "1")
            tasks = ("partial_refunds",)
            files = run.baseline()
            row = run.round_record("upgrade", tasks, files, run.Budget())
            result = run.edit(agent, "upgrade", tasks, files, 0, row)
            assert result["marker.txt"] == "offline-canary\n"
            assert row["stop"] == "submitted" and row["turns"] == 2
            assert "round-two-canary" not in json.dumps(requests[2])
            assert "Output:\noffline-canary" in str(requests[3]["messages"][0]["content"]).replace("\\n", "\n")
            assert not any(r.get("tools") for r in requests)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
