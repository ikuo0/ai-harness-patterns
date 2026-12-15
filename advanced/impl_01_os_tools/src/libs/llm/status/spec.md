# LLM ステータス取得

`check_status(model="qwen3:8b", *, host, timeout=120)` は Ollama のバージョン、
モデル一覧、指定モデルの有無を取得します。モデルが存在する場合は１回問い合わせて
応答も確認します。接続・API エラーは呼び出し側に伝えます。

結果の `server_reachable`、`model_available`、`model_responded` を分けて確認できます。
モデルがない場合、`model_responded` は `null`（未実行）です。応答が空の場合は `false` です。
問い合わせを実施した場合、API 応答全体を `response` に含めます。

```bash
python -m impl_01_os_tools.src.libs.llm.status --host http://ollama:11434 --model qwen3:8b
```

`--host` は必須で、`--timeout`（秒）も指定できます。モデルがない、応答が空、または通信に失敗した場合、
CLI は非ゼロで終了します。
