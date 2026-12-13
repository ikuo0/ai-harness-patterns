import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from impl_01_os_tools.src.libs.tools.history import (
    cleanup_history,
    delete_history,
    generate_history_id,
    get_history,
    read_history_file,
    save_history,
)


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "histories"
        self.now_ms = time.time_ns() // 1_000_000

    def test_explicit_and_generated_ids_and_collision(self):
        self.assertEqual(generate_history_id(self.root, "app", "custom", self.now_ms), "custom")
        generated = generate_history_id(self.root, "app", created_at_ms=self.now_ms)
        self.assertTrue(generated.startswith(f"app_{self.now_ms}_"))
        with self.assertRaises(FileExistsError):
            generate_history_id(self.root, "other", "custom")
        self.assertEqual(get_history(self.root, "custom")[0]["category"], "app")

    def test_save_filter_read_and_delete(self):
        generate_history_id(self.root, "alpha", "arbitrary", self.now_ms)
        generate_history_id(self.root, "beta", "second", self.now_ms + 1)
        save_history(self.root, "arbitrary", "text.txt", "日本語")
        save_history(self.root, "arbitrary", "binary", b"\x00\xff")
        with self.assertRaises(FileExistsError):
            save_history(self.root, "arbitrary", "text.txt", "replacement")
        self.assertEqual(read_history_file(self.root, "arbitrary", "text.txt"), "日本語".encode())
        self.assertEqual(read_history_file(self.root, "arbitrary", "binary"), b"\x00\xff")
        result = get_history(self.root, category="alpha", start_time=self.now_ms, end_time=self.now_ms)
        self.assertEqual([item["history_id"] for item in result], ["arbitrary"])
        self.assertEqual(result[0]["files"], ["binary", "text.txt"])
        delete_history(self.root, "arbitrary")
        self.assertEqual([item["history_id"] for item in get_history(self.root)], ["second"])

    def test_invalid_names_and_limits_do_not_create_output(self):
        for invalid in ("", ".", "..", "../outside", "a\\b"):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    generate_history_id(self.root, "app", invalid)
        generate_history_id(self.root, "app", "safe")
        for filename in ("../outside", ".history.json"):
            with self.assertRaises(ValueError):
                save_history(self.root, "safe", filename, "bad")
        with self.assertRaises(ValueError):
            save_history(self.root, "safe", "invalid", "bad", max_files=-1)
        self.assertFalse((self.root / "safe" / "invalid").exists())

    def test_seven_day_boundary_deletes_whole_history(self):
        generate_history_id(self.root, "app", "expired", self.now_ms - 7 * 86_400_000)
        generate_history_id(self.root, "app", "fresh", self.now_ms - 7 * 86_400_000 + 1)
        (self.root / "expired" / "one").write_text("1")
        (self.root / "expired" / "two").write_text("2")
        with patch("impl_01_os_tools.src.libs.tools.history.time.time_ns", return_value=self.now_ms * 1_000_000):
            self.assertEqual(cleanup_history(self.root), ["expired"])
        self.assertFalse((self.root / "expired").exists())
        self.assertTrue((self.root / "fresh").exists())

    def test_default_file_limit_counts_metadata_and_deletes_oldest_group(self):
        generate_history_id(self.root, "app", "old", self.now_ms - 1000)
        generate_history_id(self.root, "app", "new", self.now_ms)
        for number in range(98):
            (self.root / "new" / str(number)).write_text("x")
        self.assertEqual(cleanup_history(self.root), [])
        (self.root / "old" / "extra").write_text("x")
        self.assertEqual(cleanup_history(self.root), ["old"])
        self.assertEqual(sum(len(files) for _, _, files in os.walk(self.root)), 99)

    def test_direct_files_and_unmanaged_nested_files_count(self):
        generate_history_id(self.root, "app", "current")
        direct = self.root / "old.txt"
        direct.write_text("x")
        os.utime(direct, (1, 1))
        unmanaged = self.root / "unmanaged"
        unmanaged.mkdir()
        (unmanaged / "nested").write_text("x")
        self.assertEqual(cleanup_history(self.root, max_files=2, protected_id="current"), ["old.txt"])
        self.assertTrue((unmanaged / "nested").exists())

    def test_save_retains_current_history_and_surfaces_limit_error(self):
        generate_history_id(self.root, "app", "current")
        with self.assertLogs("impl_01_os_tools.src.libs.tools.history", level="ERROR"):
            with self.assertRaisesRegex(OSError, "limit exceeded"):
                save_history(self.root, "current", "file", "kept", max_files=1)
        self.assertEqual(read_history_file(self.root, "current", "file"), b"kept")

    def test_failed_cleanup_is_logged_and_other_candidates_are_processed(self):
        generate_history_id(self.root, "app", "fails", self.now_ms - 1000)
        generate_history_id(self.root, "app", "removable", self.now_ms - 500)
        original_delete = delete_history

        def delete_with_failure(root, history_id):
            if history_id == "fails":
                raise PermissionError("denied")
            original_delete(root, history_id)

        with patch("impl_01_os_tools.src.libs.tools.history.delete_history", side_effect=delete_with_failure):
            with self.assertLogs("impl_01_os_tools.src.libs.tools.history", level="ERROR"):
                with self.assertRaisesRegex(OSError, "denied"):
                    cleanup_history(self.root, max_files=0)
        self.assertTrue((self.root / "fails").exists())
        self.assertFalse((self.root / "removable").exists())

    def test_cli_generate_save_get_and_collision(self):
        command = [sys.executable, "-B", "-m", "impl_01_os_tools.src.libs.tools.history"]
        def run(*args):
            return subprocess.run(command + list(args), capture_output=True, text=True)

        generated = run("generate", str(self.root), "app", "--id", "custom", "--created-at-ms", str(self.now_ms))
        self.assertEqual(generated.returncode, 0, generated.stderr)
        self.assertEqual(generated.stdout.strip(), "custom")
        duplicate = run("generate", str(self.root), "app", "--id", "custom")
        self.assertNotEqual(duplicate.returncode, 0)
        self.assertEqual(run("save", str(self.root), "custom", "query.txt", "hello").returncode, 0)
        listed = run("get", str(self.root), "--category", "app")
        self.assertEqual(json.loads(listed.stdout)[0]["files"], ["query.txt"])
        read = run("get", str(self.root), "--id", "custom", "--file", "query.txt")
        self.assertEqual(read.stdout, "hello")
        self.assertEqual(run("delete", str(self.root), "custom").returncode, 0)


if __name__ == "__main__":
    unittest.main()
