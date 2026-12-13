import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from impl_01_os_tools.src.libs.llm.llm import chat, get_version, list_models
from impl_01_os_tools.src.libs.llm.query import query
from impl_01_os_tools.src.libs.llm.status import check_status


class FakeOllamaHandler(BaseHTTPRequestHandler):
    models = [{"name": "qwen3:8b"}]
    reply = {
        "message": {"role": "assistant", "content": "answer"}, "done": True,
        "done_reason": "stop", "prompt_eval_count": 12, "eval_count": 5,
    }
    requests = []
    fail_chat = False

    def log_message(self, format, *args):
        pass

    def send_json(self, status, value):
        data = json.dumps(value).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.requests.append((self.path, None))
        if self.path == "/api/version":
            self.send_json(200, {"version": "test-version"})
        elif self.path == "/api/tags":
            self.send_json(200, {"models": self.models})
        else:
            self.send_json(404, {"error": "not found"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.requests.append((self.path, body))
        if self.fail_chat:
            self.send_json(404, {"error": "model not found"})
        else:
            self.send_json(200, self.reply)


class LlmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllamaHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever)
        cls.thread.start()
        cls.host = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def setUp(self):
        FakeOllamaHandler.models = [{"name": "qwen3:8b"}]
        FakeOllamaHandler.reply = {
            "message": {"role": "assistant", "content": "answer"}, "done": True,
            "done_reason": "stop", "prompt_eval_count": 12, "eval_count": 5,
        }
        FakeOllamaHandler.requests = []
        FakeOllamaHandler.fail_chat = False
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.prompt_file = self.root / "prompt.json"
        self.result_file = self.root / "result.json"

    def test_client_sends_messages_and_tools_without_streaming(self):
        self.assertEqual(get_version(self.host)["version"], "test-version")
        self.assertEqual(list_models(self.host)["models"][0]["name"], "qwen3:8b")
        messages = [{"role": "user", "content": "質問"}]
        tools = [{"type": "function", "function": {"name": "execute_command"}}]
        response = chat("qwen3:8b", messages, tools, host=self.host)
        self.assertEqual(response["message"]["content"], "answer")
        self.assertEqual(response["total_tokens"], 17)
        self.assertEqual(FakeOllamaHandler.requests[-1], (
            "/api/chat", {"model": "qwen3:8b", "messages": messages, "tools": tools, "stream": False},
        ))

    def test_chat_think_option_is_sent_only_when_specified(self):
        messages = [{"role": "user", "content": "question"}]
        for value in (False, True):
            with self.subTest(value=value):
                chat("qwen3:8b", messages, host=self.host, think=value)
                self.assertIs(FakeOllamaHandler.requests[-1][1]["think"], value)
        with self.assertRaisesRegex(ValueError, "think"):
            chat("qwen3:8b", messages, host=self.host, think="false")

    def test_chat_cli_passes_think_value(self):
        for value in (False, True):
            with self.subTest(value=value):
                completed = subprocess.run(
                    [sys.executable, "-B", "-m", "impl_01_os_tools.src.libs.llm.llm",
                     "--host", self.host, "chat", f"--think={str(value).lower()}"],
                    input='[{"role":"user","content":"question"}]', text=True, capture_output=True,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertIs(FakeOllamaHandler.requests[-1][1]["think"], value)

    def test_query_saves_full_tool_call_without_executing_it(self):
        tool_call = {"function": {"name": "execute_command", "arguments": {"command": "find", "args": ["."]}}}
        FakeOllamaHandler.reply = {
            "message": {"role": "assistant", "content": "", "tool_calls": [tool_call]},
            "done": True, "done_reason": "stop", "prompt_eval_count": 12, "eval_count": 5,
        }
        tools = [{"type": "function", "function": {"name": "execute_command"}}]
        result = query("質問", "system", self.root, self.prompt_file, self.result_file, host=self.host, tools=tools)
        saved_prompt = json.loads(self.prompt_file.read_text())
        self.assertEqual(saved_prompt["prompt"], "質問")
        self.assertIn(str(self.root), saved_prompt["messages"][0]["content"])
        self.assertEqual(saved_prompt["metadata"]["user"], result["metadata"]["user"])
        self.assertEqual(result["outputs"][0]["type"], "tool_call")
        self.assertEqual(result["outputs"][0]["response"]["message"]["tool_calls"], [tool_call])
        self.assertEqual(json.loads(self.result_file.read_text()), result)
        self.assertEqual(len(FakeOllamaHandler.requests), 1)

    def test_query_labels_incomplete_response_and_final_response(self):
        FakeOllamaHandler.reply["done_reason"] = "length"
        result = query("question", "", self.root, self.prompt_file, self.result_file, host=self.host)
        self.assertEqual(result["outputs"][0]["type"], "assistant")
        self.prompt_file.unlink()
        self.result_file.unlink()
        FakeOllamaHandler.reply["done_reason"] = "stop"
        result = query("question", "", self.root, self.prompt_file, self.result_file, host=self.host)
        self.assertEqual(result["outputs"][0]["type"], "final")

    def test_existing_output_files_are_not_overwritten_or_queried(self):
        self.result_file.write_text("existing")
        with self.assertRaises(FileExistsError):
            query("question", "", self.root, self.prompt_file, self.result_file, host=self.host)
        self.assertEqual(self.result_file.read_text(), "existing")
        self.assertFalse(self.prompt_file.exists())
        self.result_file.unlink()
        self.prompt_file.write_text("existing prompt")
        with self.assertRaises(FileExistsError):
            query("question", "", self.root, self.prompt_file, self.result_file, host=self.host)
        self.assertEqual(self.prompt_file.read_text(), "existing prompt")
        self.assertFalse(self.result_file.exists())
        self.assertEqual(FakeOllamaHandler.requests, [])
        with self.assertRaises(ValueError):
            query("question", "", self.root, self.prompt_file, self.prompt_file, host=self.host)

    def test_api_error_keeps_prompt_but_removes_incomplete_result(self):
        FakeOllamaHandler.fail_chat = True
        with self.assertRaisesRegex(RuntimeError, "model not found"):
            query("question", "", self.root, self.prompt_file, self.result_file, host=self.host)
        self.assertEqual(json.loads(self.prompt_file.read_text())["prompt"], "question")
        self.assertFalse(self.result_file.exists())

    def test_invalid_response_does_not_create_result(self):
        FakeOllamaHandler.reply = {"message": {"content": "answer"}, "prompt_eval_count": 12, "eval_count": 5}
        with self.assertRaisesRegex(ValueError, "completion status"):
            query("question", "", self.root, self.prompt_file, self.result_file, host=self.host)
        self.assertFalse(self.result_file.exists())

    def test_chat_requires_valid_token_usage(self):
        for invalid in (None, -1, True):
            with self.subTest(value=invalid):
                FakeOllamaHandler.reply["eval_count"] = invalid
                with self.assertRaisesRegex(ValueError, "prompt_eval_count and eval_count"):
                    chat("qwen3:8b", [{"role": "user", "content": "hello"}], host=self.host)
        del FakeOllamaHandler.reply["eval_count"]
        with self.assertRaisesRegex(ValueError, "prompt_eval_count and eval_count"):
            chat("qwen3:8b", [{"role": "user", "content": "hello"}], host=self.host)

    def test_explicit_host_is_required_and_invalid_host_has_no_side_effects(self):
        with self.assertRaises(TypeError):
            get_version()
        with self.assertRaises(TypeError):
            list_models()
        with self.assertRaises(TypeError):
            chat("qwen3:8b", [{"role": "user", "content": "hello"}])
        with self.assertRaises(TypeError):
            check_status()
        with self.assertRaises(TypeError):
            query("question", "", self.root, self.prompt_file, self.result_file)
        with self.assertRaises(ValueError):
            get_version("")
        with self.assertRaises(ValueError):
            chat("qwen3:8b", [{"role": "user", "content": "hello"}], host=" ")
        with self.assertRaises(ValueError):
            check_status(host="")
        with self.assertRaises(ValueError):
            query("question", "", self.root, self.prompt_file, self.result_file, host=" ")
        self.assertFalse(self.prompt_file.exists())
        self.assertFalse(self.result_file.exists())
        self.assertEqual(FakeOllamaHandler.requests, [])

    def test_cli_requires_explicit_host(self):
        commands = (
            ["impl_01_os_tools.src.libs.llm.llm", "version"],
            ["impl_01_os_tools.src.libs.llm.status"],
            [
                "impl_01_os_tools.src.libs.llm.query", "--document-root", str(self.root),
                "--input-system-prompt", str(self.root / "system.txt"),
                "--output-prompt", str(self.prompt_file), "--output-result", str(self.result_file),
            ],
        )
        for module, *args in commands:
            with self.subTest(module=module):
                completed = subprocess.run(
                    [sys.executable, "-B", "-m", module, *args],
                    input="", text=True, capture_output=True,
                )
                self.assertEqual(completed.returncode, 2)
                self.assertIn("--host", completed.stderr)
        self.assertEqual(FakeOllamaHandler.requests, [])

    def test_status_distinguishes_missing_model_and_successful_response(self):
        FakeOllamaHandler.models = []
        status = check_status(host=self.host)
        self.assertTrue(status["server_reachable"])
        self.assertFalse(status["model_available"])
        self.assertIsNone(status["model_responded"])
        self.assertEqual([item[0] for item in FakeOllamaHandler.requests], ["/api/version", "/api/tags"])
        FakeOllamaHandler.models = [{"name": "qwen3:8b"}]
        self.assertTrue(check_status(host=self.host)["model_responded"])

    def test_status_matches_implicit_latest_tag(self):
        FakeOllamaHandler.models = [{"name": "qwen3:latest"}]
        self.assertTrue(check_status(model="qwen3", host=self.host)["model_available"])

    def test_status_reports_empty_response_and_propagates_api_errors(self):
        FakeOllamaHandler.reply["message"]["content"] = ""
        self.assertFalse(check_status(host=self.host)["model_responded"])
        FakeOllamaHandler.fail_chat = True
        with self.assertRaisesRegex(RuntimeError, "model not found"):
            check_status(host=self.host)

    def test_query_and_status_cli(self):
        system = self.root / "system.txt"
        system.write_text("system", encoding="utf-8")
        tools_file = self.root / "tools.json"
        tools = [{"type": "function", "function": {"name": "execute_command"}}]
        tools_file.write_text(json.dumps(tools), encoding="utf-8")
        query_cli = [
            sys.executable, "-B", "-m", "impl_01_os_tools.src.libs.llm.query",
            "--host", self.host, "--document-root", str(self.root),
            "--input-system-prompt", str(system), "--output-prompt", str(self.prompt_file),
            "--output-result", str(self.result_file), "--tools-file", str(tools_file),
        ]
        completed = subprocess.run(query_cli, input="hello", text=True, capture_output=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(json.loads(completed.stdout)["outputs"][0]["type"], "final")
        self.assertEqual(FakeOllamaHandler.requests[-1][1]["tools"], tools)
        status_cli = [sys.executable, "-B", "-m", "impl_01_os_tools.src.libs.llm.status", "--host", self.host]
        completed = subprocess.run(status_cli, text=True, capture_output=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        FakeOllamaHandler.models = []
        completed = subprocess.run(status_cli, text=True, capture_output=True)
        self.assertEqual(completed.returncode, 1)
        self.assertFalse(json.loads(completed.stdout)["model_available"])

    def test_low_level_cli(self):
        command = [
            sys.executable, "-B", "-m", "impl_01_os_tools.src.libs.llm.llm",
            "--host", self.host,
        ]
        version = subprocess.run(command + ["version"], text=True, capture_output=True)
        self.assertEqual(json.loads(version.stdout)["version"], "test-version")
        result = subprocess.run(
            command + ["chat"], input='[{"role":"user","content":"hello"}]', text=True, capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["message"]["content"], "answer")


if __name__ == "__main__":
    unittest.main()
