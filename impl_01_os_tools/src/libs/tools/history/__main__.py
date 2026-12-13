"""CLI for the file-based history module."""

import argparse
import json
import sys

from . import cleanup_history, delete_history, generate_history_id, get_history, read_history_file, save_history
from impl_01_os_tools.src.libs.definitions.config_template import config_template


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage file-based histories")
    subparsers = parser.add_subparsers(dest="action", required=True)

    generate = subparsers.add_parser("generate", help="Reserve a history ID")
    generate.add_argument("root")
    generate.add_argument("category")
    generate.add_argument("--id")
    generate.add_argument("--created-at-ms", type=int)

    save = subparsers.add_parser("save", help="Save a UTF-8 file")
    save.add_argument("root")
    save.add_argument("history_id")
    save.add_argument("filename")
    save.add_argument("content")
    save.add_argument("--retention-days", type=int, default=config_template["history_retention_days"])
    save.add_argument("--max-files", type=int, default=config_template["history_max_files"])

    get = subparsers.add_parser("get", help="List histories or read one file")
    get.add_argument("root")
    get.add_argument("--id")
    get.add_argument("--category")
    get.add_argument("--start-time", type=int)
    get.add_argument("--end-time", type=int)
    get.add_argument("--file")

    delete = subparsers.add_parser("delete", help="Delete one history")
    delete.add_argument("root")
    delete.add_argument("history_id")

    cleanup = subparsers.add_parser("cleanup", help="Apply retention rules")
    cleanup.add_argument("root")
    cleanup.add_argument("--retention-days", type=int, default=config_template["history_retention_days"])
    cleanup.add_argument("--max-files", type=int, default=config_template["history_max_files"])

    args = parser.parse_args()
    if args.action == "get" and args.file and not args.id:
        parser.error("--file requires --id")
    if args.action == "get" and args.file and any(
        value is not None for value in (args.category, args.start_time, args.end_time)
    ):
        parser.error("--file cannot be combined with category or time filters")
    try:
        if args.action == "generate":
            print(generate_history_id(args.root, args.category, args.id, args.created_at_ms))
        elif args.action == "save":
            print(save_history(args.root, args.history_id, args.filename, args.content, args.retention_days, args.max_files))
        elif args.action == "get":
            if args.file:
                sys.stdout.buffer.write(read_history_file(args.root, args.id, args.file))
            else:
                print(json.dumps(get_history(args.root, args.id, args.category, args.start_time, args.end_time), ensure_ascii=False, indent=2))
        elif args.action == "delete":
            delete_history(args.root, args.history_id)
        else:
            print(json.dumps(cleanup_history(args.root, args.retention_days, args.max_files), ensure_ascii=False))
    except (OSError, ValueError) as error:
        print(f"history: {error}", file=sys.stderr)
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
