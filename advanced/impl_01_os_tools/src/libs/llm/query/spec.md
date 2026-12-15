# LLM 問い合わせ

質問を１回送信し、リクエストと応答を指定ファイルに保存します。ツール呼び出しが返っても
実行や再問い合わせは行いません。ハーネスループは別モジュールが担当します。

## 使い方

```bash
python -m impl_01_os_tools.src.libs.llm.query \
  --host http://ollama:11434 \
  --document-root <document_root> \
  --input-system-prompt <system_prompt_file> \
  --output-prompt <prompt_file> \
  --output-result <result_file>
```

標準入力で質問を入力し、Ctrl+D で送信します。`--document-root` はシステムメッセージに
追加されますが、ファイルアクセスを制限するものではありません。
モデルは既定で `qwen3:8b` です。接続先は環境変数や既定値を参照しないため、
`--host` で必ず指定します。必要に応じて `--model`、`--timeout`（秒）、`--user` を指定できます。
`--user` の省略時は UUID4 を生成し、２つの出力で共通に使用します。

`--tools-file <JSONファイル>` を指定すると、Ollama 形式のツール定義の配列を送信します。
指定しなければツール定義は送信しません。出力ファイルが存在する場合はエラーとなり、
上書きしません。API 失敗時は保存済みの prompt ファイルを残し、不完全な result ファイルは削除します。

## Python からの利用

`query(prompt, system_prompt, document_root, output_prompt, output_result, model=...,
*, host, user=None, tools=None, timeout=120)` で呼び出し、保存した結果と同じ辞書を返します。
出力先はどちらも呼び出し側が指定します。

## 保存形式

prompt ファイルは次の内容を保持します。`messages` は実際に送るシステム・ユーザーメッセージ、
`tools` は指定時のみ含まれます。

```json
{
  "metadata": {"timestamp": 0, "user": "<user_identifier>"},
  "prompt": "<query_prompt>",
  "model": "qwen3:8b",
  "messages": [{"role": "system", "content": "..."}, {"role": "user", "content": "..."}]
}
```

result ファイルの `outputs` は１回分です。`response` には `message.content`、
`message.tool_calls`、`thinking` 等を含む API 応答全体を保存します。
`response.total_tokens` は入力と出力のトークン数の合計です。トークン数の欠落・不正時は
`InvalidTokenUsageError` を送出し、result ファイルは保存しません。
`type` は `tool_call`、`final`、または未完了・途中終了の `assistant` です。
時刻と経過時間は整数のミリ秒です。

```json
{
  "metadata": {"start_time": 0, "end_time": 0, "elapsed_time": 0, "user": "<user_identifier>"},
  "outputs": [{
    "type": "final",
    "metadata": {"start_time": 0, "end_time": 0, "elapsed_time": 0},
    "response": {
      "message": {"role": "assistant", "content": "..."},
      "done": true, "prompt_eval_count": 10, "eval_count": 5, "total_tokens": 15
    }
  }]
}
```
