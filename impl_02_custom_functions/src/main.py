import json
import sys
from urllib.request import Request, urlopen

SYSTEM_PROMPT = """あなたは MQTT V3.1 の購読設定を確認する担当です。
各購読フィルターと配信トピックの組み合わせごとに必ず match_topic を呼んでください。
入力の大文字小文字やスラッシュは変えず、関数の判定をそのまま採用し、理由を日本語で説明してください。
無効な入力と不一致を区別し、情報が不足していれば質問してください。
"""

MATCH_TOOL = {
    "type": "function",
    "function": {
        "name": "match_topic",
        "description": "MQTT の購読フィルターが配信トピックに一致するかを判定する",
        "parameters": {
            "type": "object",
            "properties": {
                "topic_filter": {"type": "string", "description": "購読フィルター。例 finance/#"},
                "topic": {"type": "string", "description": "配信トピック。例 finance/stock"},
            },
            "required": ["topic_filter", "topic"],
        },
    },
}


def match_topic(topic_filter, topic):
    """MQTT V3.1 付録 A の + と # をレベル単位で照合する。"""
    for value in (topic_filter, topic):
        if not isinstance(value, str) or not value or "\0" in value:
            raise ValueError("空文字やヌル文字を含む入力は使えません")
    if "+" in topic or "#" in topic:
        raise ValueError("配信トピックにワイルドカードは使えません")

    levels = topic_filter.split("/")
    # 末尾の # は残りがゼロ階層でも一致する。
    multi = levels[-1] == "#"
    if multi:
        levels.pop()
    for level in levels:
        if "#" in level or ("+" in level and level != "+"):
            raise ValueError("# は末尾の一階層、+ は任意の一階層を単独で占める必要があります")

    parts = topic.split("/")
    if len(parts) < len(levels) or (not multi and len(parts) != len(levels)):
        return False
    return all(pattern == "+" or pattern == part for pattern, part in zip(levels, parts))


def run_tool(function):
    print(json.dumps(function, ensure_ascii=False), file=sys.stderr)
    if function["name"] != "match_topic":
        return "未対応の関数です"
    try:
        matched = match_topic(**function["arguments"])
    except (KeyError, TypeError, ValueError) as error:
        return f"入力エラー {error}"
    result = "一致" if matched else "不一致"
    args = function["arguments"]
    rule = "# は親自身を含むゼロ階層以上、+ はちょうど一階層に一致します。"
    return f"購読 {args['topic_filter']}、配信 {args['topic']} の判定は【{result}】です。{rule}"


def ai_query(host, messages):
    body = {
        "model": "qwen3:8b",
        "messages": messages,
        "tools": [MATCH_TOOL],
        "stream": False,
        "think": False,
    }
    request = Request(
        host.rstrip("/") + "/api/chat",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request) as response:
        return json.load(response)["message"]


def main():
    host = sys.argv[1]
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": sys.stdin.read()},
    ]
    while True:
        response = ai_query(host, messages)
        messages.append(response)
        if not response.get("tool_calls"):
            break
        for call in response["tool_calls"]:
            result = run_tool(call["function"])
            print(result, file=sys.stderr)
            messages.append({"role": "tool", "tool_name": call["function"]["name"], "content": result})

    print(response["content"])


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        sys.exit(str(error))
