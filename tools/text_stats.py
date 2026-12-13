#!/usr/bin/env python3
"""A small custom command that reports statistics for a UTF-8 text file."""

import argparse
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file")
    args = parser.parse_args()
    try:
        text = Path(args.file).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        print(f"ファイルを読み込めません: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({
        "lines": len(text.splitlines()),
        "words": len(text.split()),
        "characters": len(text),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
