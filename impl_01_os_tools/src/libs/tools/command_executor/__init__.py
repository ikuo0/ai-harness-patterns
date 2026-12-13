"""Execute a command with an explicit argument list."""

import subprocess
from pathlib import Path


def execute_command(
    command: str, args: list[str], document_root: str | Path
) -> subprocess.CompletedProcess[str]:
    """Run a command in document_root and capture its output."""
    if not isinstance(command, str) or not command:
        raise ValueError("command must be a non-empty string")
    if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
        raise ValueError("args must be a list of strings")
    return subprocess.run(
        [command, *args],
        cwd=document_root,
        capture_output=True,
        text=True,
        check=False,
    )
