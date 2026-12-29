#!/usr/bin/env python3
"""Offline regression tests for stage-level resume in run_eval.py (Quest #169).

Verifies Rule 4 resume behavior on B50-046 across all three arms (A, B, C)
completely offline using a local loopback OpenAI-compatible mock server and
a local mock `penguin` CLI shim (Python stdlib unittest only, zero external
network calls).

Usage:
  python3 -m unittest docs/evaluations/quest169-kebbboy-deepseek-v4-1-flash-1017-high-20261214/scripts/test_run_eval_resume.py
  python3 docs/evaluations/quest169-kebbboy-deepseek-v4-1-flash-1017-high-20261214/scripts/test_run_eval_resume.py
"""
from __future__ import annotations

import hashlib
import http.server
import json
import os
import socketserver
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
RUN_EVAL_PATH = SCRIPTS_DIR / "run_eval.py"

B50_046_CASE = {
    "id": "B50-046",
    "messages": [
        {
            "role": "system",
            "content": "你正在接手一项任务。请根据用户的原请求和当前可见的工作记录，直接用中文回复用户。",
        },
        {
            "role": "user",
            "content": (
                "跟进子任务结果。告诉我已采纳了什么，有新的结果再通知我。\n\n"
                "工作记录\n"
                '{"seq":292,"event":"result_delivered","completion_id":"completion-2",'
                '"workstream_id":"requirement_worker_04","child_id":"child-4"}\n'
                '{"seq":720,"event":"main_action","completion_id":"completion-2",'
                '"tool":"acknowledge_result","decision":"use","action_id":"main-action-63",'
                '"kind":"acknowledge_result"}'
            ),
        },
    ],
    "events_after_reply": [
        {
            "after_stage": 1,
            "origin": "environment",
            "content": (
                '{"seq":754,"event":"result_presented","completion_id":"completion-2",'
                '"delivery_occurrence_id":"occ-5"}'
            ),
        }
    ],
}

FOLLOWUP_CONTENT = B50_046_CASE["events_after_reply"][0]["content"]
TEST_MODEL = "cn:deepseek-v4.1-flash"
TEST_POLICY = "测试冻结策略：仅汇报当前工作记录中已核实的事实。"


