import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import urllib.error

import harness


class HarnessTests(unittest.TestCase):
    def test_search_uses_literal_query_and_handles_no_matches(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "document.txt").write_text("a.b\naxb\n", encoding="utf-8")
            output = harness.search_documents(directory, "a.b")
            self.assertIn("1:a.b", output)
            self.assertNotIn("axb", output)
            self.assertEqual(harness.search_documents(directory, "missing"), "一致する文書はありません。")
            with self.assertRaises(ValueError):
                harness.search_documents(directory, "a\nb")

    def test_custom_command(self):
        with tempfile.TemporaryDirectory() as directory:
            document = Path(directory, "document.txt")
            document.write_text("one two\nthree\n", encoding="utf-8")
            args = mock.Mock(operation="stats", file=str(document))
            self.assertEqual(json.loads(harness.collect(args)), {
                "lines": 2, "words": 3, "characters": 14,
            })

    def test_s3_arguments_are_not_shell_commands(self):
        args = mock.Mock(operation="s3", bucket="bucket", prefix="reports/;echo test")
        with mock.patch.object(harness, "run_command", return_value=b'{"Contents": []}') as run:
            self.assertEqual(json.loads(harness.collect(args)), {"Contents": []})
        run.assert_called_once_with([
            "aws", "s3api", "list-objects-v2", "--bucket", "bucket",
            "--prefix", "reports/;echo test", "--max-items", "20", "--output", "json",
        ])

    def test_both_providers_for_each_operation(self):
        response = mock.MagicMock()
        opener = mock.MagicMock()
        opener.open.return_value.__enter__.return_value = response
        with tempfile.TemporaryDirectory() as directory:
            document = Path(directory, "document.txt")
            document.write_text("hello world\n", encoding="utf-8")
            for operation in (["search", directory, "hello"], ["stats", str(document)], ["s3", "bucket"]):
                for provider in ("local", "cloud"):
                    with self.subTest(operation=operation[0], provider=provider):
                        data = ({"message": {"content": "要約"}} if provider == "local"
                                else {"choices": [{"message": {"content": "要約"}}]})
                        response.read.return_value = json.dumps(data).encode()
                        output = io.StringIO()
                        original_run = harness.run_command

                        def run(args, **kwargs):
                            if args[0] == "aws":
                                return b'{"Contents": []}'
                            return original_run(args, **kwargs)

                        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}), \
                             mock.patch.object(harness, "run_command", side_effect=run), \
                             mock.patch("harness.urllib.request.build_opener", return_value=opener), \
                             contextlib.redirect_stdout(output):
                            self.assertEqual(harness.main(["--provider", provider] + operation), 0)
                        self.assertEqual(output.getvalue(), "要約\n")
                        request = opener.open.call_args.args[0]
                        body = json.loads(request.data)
                        self.assertEqual(body["model"], "llama3.2" if provider == "local" else "gpt-4o-mini")
                        self.assertEqual(request.get_header("Authorization"),
                                         None if provider == "local" else "Bearer " + "test-key")
                        self.assertIn("ツール出力", body["messages"][0]["content"])

    def test_invalid_key_url_and_api_response(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "OPENAI_API_KEY"):
                harness.summarize("cloud", None, None, "data")
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            harness.summarize("cloud", None, "http://example.com/v1", "data")
        opener = mock.MagicMock()
        opener.open.side_effect = urllib.error.HTTPError(
            "http://localhost", 500, "error", {}, None,
        )
        with mock.patch("harness.urllib.request.build_opener", return_value=opener):
            with self.assertRaisesRegex(RuntimeError, "HTTP 500"):
                harness.summarize("local", None, None, "data")

    def test_context_limit_and_redirects(self):
        response = mock.MagicMock()
        response.read.return_value = b'{"message":{"content":"ok"}}'
        opener = mock.MagicMock()
        opener.open.return_value.__enter__.return_value = response
        with mock.patch("harness.urllib.request.build_opener", return_value=opener) as build:
            self.assertEqual(harness.summarize("local", "test", None, "x" * 13000), "ok")
        self.assertIsInstance(build.call_args.args[0], harness.NoRedirect)
        body = json.loads(opener.open.call_args.args[0].data)
        self.assertEqual(len(body["messages"][1]["content"]), 12000)
        self.assertIsNone(harness.NoRedirect().redirect_request(None, None, 302, "", {}, "http://example.com"))


if __name__ == "__main__":
    unittest.main()
