"""Regression coverage for starting an independently credentialed GPT gateway."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from .serve import build_config


class GatewayConfig(unittest.TestCase):
    def test_explicit_deployments(self):
        settings = build_config("https://example.com/google", "https://example.com/v1",
                                google_model="custom-google", gpt_model="custom-gpt")
        models = [(m["model_name"], m["litellm_params"]["model"]) for m in settings["model_list"]]
        self.assertEqual(models, [("custom-google", "gemini/custom-google"),
                                  ("custom-gpt", "openai/custom-gpt")])
        self.assertTrue(settings["model_list"][1]["model_info"]["supports_reasoning"])
        with self.assertRaisesRegex(ValueError, "distinct model IDs"):
            build_config("https://example.com", "https://example.com", google_model="same", gpt_model="same")

@unittest.skipUnless((Path(sys.executable).parent / "litellm").exists(),
                     "requires the optional gateway environment")
class GatewayLaunch(unittest.TestCase):
    def test_gpt_only_and_duplicate_launcher(self):
        with tempfile.TemporaryDirectory() as name:
            run_dir = Path(name)
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            argv = [sys.executable, "-m", "hle_diamond.gateway.serve", "--host", "127.0.0.1",
                    "--port", str(port), "--runtime-dir", str(run_dir)]
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith(("HLE_", "GPT_"))}
            key_file = run_dir / "gpt.key"
            key_file.write_text("fixture-gpt-upstream-key\n")
            env.update(GPT_API_KEY_FILE=str(key_file), GPT_BASE_URL="http://127.0.0.1:1/v1",
                       HLE_GATEWAY_KEY="sk-local-test")
            proc = subprocess.Popen(argv, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for _ in range(160):
                    self.assertIsNone(proc.poll(), "gateway exited during startup")
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=.25):
                            break
                    except OSError:
                        time.sleep(.25)
                else:
                    self.fail("gateway did not start")
                config = json.loads((run_dir / "proxy.yaml").read_text())
                self.assertEqual([m["model_name"] for m in config["model_list"]], ["gpt-6.2-sol"])
                client = run_dir / "client.env"
                original = client.read_bytes()
                self.assertEqual(client.stat().st_mode & 0o777, 0o600)
                self.assertNotIn(b"fixture-gpt-upstream-key", original)
                self.assertNotIn("fixture-gpt-upstream-key", json.dumps(config))
                duplicate = subprocess.run(argv, env={**env, "HLE_GATEWAY_KEY": "different-key"},
                                           capture_output=True, timeout=15)
                self.assertNotEqual(duplicate.returncode, 0)
                self.assertIn(b"already running", duplicate.stderr)
                self.assertEqual(client.read_bytes(), original)
                request = Request(f"http://127.0.0.1:{port}/v1/responses",
                                  data=b'{"model":"gemini-4-hydrogen","input":"test"}',
                                  headers={"Authorization": "Bearer sk-local-test",
                                           "Content-Type": "application/json"})
                with self.assertRaises(HTTPError) as error:
                    urlopen(request, timeout=5)
                self.assertEqual(error.exception.code, 404)
            finally:
                proc.terminate()
                proc.wait(timeout=15)
