import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from impl_01_os_tools.src.libs.tools.command_executor import execute_command


class CommandExecutorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_find_uses_working_directory_and_argument_list(self):
        (self.root / "file with spaces.py").write_text("test")
        result = execute_command("find", [".", "-name", "file with spaces.py"], self.root)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "./file with spaces.py")
        self.assertEqual(result.stderr, "")

    def test_nonzero_exit_preserves_output(self):
        result = execute_command(
            sys.executable,
            ["-c", "import sys; print('out'); print('err', file=sys.stderr); sys.exit(7)"],
            self.root,
        )
        self.assertEqual(result.returncode, 7)
        self.assertEqual(result.stdout, "out\n")
        self.assertEqual(result.stderr, "err\n")

    def test_missing_command_and_directory_raise(self):
        with self.assertRaises(FileNotFoundError):
            execute_command("missing-command-for-test", [], self.root)
        with self.assertRaises(FileNotFoundError):
            execute_command(sys.executable, [], self.root / "missing")

    def test_invalid_tool_arguments_raise(self):
        with self.assertRaises(ValueError):
            execute_command("", [], self.root)
        with self.assertRaises(ValueError):
            execute_command(**json.loads('{"command": "find", "args": "."}'), document_root=self.root)
        with self.assertRaises(ValueError):
            execute_command(**json.loads('{"command": "find", "args": [1]}'), document_root=self.root)

    def test_cli_returns_output_and_command_exit_code(self):
        result = subprocess.run(
            [
                sys.executable, "-B", "-m", "impl_01_os_tools.src.libs.tools.command_executor",
                "--document-root", str(self.root), sys.executable, "-c",
                "import sys; print('日本語'); print('error', file=sys.stderr); sys.exit(3)",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 3)
        self.assertEqual(json.loads(result.stdout), {
            "stdout": "日本語\n", "stderr": "error\n", "returncode": 3,
        })

    def test_cli_reports_launch_failure(self):
        result = subprocess.run(
            [
                sys.executable, "-B", "-m", "impl_01_os_tools.src.libs.tools.command_executor",
                "--document-root", str(self.root), "missing-command-for-test",
            ],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("command_executor:", result.stderr)


if __name__ == "__main__":
    unittest.main()
