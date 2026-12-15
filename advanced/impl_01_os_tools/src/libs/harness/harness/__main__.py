"""Command-line entry point for the harness loop."""

import argparse
import json
import sys
from pathlib import Path

from impl_01_os_tools.src.libs.definitions.config_template import config_template
from . import HarnessError, run_harness


def main() -> None:
    parser = argparse.ArgumentParser(description="Run an Ollama command-tool loop.")
    parser.add_argument("--document-root", required=True)
    parser.add_argument("--input-system-prompt", required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--model", default=config_template["model"])
    parser.add_argument("--timeout", type=float, default=config_template["llm_timeout"])
    think_options = parser.add_mutually_exclusive_group()
    think_options.add_argument("--think", choices=("true", "false"))
    think_options.add_argument("--no-think", dest="think", action="store_const", const="false", help=argparse.SUPPRESS)
    parser.add_argument("--max-calls", type=int, default=config_template["harness_max_calls"])
    parser.add_argument("--max-tokens", type=int, default=config_template["harness_max_tokens"])
    parser.add_argument("--token-buffer", type=int, default=config_template["harness_token_buffer"])
    args = parser.parse_args()

    try:
        result = run_harness(
            sys.stdin.read(),
            Path(args.input_system_prompt).read_text(encoding="utf-8"),
            args.document_root,
            host=args.host,
            model=args.model,
            max_calls=args.max_calls,
            max_tokens=args.max_tokens,
            token_buffer=args.token_buffer,
            timeout=args.timeout,
            think=config_template["llm_think"] if args.think is None else args.think == "true",
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except HarnessError as error:
        print(json.dumps(error.result, ensure_ascii=False, indent=2))
        print(f"harness: {error}", file=sys.stderr)
        raise SystemExit(1) from error
    except (OSError, ValueError) as error:
        print(f"harness: {error}", file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
