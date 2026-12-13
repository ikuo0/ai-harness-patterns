import io
import json
import logging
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
from impl_01_os_tools.src.app.mqtt_query import DOCUMENT_ROOT, SYSTEM_PROMPT, history_id_context, query_mqtt
from impl_01_os_tools.src.app.mqtt_query.__main__ import _LogFileHandler, main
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
        self.logs = self.root / "logs"
        HarnessHandler.responses = []
        HarnessHandler.requests = []

    def run_cli(self, prompt, *args, host=None):
        env = os.environ.copy()
        env["PYTHONPATH"] = str(WORKSPACE)
        env["OLLAMA_HOST"] = host or self.host
        return subprocess.run(
            [sys.executable, "-B", "-m", MODULE, "--history-directory", str(self.history),
             "--log-directory", str(self.logs), *args],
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
        self.assertIn("think: モデル既定", completed.stderr)
        self.assertNotIn("think", HarnessHandler.requests[0][1])
        history, saved = self.saved_history()
        self.assertEqual(completed.stdout.strip(), saved["outputs"][-1]["response"]["message"]["content"])
        self.assertIn(history.name, completed.stderr)
        self.assertRegex(history.name, r"^mqtt_query_\d+_[0-9a-f-]{36}$")
        self.assertEqual(saved["metadata"]["history_id"], history.name)
        self.assertEqual(saved["metadata"]["llm_calls"], 2)
        self.assertEqual(saved["metadata"]["max_calls"], 3)
        log = (self.logs / "mqtt_query.log").read_text(encoding="utf-8")
        self.assertIn("INFO impl_01_os_tools: mqtt_query 開始", log)
        self.assertIn("INFO impl_01_os_tools: mqtt_query 終了", log)
        self.assertRegex(log, r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")
        lines = log.splitlines()
        self.assertTrue(any("問い合わせ開始" in line and f"history_id={history.name}" in line for line in lines))
        self.assertTrue(any("問い合わせ完了" in line and f"history_id={history.name}" in line for line in lines))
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
        self.assertIsNone(history_id_context.get())

    def test_false_think_option_is_sent_for_every_harness_call(self):
        HarnessHandler.responses = [
            reply(calls=[tool_call("find", [".", "-name", "index.json"])]),
            reply(content="answer"),
        ]
        completed = self.run_cli("question", "--think=false")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("think: false", completed.stderr)
        self.assertEqual(len(HarnessHandler.requests), 2)
        self.assertTrue(all(request[1].get("think") is False for request in HarnessHandler.requests))
        _, saved = self.saved_history()
        self.assertIs(saved["outputs"][0]["response"]["think"], False)

    def test_true_think_option_and_legacy_no_think(self):
        for option, expected in (("--think=true", True), ("--no-think", False)):
            with self.subTest(option=option):
                HarnessHandler.responses = [reply(content="answer")]
                completed = self.run_cli("question", option)
                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertIs(HarnessHandler.requests[-1][1]["think"], expected)
                self.assertIn(f"think: {str(expected).lower()}", completed.stderr)

    def test_invalid_or_conflicting_think_options_are_rejected(self):
        for options in (("--think=invalid",), ("--think=true", "--no-think")):
            with self.subTest(options=options):
                completed = self.run_cli("question", *options)
                self.assertNotEqual(completed.returncode, 0)
                self.assertEqual(HarnessHandler.requests, [])
                self.assertFalse(self.history.exists())

    def test_history_id_context_restored_after_error(self):
        config = create_config(DOCUMENT_ROOT, self.history, ollama_host=self.host, system_prompt_template=SYSTEM_PROMPT)
        error = HarnessError("test failure", {"metadata": {}, "outputs": [], "messages": []})
        token = history_id_context.set("previous")
        try:
            with patch(f"{MODULE}.run_harness", side_effect=error), \
                 self.assertLogs(MODULE, level="WARNING"), self.assertRaises(HarnessError):
                query_mqtt("question", config)
            self.assertEqual(history_id_context.get(), "previous")
        finally:
            history_id_context.reset(token)

    def test_harness_failure_saves_partial_result_and_reports_history(self):
        HarnessHandler.responses = [reply(calls=[tool_call("find", ["."])]), (500, {"error": "failed"})]
        completed = self.run_cli("question")
        self.assertEqual(completed.returncode, 1)
        self.assertIn("failed", completed.stdout)
        history, saved = self.saved_history()
        self.assertIn(history.name, completed.stderr)
        self.assertIn("failed", completed.stderr)
        self.assertEqual(saved["error"]["type"], "HarnessError")
        self.assertEqual([entry["type"] for entry in saved["outputs"]], ["input", "tool_call", "tool_result", "error"])
        log = (self.logs / "mqtt_query.log").read_text(encoding="utf-8")
        self.assertIn("ERROR impl_01_os_tools: mqtt_query:", log)
        self.assertIn("mqtt_query 終了", log)
        lines = log.splitlines()
        self.assertTrue(any("問い合わせ失敗" in line and f"history_id={history.name}" in line for line in lines))
        self.assertTrue(any("ERROR impl_01_os_tools: mqtt_query:" in line and
                            f"history_id={history.name}" in line for line in lines))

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
             "--ollama-host", self.host, "--model", "test-model", "--think=false"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            cwd=self.root, env=env,
        )
        try:
            ready, _, _ = select.select([process.stderr], [], [], 5)
            self.assertTrue(ready, "startup message not displayed before input")
            startup = os.read(process.stderr.fileno(), 4096).decode("utf-8")
            self.assertIn(f"ホスト: {self.host}", startup)
            self.assertIn("モデル: test-model", startup)
            self.assertIn("think: false", startup)
            self.assertIn("プロンプトを入力してください。Ctrl+Dで入力終了です。", startup)
        finally:
            stdout, stderr = process.communicate(input=b"question", timeout=15)
        self.assertEqual(process.returncode, 0, stderr.decode("utf-8"))
        self.assertEqual(stdout.decode("utf-8").strip(), "ok")

    def test_empty_question_does_not_create_history(self):
        completed = self.run_cli("   ")
        self.assertEqual(completed.returncode, 1)
        self.assertIn("prompt must not be empty", completed.stderr)
        self.assertIn("prompt must not be empty", completed.stdout)
        self.assertNotIn("プロンプトを受け付けました", completed.stderr)
        self.assertFalse(self.history.exists())

    def test_invalid_configuration_reports_error_to_stdout(self):
        completed = self.run_cli("question", "--model", "")
        self.assertEqual(completed.returncode, 1)
        self.assertIn("model must be a non-empty string", completed.stdout)
        self.assertIn("model must be a non-empty string", completed.stderr)

    def test_missing_required_option_reports_error_to_stdout(self):
        completed = subprocess.run(
            [sys.executable, "-B", "-m", MODULE],
            input="", text=True, capture_output=True, cwd=WORKSPACE, timeout=15,
        )
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("--history-directory", completed.stdout)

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

                with patch("sys.argv", [MODULE, "--history-directory", str(self.history),
                                        "--log-directory", str(self.logs)]), \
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
                if fail:
                    self.assertIn("test failure", stdout.getvalue())
                else:
                    self.assertEqual(stdout.getvalue().strip(), "answer")

    def test_save_failure_is_not_reported_as_success(self):
        HarnessHandler.responses = [reply(content="ok")]
        completed = self.run_cli("question", "--history-max-files", "1")
        self.assertEqual(completed.returncode, 1)
        self.assertIn("Could not save history", completed.stdout)
        self.assertIn("Could not save history", completed.stderr)
        history, saved = self.saved_history()
        self.assertIn(history.name, completed.stderr)
        self.assertEqual(saved["outputs"][-1]["response"]["message"]["content"], "ok")
        log = (self.logs / "mqtt_query.log").read_text(encoding="utf-8")
        self.assertTrue(any("問い合わせ失敗" in line and f"history_id={history.name}" in line
                            for line in log.splitlines()))

    def test_library_error_is_logged_and_printed_before_recovery(self):
        unknown = {"function": {"name": "unknown_tool", "arguments": {}}}
        HarnessHandler.responses = [reply(calls=[unknown]), reply(content="recovered")]
        completed = self.run_cli("question")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("Unknown tool: unknown_tool", completed.stdout)
        self.assertTrue(completed.stdout.rstrip().endswith("recovered"))
        log = (self.logs / "mqtt_query.log").read_text(encoding="utf-8")
        self.assertIn("Unknown tool: unknown_tool", log)
        self.assertIn("libs.harness.harness", log)
        history, _ = self.saved_history()
        self.assertTrue(any("Unknown tool: unknown_tool" in line and f"history_id={history.name}" in line
                            for line in log.splitlines()))

    def test_unavailable_log_directory_falls_back_to_stdout(self):
        self.logs.write_text("not a directory", encoding="utf-8")
        HarnessHandler.responses = [reply(content="ok")]
        completed = self.run_cli("question")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("ログファイルを開けません", completed.stdout)
        self.assertIn("mqtt_query 開始", completed.stdout)
        self.assertIn("mqtt_query 終了", completed.stdout)
        self.assertIn("ok", completed.stdout)

    def test_log_write_error_reports_failure_and_record_to_stdout(self):
        output = io.StringIO()
        handler = _LogFileHandler(self.root / "failure.log", encoding="utf-8")
        self.addCleanup(handler.close)
        record = logging.LogRecord("example", logging.INFO, __file__, 1, "test record", (), None)
        with patch("sys.stdout", output), patch.object(handler.stream, "write", side_effect=OSError("disk full")):
            handler.emit(record)
        self.assertIn("disk full", output.getvalue())
        self.assertIn("test record", output.getvalue())


if __name__ == "__main__":
    unittest.main()
