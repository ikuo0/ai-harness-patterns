# impl_01_os_tools について

AIにLinuxコマンドと資料のパスを与えて操作させるツールです。
検索、フィルタ、要約、翻訳などをコンソールから行います

# 使い方

## Ollama とモデルの準備

リポジトリルートで、WSL など Docker Compose を利用できる環境から実行します。
初回のモデル取得にはネットワーク接続とディスク空き容量が必要です。

```bash
# Ollama を起動し、既定モデルを取得する
docker compose up -d ollama
docker compose exec ollama ollama pull qwen3:8b

# 起動状態と取得済みモデルを確認する
docker compose ps ollama
docker compose exec ollama ollama list
```

devcontainer の Docker in Docker は設定が必要なため、上記の Docker コマンドは
WSL 上での実行を推奨します。モデルの既定値は `qwen3:8b` です。
別のモデルを使う場合は、そのモデルを取得し、アプリの設定でも同じ名前を指定します。

devcontainer 内の `/workspace` から、接続とモデルの応答を確認できます。
`ollama` は Compose ネットワーク内のサービス名です。

```bash
python -m impl_01_os_tools.src.libs.llm.status \
  --host http://ollama:11434 --model qwen3:8b
```

## MQTT 資料への問い合わせ

```bash
# 凡例
python -m impl_01_os_tools.src.app.mqtt_query \
  --history-directory <履歴専用フォルダ> \
  --log-directory tmp/impl_01_os_tools_work/logs --ollama-host http://ollama:11434

# 実際の実行例
python -m impl_01_os_tools.src.app.mqtt_query \
  --log-directory tmp/impl_01_os_tools_work/logs \
  --history-directory tmp/impl_01_os_tools_work/history --ollama-host http://ollama:11434
```

質問を入力し、Ctrl+D で送信します。資料検索と再問い合わせを行い、
保存した履歴から回答を表示します。履歴フォルダには履歴以外を置かないでください。
開始・終了時刻と処理中のログはログフォルダに記録します。
`--think=false` を追加すると Ollama に思考の無効化を指定します。
設定や履歴の詳細は [MQTT アプリ仕様](src/app/mqtt_query/spec.md)を参照してください。

コマンド実行例

```bash
# 凡例
python -m impl_01_os_tools.src.libs.llm.query \
  --host http://ollama:11434 \
  --document-root <document_root> \
  --input-system-prompt <system_prompt_file> \
  --output-prompt <output_prompt_file> --output-result <output_result_file>
```

実行後テキスト入力状態となり、Ctrl+D で入力を終了すると AI へのクエリが送信され、結果が保存されます。

--output-prompt には AI に送信するクエリの内容が保存されます。
--output-result には AI からの応答結果が保存されます。

このコマンドは１回の問い合わせのみを行い、ツール呼び出しの実行やハーネスループは行いません。

## アプリの設定

`definitions.config.create_config` は、アプリが用意した引数と
`definitions.config_template.config_template` の既定値から、変更できない設定を生成します。
`document_root` と `history_directory` は必須です。`ollama_host` は設定テンプレートの
既定値を使用するか、アプリ側で上書きします。システムプロンプトの
`{document_root}` は生成時に置換されます。

```python
from impl_01_os_tools.src.libs.definitions.config import create_config

config = create_config(
    "/path/to/documents", "/path/to/history",
    ollama_host="http://ollama:11434", model="qwen3:8b",
)
# 例: LLM 呼び出し時に config.model、config.ollama_host、config.llm_timeout を渡す
```

環境変数を使用する場合はアプリ側で読み取り、アプリ引数があればそちらを優先してから
`create_config` に渡します。設定・LLM ライブラリ自体は環境変数を読みません。
LLM ライブラリを直接実行する場合は、必ず上記のように `--host` を指定します。

## ハーネスループ

`harness.harness.run_harness` は LLM のツール要求に応じてコマンドを実行し、
最終回答まで問い合わせを繰り返します。結果の保存はアプリ側が行います。
設定の既定値は LLM 呼び出し上限 10 回、累積トークン上限 20,000、
バッファ 2,000 です。`create_config` の `harness_max_calls`、
`harness_max_tokens`、`harness_token_buffer` で上書きできます。
上限判定は応答後に行うため、超過を完全に防ぐものではありません。

使用方法とエラー時の途中結果については
[ハーネス仕様](src/libs/harness/harness/spec.md)を参照してください。

