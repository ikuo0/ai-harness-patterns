import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from tempfile import mkdtemp
from urllib.request import Request, urlopen

SYSTEM_PROMPT = """MQTT V3.1 仕様書について、必ず run_python を使って実測してください。
pages はファイル名（例 page_001.md）をキー、本文を値とする辞書として定義済みです。
pages を再定義せず、pages.items() などで集計してください。ファイル操作、通信は禁止です。
標準ライブラリは re, collections, itertools, json, math, statistics が使えます。
コードだけを code に入れ、必要な結果を print してください。毎回新しい環境で実行されます。
エラーが出たら修正して再実行し、成功した実行結果を根拠に日本語で簡潔に回答してください。
"""

TOOL = {
    "type": "function",
    "function": {
        "name": "run_python",
        "description": "資料の辞書 pages を使う Python コードを実行して出力を取得する",
        "parameters": {
            "type": "object",
            "properties": {"code": {"type": "string"}},
            "required": ["code"],
        },
    },
}


def ai_query(host, messages):
    body = {"model": "qwen3:8b", "messages": messages, "tools": [TOOL],
            "stream": False, "think": False}
    request = Request(host.rstrip("/") + "/api/chat", data=json.dumps(body).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=120) as response:
        return json.load(response)["message"]


def run_python(code, folder, number):
    script = folder / f"{number:02}.py"
    stdout = script.with_suffix(".stdout.txt")
    stderr = script.with_suffix(".stderr.txt")
    script.write_text(code, encoding="utf-8")
    print(script, code, sep="\n", file=sys.stderr)
    worker = Path(__file__).resolve().with_name("worker.py")
    with stdout.open("wb") as out, stderr.open("wb") as err:
        try:
            result = subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-u", worker, script.name],
                input=script.read_bytes(), stdout=out, stderr=err, env={}, timeout=6,
            )
            status = f"exit={result.returncode}"
        except subprocess.TimeoutExpired:
            status = "timeout"
        except OSError as error:
            status = f"launch failed: {error}"
    script.with_suffix(".status.txt").write_text(status, encoding="utf-8")
    output = stdout.read_text(errors="replace")
    errors = stderr.read_text(errors="replace")
    if len(output) > 2000:
        output = output[:2000] + "\n（以降省略）"
    return status == "exit=0", f"{status}\nstdout:\n{output}\nstderr:\n{errors[-1000:]}"


def main():
    host = sys.argv[1]
    question = sys.stdin.read()
    tmp = Path.cwd() / "tmp"
    tmp.mkdir(exist_ok=True)
    folder = Path(mkdtemp(prefix=datetime.now().strftime("%Y%m%d_%H%M%S_"), dir=tmp))
    print(folder, file=sys.stderr)
    (folder / "question.txt").write_text(question, encoding="utf-8")
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": question}]
    count = 0
    success = False
    reminded = False
    while True:
        response = ai_query(host, messages)
        messages.append(response)
        if not response.get("tool_calls"):
            if not success:
                if reminded or count >= 5:
                    sys.exit("実行に成功しませんでした。保存された履歴を確認してください。")
                messages.append({"role": "user", "content": "まだ成功した結果がありません。今すぐ run_python で実行してください。"})
                reminded = True
                continue
            (folder / "answer.txt").write_text(response["content"], encoding="utf-8")
            print(response["content"])
            return
        for call in response["tool_calls"]:
            function = call["function"]
            if function["name"] != "run_python" or count >= 5:
                sys.exit("未対応の関数、または実行回数の上限に達しました。")
            count += 1
            success, result = run_python(function["arguments"]["code"], folder, count)
            reminded = False
            print(result, file=sys.stderr)
            messages.append({"role": "tool", "tool_name": "run_python", "content": result})


if __name__ == "__main__":
    main()
