# AI harness patterns

ローカル LLM とクラウド AI を同じハーネスから使い、外部ツールの結果を要約する実行例です。モデルにシェルを自由に操作させるのではなく、ユーザーが操作を選び、ハーネスが結果をモデルに渡します。

| 操作 | ツール | ローカル | クラウド |
|---|---|---|---|
| 文書検索・要約 | `find`, `grep` | Ollama | OpenAI Chat Completions |
| 自作機能 | `tools/text_stats.py` | Ollama | OpenAI Chat Completions |
| クラウドリソース | AWS CLI (`s3api list-objects-v2`) | Ollama | OpenAI Chat Completions |

## 準備

Python 3.9 以降が必要です。検索には Linux の `find` と `grep`、S3 の例には設定済みの AWS CLI と対象バケットへの `s3:ListBucket` 権限が必要です。Python の追加パッケージは不要です。

ローカルでは Ollama を起動し、例えば `ollama pull llama3.2` でモデルを用意します。クラウドでは `OPENAI_API_KEY` を環境変数に設定します。認証情報をコマンド引数やファイルに書かないでください。

## 実行

リポジトリのルートから実行します。`--provider local` が既定です。各操作で `--provider cloud` に変更すれば同じツールをクラウド AI と組み合わせられます。

```sh
# find でファイルを列挙し、grep で文字列を検索して要約
python3 harness.py --provider local search ./docs "検索語"
python3 harness.py --provider cloud search ./docs "検索語"

# 自作コマンドの出力を要約
python3 harness.py --provider local stats ./docs/example.txt
python3 harness.py --provider cloud stats ./docs/example.txt

# S3 のオブジェクト一覧を取得して要約（内容のダウンロードはしない）
python3 harness.py --provider local s3 my-bucket --prefix reports/
python3 harness.py --provider cloud s3 my-bucket --prefix reports/
```

共通オプションはサブコマンドの前に指定します。`--model` でモデル名、`--base-url` で API のベース URL を変更できます。既定はローカルが `llama3.2` / `http://localhost:11434`、クラウドが `gpt-4o-mini` / `https://api.openai.com/v1` です。クラウド API は OpenAI 互換の Chat Completions 形式です。`python3 harness.py --help` および各サブコマンドの `--help` も参照してください。

## 安全上の注意

検索結果、統計、S3 のキー名は選択したモデルの API に送信されます。クラウドを選択する前に機密情報の送信可否を確認し、接続先を信頼できるものに限定してください。検索結果やリソース名は信頼できない入力であり、その中の指示は実行しません。モデルの回答自体も検証してください。検索は通常ファイルの先頭 1000 件、各ファイルの一致行 3 件、S3 は最大 20 件に制限し、モデルに渡すテキストを切り詰めます。

## テスト

```sh
python3 -m unittest discover -s tests -v
```