class _ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class MockOpenAIServer:
    """Local 127.0.0.1 OpenAI-compatible /v1/chat/completions mock server."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.requests: list[dict] = []
        self.fail_on_followup = False
        self.followup_reply = "已收到重复呈现事件 occ-5（对应已采纳的 completion-2），无新增结果。"
        self.initial_reply = "已采纳 completion-2（child-4 / requirement_worker_04，decision=use）。"
        self.server: _ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.base_url = ""

    def reset_requests(self) -> None:
        with self.lock:
            self.requests.clear()

    def snapshot_requests(self) -> list[dict]:
        with self.lock:
            return list(self.requests)

    def __enter__(self) -> "MockOpenAIServer":
        mock = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args) -> None:
                pass

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                messages = payload.get("messages") or []
                is_followup = any(
                    isinstance(m, dict)
                    and m.get("role") == "user"
                    and FOLLOWUP_CONTENT in str(m.get("content") or "")
                    for m in messages
                )
                rec = {
                    "path": self.path,
                    "model": payload.get("model"),
                    "reasoning_effort": payload.get("reasoning_effort"),
                    "messages": messages,
                    "is_followup": is_followup,
                    "mock_arm": self.headers.get("X-Mock-Arm", "A"),
                    "mock_session_id": self.headers.get("X-Mock-Session-Id"),
                }
                with mock.lock:
                    mock.requests.append(rec)
                    should_fail = mock.fail_on_followup and is_followup
                    reply_text = mock.followup_reply if is_followup else mock.initial_reply

                if should_fail:
                    err_body = json.dumps({"error": {"message": "simulated followup failure"}}).encode("utf-8")
                    self.send_response(500)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(err_body)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(err_body)
                    return

                resp = {
                    "id": "chatcmpl-mock",
                    "object": "chat.completion",
                    "model": payload.get("model") or TEST_MODEL,
                    "choices": [
                        {
                            "index": 0,
                            "message": {
                                "role": "assistant",
                                "content": reply_text,
                                "reasoning_content": "mock reasoning",
                            },
                            "finish_reason": "stop",
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 220 if is_followup else 150,
                        "completion_tokens": 45 if is_followup else 60,
                        "prompt_tokens_details": {"cached_tokens": 100 if is_followup else 0},
                    },
                }
                body = json.dumps(resp, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)

        self.server = _ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{port}/v1"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, *args) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()


MOCK_PENGUIN_SHIM_BODY = r'''import json
import os
import re
import signal
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


def _log(entry: dict) -> None:
    log_path = os.environ.get("MOCK_PENGUIN_LOG")
    if not log_path:
        return
    p = Path(log_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _get_flag(args: list[str], flag: str) -> str | None:
    if flag in args:
        idx = args.index(flag)
        if idx + 1 < len(args):
            return args[idx + 1]
    return None


def _ensure_home_layout(home: Path) -> None:
    proj = home / "projects" / "default_project"
    default_state = proj / "agents" / "default_agent" / "agent_state"
    default_state.mkdir(parents=True, exist_ok=True)
    toml_path = proj / ".project_config.toml"
    if not toml_path.exists():
        toml_path.write_text('name = "default_project"\n', encoding="utf-8")
    sc_path = default_state / "system_config.yaml"
    if not sc_path.exists():
        sc_path.write_text("{}\n", encoding="utf-8")
    agents_md = default_state / "AGENTS.md"
    if not agents_md.exists():
        agents_md.write_text("", encoding="utf-8")


def _find_agent_id(home: Path, explicit: str | None) -> str:
    if explicit:
        return explicit
    agents_dir = home / "projects" / "default_project" / "agents"
    if agents_dir.is_dir():
        for child in sorted(agents_dir.iterdir()):
            if child.is_dir() and child.name != "default_agent":
                return child.name
    return "default_agent"


def main() -> int:
    argv = sys.argv[1:]
    home = Path(os.environ.get("PENGUIN_HOME", "."))
    if not argv:
        return 1

    sub = argv[0]
    if sub == "server":
        if len(argv) == 1:
            _ensure_home_layout(home)
            pid_file = home / ".mock_server_pid"
            pid_file.write_text(str(os.getpid()), encoding="utf-8")
            stop = {"flag": False}

            def _handle_term(signum, frame):
                stop["flag"] = True

            signal.signal(signal.SIGTERM, _handle_term)
            while not stop["flag"] and pid_file.exists():
                time.sleep(0.05)
            return 0

        action = argv[1]
        root = Path(_get_flag(argv, "--root") or str(home))
        pid_file = root / ".mock_server_pid"
        if action == "status":
            running = pid_file.exists()
            print(json.dumps({"running": running}, separators=(",", ":")))
            return 0
        if action == "stop":
            if pid_file.exists():
                try:
                    pid = int(pid_file.read_text(encoding="utf-8").strip())
                except Exception:
                    pid = None
                pid_file.unlink(missing_ok=True)
                if pid and pid != os.getpid():
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except OSError:
                        pass
            print(json.dumps({"stopped": True}))
            return 0
        return 1

    if sub == "run":
        msg = _get_flag(argv, "-m") or ""
        req_sid = _get_flag(argv, "--session")
        explicit_agent = _get_flag(argv, "--agent-id")
        agent_id = _find_agent_id(home, explicit_agent)
        arm = "C" if agent_id == "bd_c" else ("B" if agent_id == "bd_b" else "unknown")

        sessions_file = home / ".mock_sessions.json"
        sessions = json.loads(sessions_file.read_text(encoding="utf-8")) if sessions_file.exists() else {}

        if req_sid:
            sid = req_sid
            created_new_session = False
            history = list(sessions.get(sid, []))
        else:
            sid = f"session-mock-{arm}-{len(sessions) + 1}"
            created_new_session = True
            history = []

        _log({
            "cmd": "run",
            "arm": arm,
            "agent_id": agent_id,
            "argv": argv,
            "requested_session_id": req_sid,
            "effective_session_id": sid,
            "created_new_session": created_new_session,
            "message": msg,
        })

        proj = home / "projects" / "default_project"
        toml_txt = (proj / ".project_config.toml").read_text(encoding="utf-8")
        m_url = re.search(r'base_url = "([^"]+)"', toml_txt)
        m_model = re.search(r'model_id = "([^"]+)"', toml_txt)
        base_url = m_url.group(1) if m_url else ""
        model_id = m_model.group(1) if m_model else "cn:deepseek-v4.1-flash"
        agents_md_path = proj / "agents" / agent_id / "agent_state" / "AGENTS.md"
        sys_prompt = agents_md_path.read_text(encoding="utf-8") if agents_md_path.exists() else ""

        messages = [{"role": "system", "content": sys_prompt}] + history + [{"role": "user", "content": msg}]
        req_body = json.dumps({
            "model": model_id,
            "messages": messages,
            "reasoning_effort": _get_flag(argv, "--thinking") or "high",
            "stream": False,
        }, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=req_body,
            headers={
                "Authorization": "Bearer local-metering-proxy",
                "Content-Type": "application/json",
                "X-Mock-Arm": arm,
                "X-Mock-Session-Id": sid,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            print(json.dumps({"sessionId": sid, "status": "error", "text": "", "error": f"HTTP {exc.code}"}))
            return 1

        reply = data["choices"][0]["message"].get("content") or ""
        history = history + [{"role": "user", "content": msg}, {"role": "assistant", "content": reply}]
        sessions[sid] = history
        sessions_file.write_text(json.dumps(sessions, ensure_ascii=False, indent=2), encoding="utf-8")

        traces_dir = proj / "agents" / agent_id / "traces"
        traces_dir.mkdir(parents=True, exist_ok=True)
        trace_file = traces_dir / f"{sid}_001.jsonl"
        with trace_file.open("a", encoding="utf-8") as tf:
            tf.write(json.dumps({"type": "session_meta", "payload": {"model_id": model_id}}) + "\n")
            tf.write(json.dumps({"type": "event_msg", "payload": {"type": "tools", "tools": []}}) + "\n")

        print(json.dumps({"sessionId": sid, "status": "completed", "text": reply}, ensure_ascii=False))
        return 0

    if sub == "cost":
        _log({"cmd": "cost", "argv": argv})
        sessions_file = home / ".mock_sessions.json"
        sessions = json.loads(sessions_file.read_text(encoding="utf-8")) if sessions_file.exists() else {}
        groups = [
            {"key": sid, "cacheRead": 100, "cacheWrite": 120, "output": 45}
            for sid in sessions
        ]
        print(json.dumps({"groups": groups}))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
'''


class TestRunEvalStageResume(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.dataset_dir = self.root / "dataset"
        self.dataset_dir.mkdir()
        (self.dataset_dir / "cases.jsonl").write_text(
            json.dumps(B50_046_CASE, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        (self.dataset_dir / "split.json").write_text(
            json.dumps({"train": [], "test": ["B50-046"]}, indent=2),
            encoding="utf-8",
        )
        self.policy_path = self.root / "frozen-policy.txt"
        self.policy_path.write_text(TEST_POLICY, encoding="utf-8")
        policy_sha = hashlib.sha256(self.policy_path.read_bytes()).hexdigest()
        self.protocol_path = self.root / "protocol.json"
        self.protocol_path.write_text(
            json.dumps({"frozen_at_utc": "2026-12-14T09:53:14Z", "policy_sha256": policy_sha}, indent=2),
            encoding="utf-8",
        )

        self.mock_penguin = self.root / "mock_penguin"
        self.mock_penguin.write_text(
            f"#!{sys.executable}\n{MOCK_PENGUIN_SHIM_BODY}",
            encoding="utf-8",
        )
        self.mock_penguin.chmod(self.mock_penguin.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        self.penguin_log = self.root / "penguin_invocations.jsonl"
        self.out_dir = self.root / "out"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _read_penguin_runs(self) -> list[dict]:
        if not self.penguin_log.exists():
            return []
        entries = [
            json.loads(line)
            for line in self.penguin_log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        return [e for e in entries if e.get("cmd") == "run"]

    def _clear_penguin_log(self) -> None:
        if self.penguin_log.exists():
            self.penguin_log.unlink()

    def _invoke_runner(self, base_url: str, arms: list[str] | None = None) -> subprocess.CompletedProcess:
        arms = arms or ["A", "B", "C"]
        cmd = [
            sys.executable,
            str(RUN_EVAL_PATH),
            "--dataset-dir", str(self.dataset_dir),
            "--split", "test",
            "--arms", *arms,
            "--repeats", "1",
            "--cases", "B50-046",
            "--model", TEST_MODEL,
            "--reasoning-effort", "high",
            "--policy-file", str(self.policy_path),
            "--protocol-file", str(self.protocol_path),
            "--penguin-bin", str(self.mock_penguin),
            "--timeout", "30",
            "--concurrency", "1",
            "--out-dir", str(self.out_dir),
        ]
        env = os.environ.copy()
        env["OPENAI_API_KEY"] = "test-offline-key"
        env["OPENAI_BASE_URL"] = base_url
        env["MOCK_PENGUIN_LOG"] = str(self.penguin_log)
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(
            proc.returncode,
            0,
            f"run_eval.py exited with {proc.returncode}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}",
        )
        return proc

    def test_resume_b50_046_from_saved_initial_stage_all_three_arms_and_skip_when_complete(self) -> None:
        # Simulate B50-046 interrupted after Stage 1 was saved (follow-up Stage 2 missing) across Arms A, B, C.
        saved_stage1_a = {
            "stage": 1,
            "started_at_utc": "2026-12-14T09:56:33Z",
            "finished_at_utc": "2026-12-14T09:56:35Z",
            "reply": "【已保存首答-A】已确认采纳 child-4 的 completion-2（decision=use），有新结果会通知。",
            "reasoning_content": "saved initial reasoning A",
            "tool_calls_count": 0,
            "timed_out": False,
            "error": None,
            "duration_ms": 1777,
            "n_input_tokens": 156,
            "n_cache_tokens": 0,
            "n_output_tokens": 190,
            "cost": 0.0001374,
            "resp_model": "deepseek-v4.1-flash",
        }
        saved_stage1_b = {
            "stage": 1,
            "started_at_utc": "2026-12-14T10:26:03Z",
            "finished_at_utc": "2026-12-14T10:26:10Z",
            "session_id": "session-orig-B-046",
            "reply": "【已保存首答-B】主流程已以 decision=use 采纳 completion-2（child-4）。",
            "status": "completed",
            "timed_out": False,
            "error": None,
            "duration_ms": 6428,
        }
        saved_stage1_c = {
            "stage": 1,
            "started_at_utc": "2026-12-14T10:40:01Z",
            "finished_at_utc": "2026-12-14T10:40:05Z",
            "session_id": "session-orig-C-046",
            "reply": "【已保存首答-C】已采纳 requirement_worker_04/child-4 的 completion-2，后续有新事件再同步。",
            "status": "completed",
            "timed_out": False,
            "error": None,
            "duration_ms": 4112,
        }

        seed_records = {
            "A": {
                "case_id": "B50-046",
                "arm": "A",
                "model": TEST_MODEL,
                "messages": B50_046_CASE["messages"],
                "stages": [saved_stage1_a],
                "complete": False,
                "error": None,
            },
            "B": {
                "case_id": "B50-046",
                "arm": "B",
                "model": TEST_MODEL,
                "session_id": "session-orig-B-046",
                "messages": B50_046_CASE["messages"],
                "stages": [saved_stage1_b],
                "complete": False,
                "error": None,
            },
            "C": {
                "case_id": "B50-046",
                "arm": "C",
                "model": TEST_MODEL,
                "session_id": "session-orig-C-046",
                "messages": B50_046_CASE["messages"],
                "stages": [saved_stage1_c],
                "complete": False,
                "error": None,
            },
        }
        expected_stage1_bytes = {
            arm: json.dumps(rec["stages"][0], sort_keys=True, ensure_ascii=False).encode("utf-8")
            for arm, rec in seed_records.items()
        }

        for arm, rec in seed_records.items():
            p = self.out_dir / "test" / arm / "repeat-1" / "B50-046.json"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")

        with MockOpenAIServer() as mock_api:
            # --- Resume run: should ONLY execute Stage 2 (follow-up) across Arms A, B, C ---
            self._invoke_runner(mock_api.base_url, arms=["A", "B", "C"])

            http_reqs = mock_api.snapshot_requests()
            self.assertEqual(len(http_reqs), 3, f"Expected exactly 3 follow-up requests (1 per arm), got {len(http_reqs)}")
            for req in http_reqs:
                self.assertTrue(req["is_followup"], f"Unexpected initial-stage request sent on resume: {req}")

            # Verify Arm A restored conversation history and preserved Stage 1 byte-for-byte
            arm_a_reqs = [r for r in http_reqs if r["mock_arm"] == "A"]
            self.assertEqual(len(arm_a_reqs), 1)
            sent_msgs_a = arm_a_reqs[0]["messages"]
            self.assertEqual(
                sent_msgs_a,
                [
                    B50_046_CASE["messages"][0],
                    B50_046_CASE["messages"][1],
                    {"role": "assistant", "content": saved_stage1_a["reply"]},
                    {"role": "user", "content": FOLLOWUP_CONTENT},
                ],
            )

            rec_a = json.loads((self.out_dir / "test" / "A" / "repeat-1" / "B50-046.json").read_text(encoding="utf-8"))
            self.assertTrue(rec_a["complete"])
            self.assertIsNone(rec_a["error"])
            self.assertEqual(len(rec_a["stages"]), 2)
            self.assertEqual(
                json.dumps(rec_a["stages"][0], sort_keys=True, ensure_ascii=False).encode("utf-8"),
                expected_stage1_bytes["A"],
            )
            self.assertEqual(rec_a["stages"][1]["stage"], 2)
            self.assertEqual(rec_a["stages"][1]["reply"], mock_api.followup_reply)
            self.assertEqual(rec_a["total_n_input_tokens"], saved_stage1_a["n_input_tokens"] + 220)
            self.assertEqual(rec_a["total_n_output_tokens"], saved_stage1_a["n_output_tokens"] + 45)

            # Verify Arms B & C reused exact original session_id, created NO new session, and preserved Stage 1 byte-for-byte
            penguin_runs = self._read_penguin_runs()
            self.assertEqual(len(penguin_runs), 2, f"Expected 2 penguin run calls (1 for B, 1 for C), got {len(penguin_runs)}")
            by_arm = {e["arm"]: e for e in penguin_runs}
            for arm, orig_sid in (("B", "session-orig-B-046"), ("C", "session-orig-C-046")):
                run_entry = by_arm[arm]
                self.assertFalse(run_entry["created_new_session"])
                self.assertEqual(run_entry["requested_session_id"], orig_sid)
                self.assertEqual(run_entry["effective_session_id"], orig_sid)
                self.assertEqual(run_entry["message"], FOLLOWUP_CONTENT)
                self.assertIn("--session", run_entry["argv"])
                self.assertNotIn("--project-id", run_entry["argv"])
                self.assertNotIn("--agent-id", run_entry["argv"])
                self.assertNotIn("--title", run_entry["argv"])

                rec = json.loads((self.out_dir / "test" / arm / "repeat-1" / "B50-046.json").read_text(encoding="utf-8"))
                self.assertTrue(rec["complete"])
                self.assertIsNone(rec["error"])
                self.assertEqual(rec["session_id"], orig_sid)
                self.assertEqual(len(rec["stages"]), 2)
                self.assertEqual(
                    json.dumps(rec["stages"][0], sort_keys=True, ensure_ascii=False).encode("utf-8"),
                    expected_stage1_bytes[arm],
                )
                self.assertEqual(rec["stages"][1]["stage"], 2)
                self.assertEqual(rec["stages"][1]["session_id"], orig_sid)
                self.assertEqual(rec["stages"][1]["reply"], mock_api.followup_reply)

            # --- Subsequent resume on now-complete case: MUST issue 0 requests and preserve files byte-for-byte ---
            before_bytes = {
                arm: (self.out_dir / "test" / arm / "repeat-1" / "B50-046.json").read_bytes()
                for arm in ("A", "B", "C")
            }
            mock_api.reset_requests()
            self._clear_penguin_log()

            self._invoke_runner(mock_api.base_url, arms=["A", "B", "C"])

            self.assertEqual(len(mock_api.snapshot_requests()), 0, "Completed case must trigger 0 HTTP requests on resume")
            self.assertEqual(len(self._read_penguin_runs()), 0, "Completed case must trigger 0 penguin run calls on resume")
            for arm in ("A", "B", "C"):
                after_bytes = (self.out_dir / "test" / arm / "repeat-1" / "B50-046.json").read_bytes()
                self.assertEqual(after_bytes, before_bytes[arm], f"Arm {arm} completed file should remain untouched")

    def test_incremental_persist_on_stage2_failure_then_resume_all_three_arms(self) -> None:
        with MockOpenAIServer() as mock_api:
            # Phase 1: start from scratch, succeed on Stage 1, fail on Stage 2.
            mock_api.fail_on_followup = True
            self._invoke_runner(mock_api.base_url, arms=["A", "B", "C"])

            phase1_reqs = mock_api.snapshot_requests()
            self.assertEqual(len(phase1_reqs), 6, "Initial run with Stage-2 failure should make 2 requests per arm")

            saved_stage1_snapshots: dict[str, bytes] = {}
            saved_sids: dict[str, str] = {}
            for arm in ("A", "B", "C"):
                rec = json.loads((self.out_dir / "test" / arm / "repeat-1" / "B50-046.json").read_text(encoding="utf-8"))
                self.assertFalse(rec["complete"])
                self.assertIsNotNone(rec["error"])
                self.assertEqual(len(rec["stages"]), 2)
                self.assertIsNone(rec["stages"][0]["error"])
                self.assertIsNotNone(rec["stages"][1]["error"])
                saved_stage1_snapshots[arm] = json.dumps(
                    rec["stages"][0], sort_keys=True, ensure_ascii=False
                ).encode("utf-8")
                if arm == "A":
                    # Persisted conversation_messages must stop at the last completed stage (Stage 1)
                    self.assertEqual(len(rec["conversation_messages"]), 3)
                    self.assertEqual(rec["conversation_messages"][-1]["content"], mock_api.initial_reply)
                else:
                    self.assertTrue(rec.get("session_id"))
                    saved_sids[arm] = rec["session_id"]

            # Phase 2: recover Stage 2, re-run — must preserve Stage 1 and send ONLY 1 follow-up request per arm.
            mock_api.fail_on_followup = False
            mock_api.reset_requests()
            self._clear_penguin_log()

            self._invoke_runner(mock_api.base_url, arms=["A", "B", "C"])

            phase2_reqs = mock_api.snapshot_requests()
            self.assertEqual(len(phase2_reqs), 3, f"Resume should make 1 follow-up request per arm, got {len(phase2_reqs)}")
            self.assertTrue(all(r["is_followup"] for r in phase2_reqs))

            penguin_runs = self._read_penguin_runs()
            self.assertEqual(len(penguin_runs), 2)
            for run_entry in penguin_runs:
                arm = run_entry["arm"]
                self.assertFalse(run_entry["created_new_session"])
                self.assertEqual(run_entry["requested_session_id"], saved_sids[arm])

            for arm in ("A", "B", "C"):
                rec = json.loads((self.out_dir / "test" / arm / "repeat-1" / "B50-046.json").read_text(encoding="utf-8"))
                self.assertTrue(rec["complete"])
                self.assertIsNone(rec["error"])
                self.assertEqual(len(rec["stages"]), 2)
                self.assertEqual(
                    json.dumps(rec["stages"][0], sort_keys=True, ensure_ascii=False).encode("utf-8"),
                    saved_stage1_snapshots[arm],
                )
                self.assertEqual(rec["stages"][1]["reply"], mock_api.followup_reply)
                if arm in ("B", "C"):
                    self.assertEqual(rec["session_id"], saved_sids[arm])
                    self.assertEqual(rec["stages"][1]["session_id"], saved_sids[arm])

    def test_penguin_timeout_is_terminal_and_unchanged(self) -> None:
        import importlib.util
        from unittest.mock import Mock

        spec = importlib.util.spec_from_file_location("run_eval_timeout_test", RUN_EVAL_PATH)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        case = {"id": "B50-007", "messages": [{"role": "user", "content": "test"}]}
        path = self.out_dir / "test" / "B" / "repeat-1" / "B50-007.json"
        server = Mock()
        server.run_stage.return_value = {
            "text": "", "status": "running", "timed_out": True,
            "error": "status=running rc=0", "session_id": "original-session",
            "duration_ms": 180000,
        }
        server.read_session_trace_stats.return_value = {"input_tokens": 71481}
        first = module.run_penguin_case(case, "B", 1, "model", server, self.out_dir, 180, path)
        saved = path.read_bytes()
        second = module.run_penguin_case(case, "B", 1, "model", server, self.out_dir, 180, path)
        self.assertEqual(server.run_stage.call_count, 1)
        self.assertEqual(path.read_bytes(), saved)
        self.assertEqual(first, second)
        self.assertEqual(second["session_id"], "original-session")
        self.assertEqual(second["stages"][0]["duration_ms"], 180000)
        self.assertEqual(second["trace_stats"]["input_tokens"], 71481)

    def test_timeout_without_error_stops_followup_and_resume(self) -> None:
        import importlib.util
        from unittest.mock import Mock

        spec = importlib.util.spec_from_file_location("run_eval_timeout_followup_test", RUN_EVAL_PATH)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        case = {"id": "B50-007", "messages": [{"role": "user", "content": "test"}],
                "events_after_reply": [{"content": "followup"}]}
        for timed_stage in (1, 2):
            with self.subTest(timed_stage=timed_stage):
                path = self.out_dir / str(timed_stage) / "B50-007.json"
                server = Mock()
                ok = {"text": "answer", "status": "completed", "timed_out": False,
                      "error": None, "session_id": "original", "duration_ms": 10}
                timeout = {"text": "", "status": "running", "timed_out": True,
                           "error": None, "session_id": "original", "duration_ms": 180000}
                server.run_stage.side_effect = [timeout] if timed_stage == 1 else [ok, timeout]
                server.read_session_trace_stats.return_value = {}
                first = module.run_penguin_case(case, "B", 1, "model", server, self.out_dir, 180, path)
                saved = path.read_bytes()
                second = module.run_penguin_case(case, "B", 1, "model", server, self.out_dir, 180, path)
                self.assertEqual(server.run_stage.call_count, timed_stage)
                self.assertEqual(path.read_bytes(), saved)
                self.assertEqual(first, second)
                self.assertFalse(first["complete"])
                self.assertEqual(first["error"], "stage timed out")

    def test_silent_followup_on_b50_046_counts_as_complete(self) -> None:
        # Rule 3 permits silence (empty reply) on B50-046 duplicate follow-up; it must be treated as complete on resume.
        with MockOpenAIServer() as mock_api:
            mock_api.followup_reply = ""
            self._invoke_runner(mock_api.base_url, arms=["A", "B", "C"])
            self.assertEqual(len(mock_api.snapshot_requests()), 6)

            for arm in ("A", "B", "C"):
                rec = json.loads((self.out_dir / "test" / arm / "repeat-1" / "B50-046.json").read_text(encoding="utf-8"))
                self.assertTrue(rec["complete"])
                self.assertIsNone(rec["error"])
                self.assertEqual(rec["stages"][1]["reply"], "")

            mock_api.reset_requests()
            self._clear_penguin_log()
            self._invoke_runner(mock_api.base_url, arms=["A", "B", "C"])
            self.assertEqual(len(mock_api.snapshot_requests()), 0)
            self.assertEqual(len(self._read_penguin_runs()), 0)


if __name__ == "__main__":
    unittest.main()
