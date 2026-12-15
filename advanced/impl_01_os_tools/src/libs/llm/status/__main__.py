"""Command-line entry point for Ollama status checks."""

import argparse
import json
import sys

from impl_01_os_tools.src.libs.llm.llm import DEFAULT_MODEL, DEFAULT_TIMEOUT
from . import check_status


def main() -> None:
    parser = argparse.ArgumentParser(description="Check Ollama and a model.")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--host", required=True, help="Ollama URL")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="Request timeout in seconds")
    args = parser.parse_args()
    try:
        status = check_status(args.model, host=args.host, timeout=args.timeout)
        print(json.dumps(status, ensure_ascii=False, indent=2))
        if not status["model_available"] or not status["model_responded"]:
            raise SystemExit(1)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"llm.status: {error}", file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
