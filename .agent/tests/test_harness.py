import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from impl_01_os_tools.src.libs.definitions.config import create_config
from impl_01_os_tools.src.libs.harness.harness import (
    HarnessError,
    LoopLimitExceeded,
    TokenLimitExceeded,
    run_harness,
)


def reply(*, content="", calls=None, prompt_tokens=100, output_tokens=20):
    message = {"role": "assistant", "content": content}
    if calls is not None:
        message["tool_calls"] = calls
    return {
        "message": message,
        "done": True,
        "done_reason": "stop",
        "prompt_eval_count": prompt_tokens,
        "eval_count": output_tokens,
    }


def tool_call(command, args):
    return {"function": {"name": "execute_command", "arguments": {"command": command, "args": args}}}


class HarnessHandler(BaseHTTPRequestHandler):
    responses = []
    requests = []

    def log_message(self, format, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.requests.append((self.path, body))
        value = self.responses.pop(0)
        status = 200
        if isinstance(value, tuple):
            status, value = value
        data = json.dumps(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class HarnessTests(unittest.TestCase):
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
        self.config = create_config(str(self.root), str(self.root / "history"), ollama_host=self.host)
        HarnessHandler.responses = []
        HarnessHandler.requests = []

    def run_loop(self, **overrides):
        options = {
            "host": self.config.ollama_host,
            "model": self.config.model,
            "max_calls": self.config.harness_max_calls,
            "max_tokens": self.config.harness_max_tokens,
            "token_buffer": self.config.harness_token_buffer,
            "timeout": self.config.llm_timeout,
        }
        options.update(overrides)
        return run_harness("find the file", "search documents", self.root, **options)

    def test_multiple_calls_pass_command_result_and_accumulate_usage(self):
        (self.root / "file name.py").write_text("data")
        HarnessHandler.responses = [
            reply(calls=[tool_call("find", [".", "-name", "file name.py"])], prompt_tokens=100, output_tokens=50),
            reply(content="found", prompt_tokens=150, output_tokens=25),
        ]
        result = self.run_loop()
        self.assertEqual([event["type"] for event in result["outputs"]], ["input", "tool_call", "tool_result", "final"])
        self.assertEqual(result["metadata"]["llm_calls"], 2)
        self.assertEqual(result["metadata"]["total_tokens"], 325)
        self.assertEqual(result["outputs"][-1]["response"]["total_tokens"], 175)
        first_request = HarnessHandler.requests[0][1]
        self.assertNotIn("think", first_request)
        self.assertEqual(first_request["tools"][0]["function"]["name"], "execute_command")
        second_messages = HarnessHandler.requests[1][1]["messages"]
        self.assertEqual(second_messages[-2]["tool_calls"][0]["function"]["name"], "execute_command")
        tool_message = second_messages[-1]
        self.assertEqual(tool_message["tool_name"], "execute_command")
        self.assertEqual(json.loads(tool_message["content"])["stdout"].strip(), "./file name.py")
        self.assertFalse((self.root / "history").exists())

    def test_token_limit_is_strictly_greater_and_preserves_final_answer(self):
        HarnessHandler.responses = [reply(content="ok", prompt_tokens=1800, output_tokens=0)]
        result = self.run_loop(max_tokens=2000, token_buffer=200)
        self.assertEqual(result["metadata"]["total_tokens"], 1800)
        HarnessHandler.responses = [reply(content="available to app", prompt_tokens=1801, output_tokens=0)]
        with self.assertRaises(TokenLimitExceeded) as captured:
            self.run_loop(max_tokens=2000, token_buffer=200)
        result = captured.exception.result
        self.assertEqual(result["metadata"]["total_tokens"], 1801)
        self.assertEqual(result["outputs"][-1]["response"]["message"]["content"], "available to app")

    def test_accumulated_usage_limit_stops_before_requested_command(self):
        HarnessHandler.responses = [
            reply(calls=[tool_call("find", ["."])], prompt_tokens=18001, output_tokens=0),
        ]
        with patch("impl_01_os_tools.src.libs.harness.harness.execute_command") as executor:
            with self.assertRaises(TokenLimitExceeded) as captured:
                self.run_loop()
            executor.assert_not_called()
        self.assertEqual(captured.exception.result["metadata"]["total_tokens"], 18001)
        self.assertEqual(captured.exception.result["outputs"][-1]["type"], "tool_call")
        self.assertEqual(len(HarnessHandler.requests), 1)

    def test_accumulation_counts_each_full_request(self):
        HarnessHandler.responses = [
            reply(calls=[tool_call("find", ["."])], prompt_tokens=10000, output_tokens=0),
            reply(content="answer", prompt_tokens=8001, output_tokens=0),
        ]
        with self.assertRaises(TokenLimitExceeded) as captured:
            self.run_loop()
        self.assertEqual(captured.exception.result["metadata"]["total_tokens"], 18001)
        self.assertEqual(len(HarnessHandler.requests), 2)
        self.assertEqual(captured.exception.result["outputs"][-1]["type"], "final")

    def test_max_calls_stops_before_unusable_final_tool_execution(self):
        HarnessHandler.responses = [reply(calls=[tool_call("find", ["."])])]
        with patch("impl_01_os_tools.src.libs.harness.harness.execute_command") as executor:
            with self.assertRaises(LoopLimitExceeded) as captured:
                self.run_loop(max_calls=1)
            executor.assert_not_called()
        self.assertEqual(captured.exception.result["metadata"]["llm_calls"], 1)
        self.assertEqual(captured.exception.result["outputs"][-1]["type"], "tool_call")

    def test_default_tenth_call_does_not_execute_its_tool(self):
        HarnessHandler.responses = [reply(calls=[tool_call("find", ["."])]) for _ in range(10)]
        completed = subprocess.CompletedProcess(["find", "."], 0, stdout=".", stderr="")
        with patch("impl_01_os_tools.src.libs.harness.harness.execute_command", return_value=completed) as executor:
            with self.assertRaises(LoopLimitExceeded) as captured:
                self.run_loop()
        self.assertEqual(len(HarnessHandler.requests), 10)
        self.assertEqual(executor.call_count, 9)
        self.assertEqual(captured.exception.result["metadata"]["llm_calls"], 10)

    def test_tool_failures_are_reported_to_model_and_loop_continues(self):
        calls = [
            tool_call("missing-harness-test-command", []),
            tool_call(sys.executable, ["-c", "import sys; print('bad', file=sys.stderr); sys.exit(7)"]),
            {"function": {"name": "unknown_tool", "arguments": {}}},
            {"function": {"name": "execute_command", "arguments": {"command": "find", "args": "bad"}}},
        ]
        HarnessHandler.responses = [reply(calls=calls), reply(content="I could not find it")]
        with self.assertLogs("impl_01_os_tools.src.libs.harness.harness", level="WARNING"):
            result = self.run_loop()
        events = [event for event in result["outputs"] if event["type"] == "tool_result"]
        tool_results = [json.loads(event["response"]["content"]) for event in events]
        self.assertIn("FileNotFoundError", tool_results[0]["error"])
        self.assertEqual(tool_results[1]["returncode"], 7)
        self.assertEqual(tool_results[1]["stderr"], "bad\n")
        self.assertIn("Unknown tool", tool_results[2]["error"])
        self.assertIn("args must be", tool_results[3]["error"])
        self.assertEqual(result["outputs"][-1]["response"]["message"]["content"], "I could not find it")
        self.assertEqual([message["role"] for message in HarnessHandler.requests[1][1]["messages"][-4:]], ["tool"] * 4)

    def test_missing_token_usage_preserves_raw_response_in_exception(self):
        HarnessHandler.responses = [{"done": True, "message": {"role": "assistant", "content": "answer"}}]
        with self.assertRaisesRegex(HarnessError, "prompt_eval_count") as captured:
            self.run_loop()
        self.assertEqual(captured.exception.result["outputs"][-1]["response"]["message"]["content"], "answer")
        self.assertEqual(captured.exception.result["outputs"][-1]["type"], "error")

    def test_api_error_preserves_prior_results(self):
        HarnessHandler.responses = [
            reply(calls=[tool_call("find", ["."])]),
            (500, {"error": "server failure"}),
        ]
        with self.assertRaisesRegex(HarnessError, "server failure") as captured:
            self.run_loop()
        self.assertEqual([item["type"] for item in captured.exception.result["outputs"]], ["input", "tool_call", "tool_result", "error"])

    def test_cli_returns_partial_result_for_limit_exception(self):
        system = self.root / "system.txt"
        system.write_text("search", encoding="utf-8")
        HarnessHandler.responses = [reply(calls=[tool_call("find", ["."])])]
        command = [
            sys.executable, "-B", "-m", "impl_01_os_tools.src.libs.harness.harness",
            "--document-root", str(self.root), "--input-system-prompt", str(system),
            "--host", self.host, "--max-calls", "1", "--think=false",
        ]
        completed = subprocess.run(command, input="question", text=True, capture_output=True)
        self.assertEqual(completed.returncode, 1)
        self.assertIn("Maximum LLM calls", completed.stderr)
        self.assertEqual(json.loads(completed.stdout)["outputs"][-1]["type"], "tool_call")
        self.assertIs(HarnessHandler.requests[0][1]["think"], False)
        self.assertIs(json.loads(completed.stdout)["outputs"][0]["response"]["think"], False)


if __name__ == "__main__":
    unittest.main()
