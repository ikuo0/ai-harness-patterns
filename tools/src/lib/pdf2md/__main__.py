"""Command-line entry point for PDF to Markdown conversion."""

import argparse
import sys

from . import convert_pdf


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert a PDF to Markdown pages.")
    parser.add_argument("--input-pdf", required=True, help="Input PDF file")
    parser.add_argument("--output-dir", required=True, help="Output directory")
    parser.add_argument("--prefix", default="page_", help="Page filename prefix")
    parser.add_argument("--suffix", default="", help="Page filename suffix")
    parser.add_argument(
        "--overwrite",
        nargs="?",
        const="true",
        default="false",
        type=str.lower,
        choices=("true", "false"),
        help="Overwrite existing output (default: false)",
    )
    args = parser.parse_args()
    try:
        convert_pdf(
            args.input_pdf,
            args.output_dir,
            prefix=args.prefix,
            suffix=args.suffix,
            overwrite=args.overwrite == "true",
        )
    except (OSError, RuntimeError, ValueError) as error:
        print(f"pdf2md: {error}", file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
