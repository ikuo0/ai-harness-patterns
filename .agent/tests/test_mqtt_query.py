import io
import json
import os
import select
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from test_harness import HarnessHandler, reply, tool_call
from impl_01_os_tools.src.app.mqtt_query import DOCUMENT_ROOT, SYSTEM_PROMPT, query_mqtt
from impl_01_os_tools.src.app.mqtt_query.__main__ import main
from impl_01_os_tools.src.libs.definitions.config import create_config
from impl_01_os_tools.src.libs.harness.harness import HarnessError


WORKSPACE = Path(__file__).resolve().parents[2]
MODULE = "impl_01_os_tools.src.app.mqtt_query"


class MqttQueryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), HarnessHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever)
        cls.thread.start()
        cls.host = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.history = self.root / "history"
        HarnessHandler.responses = []
        HarnessHandler.requests = []

    def run_cli(self, prompt, *args, host=None):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(WORKSPACE)
        env["OLLAMA_HOST"] = host or self.host
        return subprocess.run(
            [sys.executable, "-B", "-m", MODULE, "--history-directory", str(self.history), *args],
            input=prompt, text=True, capture_output=True, cwd=self.root, env=env, timeout=15,
        )

    def saved_history(self):
        histories = list(self.history.iterdir())
        self.assertEqual(len(histories), 1)
        return histories[0], json.loads((histories[0] / "result.json").read_text(encoding="utf-8"))

    def test_cli_executes_tool_saves_conversation_and_displays_answer(self):
        HarnessHandler.responses = [
            reply(calls=[tool_call("find", [".", "-name", "index.json"])]),
            reply(content="資料は index.json を参照してください。"),
        ]
        completed = self.run_cli("MQTTとは？", "--model", "test-model", "--max-calls", "3")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        history, saved = self.saved_history()
        self.assertEqual(completed.stdout.strip(), saved["outputs"][-1]["response"]["message"]["content"])
        self.assertIn(history.name, completed.stderr)
        self.assertRegex(history.name, r"^mqtt_query_\d+_[0-9a-f-]{36}$")
        self.assertEqual(saved["metadata"]["history_id"], history.name)
        self.assertEqual(saved["metadata"]["llm_calls"], 2)
        self.assertEqual(saved["metadata"]["max_calls"], 3)
        self.assertEqual(HarnessHandler.requests[0][1]["model"], "test-model")
        tool_result = json.loads(HarnessHandler.requests[1][1]["messages"][-1]["content"])
        self.assertEqual(tool_result["stdout"].strip(), "./index.json")
        self.assertIn(str(DOCUMENT_ROOT), HarnessHandler.requests[0][1]["messages"][0]["content"])

    def test_answer_is_read_back_from_history(self):
        HarnessHandler.responses = [reply(content="original")]
        config = create_config(DOCUMENT_ROOT, self.history, ollama_host=self.host, system_prompt_template=SYSTEM_PROMPT)
        replacement = {"outputs": [{"response": {"message": {"content": "saved answer"}}}]}
        with patch(f"{MODULE}.read_history_file", return_value=json.dumps(replacement).encode("utf-8")):
            history_id, answer = query_mqtt("question", config)
        self.assertEqual(answer, "saved answer")
        self.assertTrue((self.history / history_id / "result.json").is_file())

    def test_harness_failure_saves_partial_result_and_reports_history(self):
        HarnessHandler.responses = [reply(calls=[tool_call("find", ["."])]), (500, {"error": "failed"})]
        completed = self.run_cli("question")
        self.assertEqual(completed.returncode, 1)
        self.assertEqual(completed.stdout, "")
        history, saved = self.saved_history()
        self.assertIn(history.name, completed.stderr)
        self.assertIn("failed", completed.stderr)
        self.assertEqual(saved["error"]["type"], "HarnessError")
        self.assertEqual([entry["type"] for entry in saved["outputs"]], ["input", "tool_call", "tool_result", "error"])

    def test_host_option_overrides_environment(self):
        HarnessHandler.responses = [reply(content="ok")]
        completed = self.run_cli("question", "--ollama-host", self.host, host="http://127.0.0.1:1")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.strip(), "ok")

    def test_displays_resolved_settings_before_waiting_for_input(self):
        HarnessHandler.responses = [reply(content="ok")]
        env = os.environ.copy()
        env["PYTHONPATH"] = str(WORKSPACE)
        env["OLLAMA_HOST"] = "http://127.0.0.1:1"
        process = subprocess.Popen(
            [sys.executable, "-B", "-m", MODULE, "--history-directory", str(self.history),
             "--ollama-host", self.host, "--model", "test-model"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=self.root, env=env,
        )
        try:
            ready, _, _ = select.select([process.stderr], [], [], 5)
            self.assertTrue(ready, "startup message not displayed before input")
            startup = os.read(process.stderr.fileno(), 4096).decode("utf-8")
            self.assertIn(f"ホスト: {self.host}", startup)
            self.assertIn("モデル: test-model", startup)
            self.assertIn("プロンプトを入力してください。Ctrl+Dで入力終了です。", startup)
        finally:
            stdout, stderr = process.communicate(input=b"question", timeout=15)
        self.assertEqual(process.returncode, 0, stderr.decode("utf-8"))
        self.assertEqual(stdout.decode("utf-8").strip(), "ok")

    def test_empty_question_does_not_create_history(self):
        completed = self.run_cli("   ")
        self.assertEqual(completed.returncode, 1)
        self.assertIn("prompt must not be empty", completed.stderr)
        self.assertNotIn("プロンプトを受け付けました", completed.stderr)
        self.assertFalse(self.history.exists())

    def test_wait_message_without_control_characters_when_redirected(self):
        HarnessHandler.responses = [reply(content="ok")]
        completed = self.run_cli("question")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.strip(), "ok")
        self.assertIn("プロンプトを受け付けました。回答までしばらくお待ちください。", completed.stderr)
        self.assertNotIn("\r", completed.stderr)
        self.assertNotIn("\x1b", completed.stderr)

    def test_spinner_stops_on_success_and_failure(self):
        for fail in (False, True):
            with self.subTest(fail=fail):
                stderr = io.StringIO()
                stdout = io.StringIO()

                def query(*args):
                    time.sleep(0.25)
                    if fail:
                        raise HarnessError("test failure", {"metadata": {"history_id": "test-id"}})
                    return "test-id", "answer"

                with patch("sys.argv", [MODULE, "--history-directory", str(self.history)]), \
                     patch("sys.stdin", io.StringIO("question")), \
                     patch("sys.stdout", stdout), patch("sys.stderr", stderr), \
                     patch.object(stderr, "isatty", return_value=True), \
                     patch(f"{MODULE}.__main__.query_mqtt", side_effect=query):
                    if fail:
                        with self.assertRaises(SystemExit) as captured:
                            main()
                        self.assertEqual(captured.exception.code, 1)
                    else:
                        main()
                    output = stderr.getvalue()
                    time.sleep(0.15)
                    self.assertEqual(stderr.getvalue(), output)
                self.assertIn("\r|", output)
                self.assertIn("\r/", output)
                self.assertIn("\r \r", output)
                self.assertIn("test failure" if fail else "history_id: test-id", output)
                self.assertEqual(stdout.getvalue().strip(), "" if fail else "answer")

    def test_save_failure_is_not_reported_as_success(self):
        HarnessHandler.responses = [reply(content="ok")]
        completed = self.run_cli("question", "--history-max-files", "1")
        self.assertEqual(completed.returncode, 1)
        self.assertEqual(completed.stdout, "")
        self.assertIn("Could not save history", completed.stderr)
        history, saved = self.saved_history()
        self.assertIn(history.name, completed.stderr)
        self.assertEqual(saved["outputs"][-1]["response"]["message"]["content"], "ok")


if __name__ == "__main__":
    unittest.main()
