"""Convert PDF pages to Markdown and record their metadata."""

import json
import time
from pathlib import Path

import pymupdf
import pymupdf4llm


def convert_pdf(
    input_pdf: str | Path,
    output_dir: str | Path,
    prefix: str = "page_",
    suffix: str = "",
    overwrite: bool = False,
) -> dict:
    """Convert each page and write index.json after a successful conversion."""
    for name, value in (("prefix", prefix), ("suffix", suffix)):
        if "/" in value or "\\" in value:
            raise ValueError(f"{name} must not contain path separators")

    input_path = Path(input_pdf)
    output_path = Path(output_dir)
    start_time = time.time_ns() // 1_000_000
    start_monotonic = time.monotonic_ns()

    with pymupdf.open(input_path) as document:
        if not document.is_pdf:
            raise ValueError(f"Input is not a PDF: {input_path}")
        if document.needs_pass:
            raise ValueError(f"PDF requires a password: {input_path}")

        page_files = [
            f"{prefix}{page_number:03d}{suffix}.md"
            for page_number in range(1, document.page_count + 1)
        ]
        index_path = output_path / "index.json"
        if not overwrite:
            for path in [index_path, *(output_path / name for name in page_files)]:
                if path.exists():
                    raise FileExistsError(f"Output already exists: {path}")

        pdf_info = {
            **document.metadata,
            "filename": input_path.name,
            "page_count": document.page_count,
            "file_size": input_path.stat().st_size,
        }
        output_path.mkdir(parents=True, exist_ok=True)
        pages = {}
        for page_number, filename in enumerate(page_files, start=1):
            page_start = time.time_ns() // 1_000_000
            markdown = pymupdf4llm.to_markdown(
                document, pages=[page_number - 1], show_progress=False
            )
            with (output_path / filename).open(
                "w" if overwrite else "x", encoding="utf-8"
            ) as output_file:
                output_file.write(markdown)
            pages[str(page_number)] = {
                "file": filename,
                "start_time": page_start,
                "end_time": time.time_ns() // 1_000_000,
            }

    end_time = time.time_ns() // 1_000_000
    result = {
        "metadata": {
            "input_pdf": str(input_pdf),
            "output_dir": str(output_dir),
            "prefix": prefix,
            "suffix": suffix,
            "overwrite": overwrite,
            "start_time": start_time,
            "end_time": end_time,
            "elapsed_time": (time.monotonic_ns() - start_monotonic) // 1_000_000,
            "pdf_info": pdf_info,
        },
        "pages": pages,
    }
    with index_path.open("w" if overwrite else "x", encoding="utf-8") as index_file:
        json.dump(result, index_file, ensure_ascii=False, indent=4)
        index_file.write("\n")
    return result
