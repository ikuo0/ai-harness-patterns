"""Command-line entry point for command execution."""

import argparse
import json
import sys

from . import execute_command


def main() -> None:
    parser = argparse.ArgumentParser(description="Execute a command in a document directory.")
    parser.add_argument("--document-root", required=True, help="Working directory for the command")
    parser.add_argument("command", help="Command to execute")
    parser.add_argument("args", nargs=argparse.REMAINDER, help="Arguments passed to the command")
    arguments = parser.parse_args()

    try:
        result = execute_command(arguments.command, arguments.args, arguments.document_root)
    except (OSError, ValueError) as error:
        print(f"command_executor: {error}", file=sys.stderr)
        raise SystemExit(1) from error

    print(json.dumps({
        "stdout": result.stdout,
        "stderr": result.stderr,
        "returncode": result.returncode,
    }, ensure_ascii=False))
    if result.returncode:
        raise SystemExit(result.returncode if result.returncode > 0 else 128 - result.returncode)


if __name__ == "__main__":
    main()
