"""Command-line entry point for a single LLM query."""

import argparse
import json
import sys
from pathlib import Path

from impl_01_os_tools.src.libs.llm.llm import DEFAULT_MODEL, DEFAULT_TIMEOUT
from . import query


def main() -> None:
    parser = argparse.ArgumentParser(description="Send one query to Ollama.")
    parser.add_argument("--document-root", required=True)
    parser.add_argument("--input-system-prompt", required=True)
    parser.add_argument("--output-prompt", required=True)
    parser.add_argument("--output-result", required=True)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--host", required=True, help="Ollama URL")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="Request timeout in seconds")
    parser.add_argument("--user", help="User identifier (default: UUID4)")
    parser.add_argument("--tools-file", help="JSON file containing a tools array")
    args = parser.parse_args()
    try:
        system_prompt = Path(args.input_system_prompt).read_text(encoding="utf-8")
        prompt = sys.stdin.read()
        tools = None
        if args.tools_file:
            with open(args.tools_file, encoding="utf-8") as file:
                tools = json.load(file)
        result = query(
            prompt,
            system_prompt,
            args.document_root,
            args.output_prompt,
            args.output_result,
            model=args.model,
            host=args.host,
            user=args.user,
            tools=tools,
            timeout=args.timeout,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, RuntimeError) as error:
        print(f"llm.query: {error}", file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
