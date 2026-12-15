"""資料を読み込んでから Linux のシステムコールを制限し、生成コードを実行する。"""
import ctypes
import errno
import os
import resource
import sys
from pathlib import Path

# 制限後にファイルを開かず import できるよう、集計用モジュールを先に読み込む。
import collections
import itertools
import json
import math
import re
import statistics

DOCUMENT_ROOT = Path(__file__).resolve().parents[2] / "resources/extracted/ibm/mqtt_v3.1ja"


def restrict():
    for key, limit in (
        (resource.RLIMIT_CPU, 3),
        (resource.RLIMIT_AS, 256 * 1024 * 1024),
        (resource.RLIMIT_FSIZE, 64 * 1024),
        (resource.RLIMIT_CORE, 0),
    ):
        resource.setrlimit(key, (limit, limit))

    sec = ctypes.CDLL("libseccomp.so.2")
    sec.seccomp_init.restype = ctypes.c_void_p
    deny = 0x00050000 | errno.EPERM  # SCMP_ACT_ERRNO
    allow = 0x7FFF0000  # SCMP_ACT_ALLOW
    ctx = ctypes.c_void_p(sec.seccomp_init(deny))
    if not ctx:
        raise RuntimeError("seccomp_init failed")
    try:
        # 標準入出力、メモリ管理、時計、シグナル、終了に限定する。
        names = """
            read write close fstat lseek brk mmap mremap munmap mprotect madvise
            futex clock_gettime gettimeofday getrandom getpid gettid
            rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack exit exit_group
        """
        for name in names.split():
            number = sec.seccomp_syscall_resolve_name(name.encode())
            if number < 0 or sec.seccomp_rule_add(ctx, allow, number, 0):
                raise RuntimeError(f"seccomp rule failed: {name}")
        if sec.seccomp_load(ctx):
            raise RuntimeError("seccomp_load failed")
    finally:
        sec.seccomp_release(ctx)


if __name__ == "__main__":
    source = sys.stdin.read()
    pages = {p.name: p.read_text(encoding="utf-8") for p in sorted(DOCUMENT_ROOT.glob("page_*.md"))
             if not p.is_symlink()}
    if not pages:
        sys.exit("MQTT pages not found")
    restrict()
    exec(compile(source, sys.argv[1], "exec"), {"pages": pages, "__name__": "__main__"})
