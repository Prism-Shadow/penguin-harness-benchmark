"""Check Pi and DSH streaming requests, image turns, State reads and native token totals."""

import base64
import json
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agents.target_harnesses import SKILL_READER, run_target
from agents.target_harnesses.common import Unsupported
from agents.target_harnesses.pi import endpoint_for_pi_ai, sum_pi_usage, thinking_for_pi_ai


PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAIAAACQkWg2AAAAFklEQVR4nGPQMBIhCTGM"
    "ahjVMHw1AACQ6G4Bx9HbCQAAAABJRU5ErkJggg=="
)


def wire_events(protocol, model, tool, args):
    if protocol == "google-generative-ai":
        part = {"functionCall": {"name": tool, "args": args, "id": "call_1"}} if tool else {"text": "OK"}
        return [{"candidates": [{"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}],
                 "usageMetadata": {"promptTokenCount": 20, "candidatesTokenCount": 1, "totalTokenCount": 21}}]
    if protocol == "openai-responses":
        if tool:
            item = {"type": "function_call", "id": "fc_1", "call_id": "call_1",
                    "name": tool, "arguments": json.dumps(args)}
        else:
            item = {"type": "message", "id": "msg_1", "role": "assistant",
                    "content": [{"type": "output_text", "text": "OK"}]}
        return [
            {"type": "response.created", "response": {"id": "resp_1"}},
            {"type": "response.output_item.added", "output_index": 0, "item": item},
            {"type": "response.output_item.done", "output_index": 0, "item": item},
            {"type": "response.completed", "response": {
                "id": "resp_1", "status": "completed", "output": [item],
                "usage": {"input_tokens": 20, "output_tokens": 1, "total_tokens": 21}}},
        ]
    delta = {"role": "assistant", "content": "OK"}
    if tool:
        delta = {"role": "assistant", "tool_calls": [{"index": 0, "id": "call_1", "type": "function",
                 "function": {"name": tool, "arguments": json.dumps(args)}}]}
    common = {"id": "fixture", "object": "chat.completion.chunk", "created": 1, "model": model}
    return [{**common, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
            {**common, "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls" if tool else "stop"}],
             "usage": {"prompt_tokens": 20, "completion_tokens": 1, "total_tokens": 21}}]


def image_data(value):
    if isinstance(value, dict):
        if "inlineData" in value:
            yield value["inlineData"]["data"]
        if value.get("type") in {"image_url", "input_image"}:
            url = value["image_url"]
            yield (url if isinstance(url, str) else url["url"]).split(",", 1)[1]
        for child in value.values():
            yield from image_data(child)
    elif isinstance(value, list):
        for child in value:
            yield from image_data(child)


class NativeImageTest(unittest.TestCase):
    def test_google_endpoint_keeps_an_explicit_version(self):
        profile = {"protocol": "google-generative-ai", "base_url": "https://example.test/google"}
        self.assertEqual(endpoint_for_pi_ai(profile), "https://example.test/google/v1beta")
        profile["base_url"] += "/v1/"
        self.assertEqual(endpoint_for_pi_ai(profile), "https://example.test/google/v1")

    def test_unsupported_google_thinking(self):
        for model, effort in (("gemini-4-hydrogen", "max"), ("gemini-hydrogen", "low"),
                              ("gemini-2.5-flash", "xhigh")):
            with self.subTest(model=model, effort=effort), self.assertRaises(Unsupported):
                thinking_for_pi_ai({"protocol": "google-generative-ai", "model": model, "thinking": effort})

    def test_missing_turn_usage_never_looks_like_a_complete_total(self):
        for missing in (None, {}, {"input": 0, "output": 0, "totalTokens": 0}):
            self.assertEqual(sum_pi_usage([{"input": 20, "output": 1, "totalTokens": 21}, missing]), {})

    def exercise(self, harness, protocol, model, effort="low"):
        requests = []

        class Endpoint(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                tool, args = None, {}
                if not requests:
                    if harness == "pi":
                        tool, args = "read", {"path": "skills/state-smoke/SKILL.md"}
                    else:
                        tool, args = "read", {"file_path": "skills/state-smoke/SKILL.md"}
                requests.append((self.path, body))
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                for event in wire_events(protocol, model, tool, args):
                    if "type" in event:
                        self.wfile.write(f"event: {event['type']}\n".encode())
                    self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())
                if protocol == "openai-completions":
                    self.wfile.write(b"data: [DONE]\n\n")

        with ThreadingHTTPServer(("127.0.0.1", 0), Endpoint) as server, tempfile.TemporaryDirectory() as tmp:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                root = Path(tmp)
                task = root / "work"
                task.mkdir()
                image = task / "task.png"
                image.write_bytes(PNG)
                state = root / "state"
                skill = state / "skills" / "state-smoke"
                skill.mkdir(parents=True)
                (skill / "SKILL.md").write_text(
                    "---\nname: state-smoke\ndescription: Skill marker avocet-215\n---\nSkill body marker kestrel-810.\n"
                )
                (state / "AGENTS.md").write_text("Use the test instruction marker plover-269.")
                base = f"http://127.0.0.1:{server.server_port}"
                result = run_target(
                    harness, prompt="Read the task image.", images=[image], state_dir=state,
                    work_dir=task, output_dir=root / "out", api_key="local-fixture-only", timeout=30,
                    model={"model": model, "protocol": protocol, "thinking": effort,
                           "base_url": base if protocol == "google-generative-ai" else base + "/v1"},
                )
                self.assertEqual(result["status"], "completed", result.get("error"))
                self.assertEqual(result["answer"], "OK")
                self.assertEqual(len(requests), 2)
                self.assertEqual(result["usage"]["totalTokens"], 42)
                for path, body in requests:
                    if harness == "dsh":
                        for name in ("web_fetch", "web_search"):
                            self.assertNotIn(f'"name": "{name}"', json.dumps(body.get("tools", [])))
                    if protocol == "google-generative-ai":
                        self.assertEqual(path, f"/v1beta/models/{model}:streamGenerateContent?alt=sse")
                        self.assertEqual(body["generationConfig"]["thinkingConfig"]["thinkingLevel"], effort.upper())
                    else:
                        self.assertEqual(body["model"], model)
                        self.assertIs(body["stream"], True)
                        if protocol == "openai-responses":
                            self.assertEqual(path, "/v1/responses")
                            self.assertEqual(body["reasoning"]["effort"], effort)
                        else:
                            self.assertEqual(path, "/v1/chat/completions")
                            self.assertEqual(body["reasoning_effort"], effort)
                bodies = [body for _, body in requests]
                for marker in (SKILL_READER, "plover-269", "avocet-215"):
                    self.assertIn(marker, json.dumps(bodies))
                self.assertNotIn("kestrel-810", json.dumps(bodies[0]))
                self.assertIn("kestrel-810", json.dumps(bodies[1]))
                self.assertIn("kestrel-810", (root / "out/trace.jsonl").read_text())
                raw = base64.b64decode(next(image_data(bodies[0])))
                self.assertTrue(raw.startswith(b"\x89PNG"))
            finally:
                server.shutdown()
                thread.join()

    def check_routes(self, harness):
        for protocol, model, effort in (("openai-completions", "deepseek-v4.1-flash", "low"),
                                        ("openai-responses", "deepseek-flash", "max"),
                                        ("openai-responses", "gpt-6.2-sol", "max"),
                                        ("google-generative-ai", "gemini-4-hydrogen", "xhigh")):
            with self.subTest(protocol=protocol, model=model, effort=effort):
                self.exercise(harness, protocol, model, effort)

    @unittest.skipUnless(shutil.which("pi"), "Pi CLI not installed")
    def test_native_pi(self):
        self.check_routes("pi")

    @unittest.skipUnless(shutil.which("dsh"), "DSH CLI not installed")
    def test_native_dsh(self):
        self.check_routes("dsh")
