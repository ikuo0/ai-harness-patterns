"""AI のコマンドを受け取る子プロセス専用のランチャー。"""
import ctypes
import os
import platform
import subprocess
import sys

PROGRAMS = ["/bin/sh", *(f"/usr/bin/{name}" for name in
                         ("ls", "find", "grep", "cat", "sed", "head", "tail", "wc", "sort", "uniq"))]
EXECUTE, READ_FILE, READ_DIR = 1, 4, 8


def libraries():
    # AI の入力は渡さず、固定した実行ファイルの依存先だけを調べる。
    output = subprocess.check_output(["/usr/bin/ldd", *PROGRAMS], text=True)
    return {word for word in output.split() if word.startswith("/") and not word.endswith(":")}


def restrict():
    if sys.platform != "linux" or platform.machine() not in ("x86_64", "aarch64"):
        raise RuntimeError("Landlock requires Linux x86_64 or aarch64")
    create, add_rule, restrict_self = 444, 445, 446
    libc = ctypes.CDLL(None, use_errno=True)

    def check(result):
        if result < 0:
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))
        return result

    abi = check(libc.syscall(create, None, 0, 1))
    # ABI 1 の全ファイル操作に加え、対応環境では REFER、TRUNCATE、IOCTL_DEV も扱う。
    bits = 13 + (abi >= 2) + (abi >= 3) + (abi >= 5)
    access = ctypes.c_uint64((1 << bits) - 1)
    ruleset = check(libc.syscall(create, ctypes.byref(access), ctypes.sizeof(access), 0))

    class PathRule(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("allowed_access", ctypes.c_uint64), ("parent_fd", ctypes.c_int)]

    def allow(path, rights):
        fd = os.open(path, os.O_PATH)
        try:
            rule = PathRule(rights, fd)
            check(libc.syscall(add_rule, ruleset, 1, ctypes.byref(rule), 0))
        finally:
            os.close(fd)

    try:
        allow(".", READ_FILE | READ_DIR)
        for path in set(PROGRAMS) | libraries():
            allow(path, EXECUTE | READ_FILE)
        check(libc.prctl(38, 1, 0, 0, 0))  # PR_SET_NO_NEW_PRIVS
        check(libc.syscall(restrict_self, ruleset, 0))
    finally:
        os.close(ruleset)


if __name__ == "__main__":
    try:
        restrict()
    except Exception as error:
        sys.exit(f"Landlock setup failed: {error}")
    os.execv("/bin/sh", ["sh", "-c", sys.argv[1]])
