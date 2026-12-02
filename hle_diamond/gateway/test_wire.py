"""Exercise the pinned LiteLLM proxy against loopback-only Gemini and GPT upstreams."""

import base64
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PYTHON = Path(sys.executable)
if not (PYTHON.parent / "litellm").is_file():
    PYTHON = ROOT / "jobs/hle-gateway/venv/bin/python"
CLIENT_KEY = "sk-an-experiment-client"
GOOGLE_KEY = "fixture-google-upstream"
GPT_KEY = "sk-fixture-gpt-upstream"
GEMINI_ID = "gemini-4-hydrogen"
GPT_ID = "gpt-6.2-sol"
IMAGE_B64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC"
SIGNATURE = base64.b64encode(b"fixture:opaque provider signature").decode()
SCHEMA = {"type": "object", "properties": {"n": {"type": "integer"}}, "required": ["n"]}
TOOL = {"name": "lookup", "description": "Look up n"}
USAGE = {"promptTokenCount": 23, "candidatesTokenCount": 4, "totalTokenCount": 27,
         "cachedContentTokenCount": 3}


def google_upstream(handler, body):
    parts = [p for content in body["contents"] for p in content["parts"]]
    if any("function_response" in part for part in parts):
        reply = {"text": "The tool returned fixture-result."}
    else:
        reply = {"functionCall": handler.server.google_call, "thoughtSignature": SIGNATURE}
    data = {"responseId": "google-fixture", "modelVersion": GEMINI_ID, "usageMetadata": USAGE,
            "candidates": [{"index": 0, "finishReason": "STOP", "content": {"role": "model", "parts": [reply]}}]}
    if ":streamGenerateContent" in handler.path:
        return handler.sse([(None, data)])
    return handler.json(data)


def gpt_upstream(handler, body):
    call_id = "call_wire_lookup"
    has_result = any(item.get("type") == "function_call_output" for item in body["input"])
    if has_result:
        item = {"type": "message", "id": "msg_wire_done", "role": "assistant", "status": "completed",
                "content": [{"type": "output_text", "text": "lookup confirmed", "annotations": []}]}
    else:
        item = {"type": "function_call", "id": "fc_wire_lookup", "call_id": call_id,
                "name": "lookup", "arguments": '{"item":"color"}', "status": "completed"}
    response = {"id": "resp_wire_gpt", "object": "response", "created_at": 10, "status": "completed",
                "model": GPT_ID, "output": [item], "tools": [], "tool_choice": "auto",
                "parallel_tool_calls": False, "usage": {"input_tokens": 12, "output_tokens": 5, "total_tokens": 17,
                                                       "input_tokens_details": {"cached_tokens": 3},
                                                       "output_tokens_details": {"reasoning_tokens": 2}}}
    if not body.get("stream"):
        return handler.json(response)
    events = []
    def emit(kind, **fields):
        events.append((kind, {"type": kind, "sequence_number": len(events), **fields}))
    emit("response.created", response={**response, "status": "in_progress", "output": [], "usage": None})
    location = {"output_index": 0, "item_id": item["id"]}
    if has_result:
        emit("response.output_item.added", output_index=0, item={**item, "status": "in_progress", "content": []})
        emit("response.output_text.delta", **location, content_index=0, delta=item["content"][0]["text"])
    else:
        emit("response.output_item.added", output_index=0, item={**item, "status": "in_progress", "arguments": ""})
        emit("response.function_call_arguments.delta", **location, delta='{"item":')
        emit("response.function_call_arguments.delta", **location, delta='"color"}')
        emit("response.function_call_arguments.done", **location, arguments=item["arguments"], name=item["name"])
    emit("response.output_item.done", output_index=0, item=item)
    emit("response.completed", response=response)
    return handler.sse(events)


