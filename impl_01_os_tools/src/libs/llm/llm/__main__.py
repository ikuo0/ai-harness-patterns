"""Command-line entry point for the Ollama client."""

import argparse
import json
import sys

from . import DEFAULT_MODEL, DEFAULT_TIMEOUT, chat, get_version, list_models


def main() -> None:
    parser = argparse.ArgumentParser(description="Call the Ollama API.")
    parser.add_argument("--host", required=True, help="Ollama URL")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="Request timeout in seconds")
    subparsers = parser.add_subparsers(dest="action", required=True)
    subparsers.add_parser("version")
    subparsers.add_parser("models")
    chat_parser = subparsers.add_parser("chat", help="Read a JSON messages array from stdin")
    chat_parser.add_argument("--model", default=DEFAULT_MODEL)
    think_options = chat_parser.add_mutually_exclusive_group()
    think_options.add_argument("--think", choices=("true", "false"))
    think_options.add_argument("--no-think", dest="think", action="store_const", const="false", help=argparse.SUPPRESS)
    chat_parser.add_argument("--tools-file", help="JSON file containing a tools array")
    args = parser.parse_args()

    try:
        if args.action == "version":
            result = get_version(args.host, args.timeout)
        elif args.action == "models":
            result = list_models(args.host, args.timeout)
        else:
            messages = json.load(sys.stdin)
            tools = None
            if args.tools_file:
                with open(args.tools_file, encoding="utf-8") as file:
                    tools = json.load(file)
            think = None if args.think is None else args.think == "true"
            result = chat(args.model, messages, tools, host=args.host, timeout=args.timeout, think=think)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, RuntimeError) as error:
        print(f"llm: {error}", file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
