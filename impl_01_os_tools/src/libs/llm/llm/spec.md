# Ollama API 通信

`get_version(host, timeout=120)`、`list_models(host, timeout=120)`、
`chat(model, messages, tools=None, *, host, timeout=120, think=None)` を提供します。
`chat` は `/api/chat` に非ストリーミングで１回送信し、応答全体に
`total_tokens`（`prompt_eval_count + eval_count`）を追加した辞書を返します。
各トークン数が欠落または不正な場合は `InvalidTokenUsageError` を送出し、
例外の `response` に元の応答を保持します。
ツール定義・会話履歴は呼び出し側から渡し、ツール実行やループは行いません。
`think=False` は Ollama に `think: false` を送信し、`True` は `think: true` を送信します。
`None` の場合はフィールドを省略してモデルの既定動作を使用します。

`host` は必須で、既定値や環境変数は参照しません。
通信・API・JSON エラーは呼び出し側に伝えます。

```bash
python -m impl_01_os_tools.src.libs.llm.llm --host http://ollama:11434 version
python -m impl_01_os_tools.src.libs.llm.llm --host http://ollama:11434 models
echo '[{"role":"user","content":"こんにちは"}]' | \
  python -m impl_01_os_tools.src.libs.llm.llm --host http://ollama:11434 chat --model qwen3:8b
```

`--host` は必須で、`--timeout` とともにサブコマンドの前に指定します。`chat` では必要に応じて
`--tools-file <JSONファイル>` で Ollama 形式のツール定義の配列を指定できます。
`chat` では `--think=true` または `--think=false` も指定できます。
従来の `--no-think` も `--think=false` として使用できます。
