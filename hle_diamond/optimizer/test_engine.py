import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from hle_diamond.config import Profile
from hle_diamond.optimizer.engine import (HEADLESS_CLI, PENGUIN_ADAPTER, _copy_redacted, _workspace_mounts,
                                         request_timeout, run_penguin)


class PenguinLauncherTest(unittest.TestCase):
    def test_headless_cli_titles_runs_and_denies_repeated_questions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli = root / "native"
            cli.write_text(
                "#!/bin/bash\nprintf '%s\\n' \"$@\"\n"
                "read -r first\nread -r second\necho \"$first $second\"\nexit 7\n"
            )
            cli.chmod(0o755)
            wrapper = root / "penguin"
            wrapper.write_text(HEADLESS_CLI)
            env = {**os.environ, "HLE_NATIVE_PENGUIN": str(cli)}
            result = subprocess.run(["bash", wrapper, "run", "--thinking", "low"], env=env, stdin=subprocess.DEVNULL,
                                    capture_output=True, text=True, timeout=5)
            self.assertEqual(result.stdout.splitlines(), [
                "run", "--thinking", "low", "--title", "HLE-Diamond optimizer", "n n",
            ])
            self.assertEqual(result.returncode, 7)
            ordinary = subprocess.run(["bash", wrapper, "status"], env=env, input="one\ntwo\n",
                                      capture_output=True, text=True, timeout=5)
            self.assertEqual((ordinary.stdout, ordinary.returncode), ("status\none two\n", 7))

    def test_no_optimizer_session_deadline_even_with_legacy_timeout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "SKILL.md").write_text("Fixture")
            model = {"protocol": "openai-responses", "model": "fixture", "base_url": "https://example.invalid"}
            settings = {"timeout": 1, "request_timeout": 37}

            def docker(command, **kwargs):
                if command[:2] == ["docker", "run"]:
                    self.assertIsNone(kwargs.get("timeout"))
                    self.assertEqual([arg for arg in command if arg.startswith("PB_TIMEOUT=")], ["PB_TIMEOUT="])
                    logs = next(arg.split(":")[0] for arg in command if arg.endswith(":/logs:rw"))
                    (Path(logs) / "penguin-outcome.json").write_text('{"status":"completed"}')
                else:
                    self.assertEqual(command[:2], ["docker", "rm"])
                return subprocess.CompletedProcess(command, 0)

            with patch("hle_diamond.optimizer.engine._image_id", return_value="image"), \
                    patch("hle_diamond.egress.ModelRelay") as relay, \
                    patch("hle_diamond.optimizer.engine.subprocess.run", side_effect=docker):
                instance = relay.return_value.__enter__.return_value
                instance.profile = Profile(model, "fixture-key")
                instance.receipts = [{"status": 200}]
                run_penguin(workspace=root, toolkit=root, socket_directory=root, model=model,
                            settings=settings, prompt="fixture", output=root / "result")
                self.assertEqual(relay.call_args.args[2], 37)
            runtime = json.loads((root / "result/penguin-logs/runtime.json").read_text())
            self.assertIsNone(runtime["session_timeout"])
            self.assertEqual(runtime["request_timeout"], 37)
        for old in (None, 0, 1, 3600):
            self.assertEqual(request_timeout({"timeout": old}), 2400)
        for invalid in (True, 0, -1, None, "30"):
            with self.assertRaises(ValueError):
                request_timeout({"request_timeout": invalid})

    def test_training_inputs_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("initial-state", "initial-source", "source", "baseline", "candidate", "records"):
                (root / name).mkdir()
            for name in ("train-ids.json", "training-request.json", "benchmark-training.md"):
                (root / name).touch()
            modes = {target: mode for _, target, mode in _workspace_mounts(root)}
            self.assertEqual(modes, {
                "/work": "rw", "/work/initial-state": "ro", "/work/initial-source": "ro", "/work/baseline": "ro",
                "/work/train-ids.json": "ro", "/work/training-request.json": "ro",
                "/work/benchmark-training.md": "ro",
            })

    def test_native_approval_prompts_before_json(self):
        prompt = "? Approve this tool call? [Y/n] "
        record = {"sessionId": "session-fixture", "status": "completed",
                  "text": 'a tool returned {"status":"aborted"}'}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "penguin-run.json"
            args = ["node", PENGUIN_ADAPTER / "helper.mjs", "run-status", path]
            for prefix in ("", prompt, prompt * 2):
                with self.subTest(prefix=prefix):
                    path.write_text(prefix + json.dumps(record) + "\n")
                    status = subprocess.check_output(args, text=True).strip()
                    self.assertEqual(status, f"completed {record['sessionId']}")
                    self.assertEqual(json.loads(path.read_text()), record)
            path.write_text("invalid output " + json.dumps(record))
            self.assertEqual(subprocess.check_output(args, text=True).strip(), "error -")

    def test_secret_spanning_log_blocks(self):
        key = b"private-test-value"
        data = b"." * (1024 * 1024 - 1) + key + b"/" + key
        dest = io.BytesIO()
        _copy_redacted(io.BytesIO(data), dest, key)
        self.assertEqual(dest.getvalue(), data.replace(key, b"[REDACTED]"))