class Upstream(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.append((self.path, {k.lower(): v for k, v in self.headers.items()}, body))
        if self.path.startswith(f"/v1beta/models/{GEMINI_ID}:"):
            return google_upstream(self, body)
        if self.path == "/v1/responses":
            return gpt_upstream(self, body)
        self.json({"error": {"message": "Unconfigured synthetic upstream route"}}, status=404)

    def send(self, payload, mime, status):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def json(self, obj, status=200):
        self.send(json.dumps(obj).encode(), "application/json", status)

    def sse(self, events):
        chunks = [(f"event: {name}\n" if name else "") + f"data: {json.dumps(data)}\n\n" for name, data in events]
        self.send("".join(chunks).encode(), "text/event-stream", 200)

    def log_message(self, *_):
        pass


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def completed_response(events):
    return next(event["response"] for event in events if event["type"] == "response.completed")


def messages_tool(events):
    block = next(e["content_block"] for e in events
                 if e["type"] == "content_block_start" and e["content_block"]["type"] == "tool_use")
    args = "".join(e["delta"]["partial_json"] for e in events
                   if e["type"] == "content_block_delta" and e["delta"]["type"] == "input_json_delta")
    return dict(block, input=json.loads(args) if args else block["input"])


@unittest.skipUnless(PYTHON.is_file(), "install gateway/requirements.txt in jobs/hle-gateway/venv")
class GatewayWireTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = cls.enterClassContext(tempfile.TemporaryDirectory())
        cls.calls = []
        cls.server = server = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
        server.calls = cls.calls
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(server.shutdown)
        cls.upstream_url = f"http://127.0.0.1:{server.server_port}"
        port = free_port()
        cls.url = f"http://127.0.0.1:{port}/v1"
        log = cls.enterClassContext(open(Path(tmp) / "proxy.log", "w+"))
        env = {"PATH": os.environ.get("PATH", ""), "HOME": tmp, "HLE_GATEWAY_KEY": CLIENT_KEY,
               "HLE_GOOGLE_BASE_URL": cls.upstream_url, "HLE_GOOGLE_KEY": GOOGLE_KEY,
               "GPT_BASE_URL": cls.upstream_url + "/v1", "GPT_API_KEY": GPT_KEY}
        proc = subprocess.Popen([str(PYTHON), "-m", "hle_diamond.gateway.serve", "--host", "127.0.0.1",
                                 "--port", str(port), "--runtime-dir", tmp], cwd=ROOT, env=env,
                                stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        def stop():
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=5)
        cls.addClassCleanup(stop)
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline and proc.poll() is None:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=.2):
                    break
            except OSError:
                time.sleep(.1)
        else:
            log.seek(0)
            raise RuntimeError("Fixture proxy did not start: " + log.read()[-1500:])
        cls.client_env = (Path(tmp) / "client.env").read_text()

    def setUp(self):
        self.calls.clear()
        self.server.google_call = {"name": "lookup", "id": "call_native_google", "args": {"n": 7}}

    def post(self, path, body, key=CLIENT_KEY):
        headers = {"Content-Type": "application/json"}
        if path == "/messages":
            headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
        else:
            headers["Authorization"] = "Bearer " + key
        req = urllib.request.Request(self.url + path, data=json.dumps(body).encode(), headers=headers)
        try:
            response = urllib.request.urlopen(req, timeout=20)
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            payload = response.read().decode()
            for secret in (GOOGLE_KEY, GPT_KEY):
                self.assertNotIn(secret, payload)
            if "text/event-stream" in response.headers.get("Content-Type", ""):
                parsed = [json.loads(line[5:]) for line in payload.splitlines()
                          if line.startswith("data:") and line[5:].strip() != "[DONE]"]
            else:
                parsed = json.loads(payload) if "json" in response.headers.get("Content-Type", "") else payload
            return response.status, parsed

    def messages(self, body, key=CLIENT_KEY):
        return self.post("/messages", body, key)

    def test_auth_and_model_rejections_never_contact_an_upstream(self):
        self.assertEqual(self.client_env.splitlines(), [f"export HLE_GATEWAY_URL={self.url}",
                                                        f"export HLE_GATEWAY_KEY={CLIENT_KEY}"])
        for path, body, key, expected in (
            ("/responses", {"model": GEMINI_ID, "input": "hi"}, "sk-wrong", (401,)),
            ("/messages", {"model": "unconfigured", "messages": []}, CLIENT_KEY, (404,)),
            ("/responses", {"model": GPT_ID, "unexpected_field": True}, CLIENT_KEY, (400,)),
            ("/chat/completions", {"model": GPT_ID, "messages": []}, CLIENT_KEY, (403,)),
            # LiteLLM's own pre-auth guard can return 500 when installed without its optional Prisma layer.
            ("/responses", {"model": GPT_ID, "api_base": self.upstream_url, "input": "hi"}, CLIENT_KEY, (400, 403, 500)),
        ):
            with self.subTest(path=path, model=body["model"]):
                status, _ = self.post(path, body, key)
                self.assertIn(status, expected)
        self.assertEqual(self.calls, [])

    def test_gemini_tool_roundtrip_in_both_streaming_transports(self):
        for path in ("/responses", "/messages"):
            with self.subTest(path=path):
                self.calls.clear()
                if path == "/responses":
                    content = [{"type": "input_text", "text": "Inspect and call lookup."},
                               {"type": "input_image", "image_url": "data:image/png;base64," + IMAGE_B64}]
                    history = [{"role": "user", "content": content}]
                    request = {"model": GEMINI_ID, "stream": True, "input": history, "reasoning": {"effort": "xhigh"},
                               "prompt_cache_key": "codex-session-cache-affinity",
                               "tools": [{"type": "function", **TOOL, "parameters": SCHEMA}]}
                else:
                    content = [{"type": "text", "text": "Inspect and call lookup."},
                               {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": IMAGE_B64}}]
                    history = [{"role": "user", "content": content}]
                    request = {"model": GEMINI_ID, "stream": True, "messages": history, "max_tokens": 256,
                               "output_config": {"effort": "xhigh"}, "tools": [{**TOOL, "input_schema": SCHEMA}]}
                status, events = self.post(path, request)
                self.assertEqual(status, 200, events)
                if path == "/responses":
                    completed = completed_response(events)
                    tool = next(item for item in completed["output"] if item["type"] == "function_call")
                    self.assertEqual((tool["name"], json.loads(tool["arguments"])), ("lookup", {"n": 7}))
                    self.assertTrue(tool["call_id"])
                    history.extend([tool, {"type": "function_call_output", "call_id": tool["call_id"],
                                          "output": "fixture-result"}])
                else:
                    tool = messages_tool(events)
                    self.assertEqual((tool["name"], tool["input"]), ("lookup", {"n": 7}))
                    self.assertTrue(tool["id"])
                    history.extend([{"role": "assistant", "content": [tool]}, {"role": "user", "content": [
                        {"type": "tool_result", "tool_use_id": tool["id"], "content": "fixture-result"}]}])
                status, events = self.post(path, request)
                self.assertEqual(status, 200, events)
                self.assertIn("fixture-result", json.dumps(events))
                if path == "/responses":
                    usage = completed_response(events)["usage"]
                    self.assertEqual((usage["input_tokens"], usage["output_tokens"]), (23, 4))
                    self.assertEqual(usage["input_tokens_details"]["cached_tokens"], 3)
                else:
                    start = next(e["message"] for e in events if e["type"] == "message_start")
                    delta = next(e for e in events if e["type"] == "message_delta")
                    usage = start["usage"] | delta["usage"]
                    self.assertEqual((usage["input_tokens"], usage["cache_read_input_tokens"]), (20, 3))
                    self.assertEqual(usage["output_tokens"], 4)
                self.assertEqual(len(self.calls), 2)
                for upstream_path, headers, body in self.calls:
                    self.assertTrue(upstream_path.startswith(f"/v1beta/models/{GEMINI_ID}:streamGenerateContent"))
                    self.assertNotIn(CLIENT_KEY, str(headers))
                    self.assertIn(GOOGLE_KEY, upstream_path + str(headers))
                    self.assertNotIn(GPT_KEY, upstream_path + str(headers))
                    self.assertEqual(body["generationConfig"]["thinkingConfig"], {"thinkingLevel": "XHIGH", "includeThoughts": True})
                    self.assertEqual(body["tools"][0]["function_declarations"][0]["name"], "lookup")
                    parts = [p for content in body["contents"] for p in content["parts"]]
                    self.assertEqual(next(p["inline_data"]["data"] for p in parts if "inline_data" in p), IMAGE_B64)
                called = next(p for p in parts if "function_call" in p)
                self.assertEqual(called["function_call"]["args"], {"n": 7})
                self.assertEqual(called.get("thoughtSignature"), SIGNATURE)
                result = next(p["function_response"] for p in parts if "function_response" in p)
                self.assertEqual((called["function_call"]["id"], result["id"]), ("call_native_google", "call_native_google"))
                self.assertEqual(result["name"], "lookup")
                self.assertIn("fixture-result", json.dumps(result["response"]))

    @unittest.skipUnless(shutil.which("claude"), "install Claude Code for native tool signature verification")
    def test_claude_cli_preserves_opaque_gemini_signature(self):
        from agents.target_harnesses import run_target

        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            path = work / "fixture.txt"
            path.write_text("fixture-result")
            self.server.google_call.update(name="Read", args={"file_path": str(path)})
            result = run_target("claude", prompt=f"Read {path} and report the value.", work_dir=work,
                                output_dir=work / "logs", timeout=40, api_key=CLIENT_KEY,
                                model={"model": GEMINI_ID, "protocol": "anthropic-messages",
                                       "base_url": self.url, "thinking": "low"})
        self.assertEqual(result["status"], "completed", result["error"])
        self.assertEqual(len(self.calls), 2)
        parts = [p for msg in self.calls[-1][2]["contents"] for p in msg["parts"]]
        call = next(p for p in parts if "function_call" in p)
        response = next(p["function_response"] for p in parts if "function_response" in p)
        self.assertEqual(call["thoughtSignature"], SIGNATURE)
        self.assertEqual(call["function_call"]["id"], response["id"])
        self.assertIn("fixture-result", json.dumps(response["response"]))

    def test_claude_messages_to_gpt_responses(self):
        first = {"role": "user", "content": [{"type": "text", "text": "Look up the image color."},
                 {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": IMAGE_B64}}]}
        schema = {"type": "object", "properties": {"item": {"type": "string"}}, "required": ["item"]}
        body = {"model": GPT_ID, "stream": True, "max_tokens": 128, "output_config": {"effort": "max"},
                "messages": [first], "tools": [{"name": "lookup", "description": "Look up a value",
                                               "input_schema": schema}]}
        before = len(self.calls)
        status, events = self.messages(body)
        self.assertEqual(status, 200, events)
        self.assertEqual(len(self.calls), before + 1)
        path, headers, upstream = self.calls[-1]
        self.assertEqual(path, "/v1/responses")
        self.assertEqual(headers.get("authorization"), "Bearer " + GPT_KEY)
        self.assertNotIn(CLIENT_KEY, str(headers))
        self.assertNotIn(GOOGLE_KEY, str(headers))
        self.assertEqual((upstream["model"], upstream["reasoning"]["effort"], upstream["stream"]),
                         (GPT_ID, "max", True))
        self.assertEqual(upstream["max_output_tokens"], 128)
        parts = [part for item in upstream["input"] for part in item.get("content", []) if isinstance(part, dict)]
        self.assertIn("data:image/png;base64," + IMAGE_B64,
                      [part["image_url"] for part in parts if part["type"] == "input_image"])
        self.assertEqual((upstream["tools"][0]["name"], upstream["tools"][0]["parameters"]), ("lookup", schema))
        self.assertEqual(events[0]["type"], "message_start")
        self.assertEqual(events[-1]["type"], "message_stop")
        tool = next(e["content_block"] for e in events
                    if e["type"] == "content_block_start" and e["content_block"]["type"] == "tool_use")
        self.assertEqual((tool["name"], tool["id"]), ("lookup", "call_wire_lookup"))
        args = json.loads("".join(e["delta"]["partial_json"] for e in events
                                  if e["type"] == "content_block_delta" and e["delta"]["type"] == "input_json_delta"))
        self.assertEqual(args, {"item": "color"})
        final = next(e for e in events if e["type"] == "message_delta")
        self.assertEqual(final["delta"]["stop_reason"], "tool_use")
        self.assertEqual((final["usage"]["input_tokens"], final["usage"]["cache_read_input_tokens"],
                          final["usage"]["output_tokens"]), (9, 3, 5))

        tool_result = {"type": "tool_result", "tool_use_id": tool["id"], "content": "color=red"}
        status, answer = self.messages({**body, "stream": False, "messages": [
            first, {"role": "assistant", "content": [{**tool, "input": args}]},
            {"role": "user", "content": [tool_result]}]})
        self.assertEqual(status, 200, answer)
        self.assertEqual(len(self.calls), before + 2)
        path, _, upstream = self.calls[-1]
        self.assertEqual(path, "/v1/responses")
        call = next(i for i in upstream["input"] if i.get("type") == "function_call")
        result = next(i for i in upstream["input"] if i.get("type") == "function_call_output")
        self.assertEqual((call["call_id"], result["call_id"], result["output"]), (tool["id"], tool["id"], "color=red"))
        self.assertEqual((answer["stop_reason"], answer["content"][0]["text"]), ("end_turn", "lookup confirmed"))

        status, _ = self.messages({**body, "stop_sequences": ["WIRE-END"]})
        self.assertEqual(status, 400)
        self.assertEqual(len(self.calls), before + 2)
