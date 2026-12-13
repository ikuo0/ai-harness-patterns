import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

from tools.src.lib.pdf2md import convert_pdf


class Pdf2mdTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.pdf = self.root / "sample.pdf"
        self.output = self.root / "output"
        with pymupdf.open() as document:
            for text in ("First page", "Second page"):
                page = document.new_page()
                page.insert_text((72, 72), text)
            document.save(self.pdf)

    def test_conversion_and_index(self):
        result = convert_pdf(self.pdf, self.output, prefix="page", suffix="end")

        self.assertIn("First page", (self.output / "page001end.md").read_text())
        self.assertIn("Second page", (self.output / "page002end.md").read_text())
        self.assertEqual(result, json.loads((self.output / "index.json").read_text()))
        self.assertEqual(result["metadata"]["pdf_info"]["page_count"], 2)
        self.assertEqual(result["metadata"]["pdf_info"]["file_size"], self.pdf.stat().st_size)
        self.assertEqual(result["pages"]["2"]["file"], "page002end.md")
        for page in result["pages"].values():
            self.assertLessEqual(page["start_time"], page["end_time"])

    def test_existing_page_prevents_any_output_and_overwrite_replaces_it(self):
        self.output.mkdir()
        existing = self.output / "page_002.md"
        existing.write_text("keep")
        with self.assertRaises(FileExistsError):
            convert_pdf(self.pdf, self.output)
        self.assertEqual(existing.read_text(), "keep")
        self.assertFalse((self.output / "page_001.md").exists())
        self.assertFalse((self.output / "index.json").exists())
        convert_pdf(self.pdf, self.output, overwrite=True)
        self.assertIn("Second page", existing.read_text())

    def test_existing_index_prevents_conversion(self):
        self.output.mkdir()
        (self.output / "index.json").write_text("keep")
        with self.assertRaises(FileExistsError):
            convert_pdf(self.pdf, self.output)
        self.assertFalse((self.output / "page_001.md").exists())

    def test_conversion_failure_does_not_create_index(self):
        with patch("tools.src.lib.pdf2md.pymupdf4llm.to_markdown", side_effect=RuntimeError("failed")):
            with self.assertRaisesRegex(RuntimeError, "failed"):
                convert_pdf(self.pdf, self.output)
        self.assertFalse((self.output / "index.json").exists())

    def test_filename_cannot_escape_output_directory(self):
        for prefix, suffix in (("../", ""), ("", "\\elsewhere")):
            with self.subTest(prefix=prefix, suffix=suffix):
                with self.assertRaises(ValueError):
                    convert_pdf(self.pdf, self.output, prefix, suffix)
        self.assertFalse(self.output.exists())

    def test_cli_overwrite_boolean(self):
        command = [
            sys.executable, "-m", "tools.src.lib.pdf2md",
            "--input-pdf", str(self.pdf), "--output-dir", str(self.output),
        ]
        subprocess.run(command, check=True, capture_output=True, text=True)
        failed = subprocess.run(command + ["--overwrite", "False"], capture_output=True, text=True)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("already exists", failed.stderr)
        subprocess.run(command + ["--overwrite", "True"], check=True, capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
