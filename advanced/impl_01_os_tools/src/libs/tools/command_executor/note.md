
# AI が find コマンド使う場合の応答サンプル
```json
{
  "message": {
    "role": "assistant",
    "tool_calls": [
      {
        "function": {
          "name": "execute_command",
          "arguments": {
            "command": "find",
            "args": [".", "-name", "hoge.py"]
          }
        }
      }
    ]
  }
}
```

