# ハーネスループ

`run_harness(prompt, system_prompt, document_root, *, host, model, max_calls,
max_tokens, token_buffer, timeout, think=None)` は Ollama に質問し、`execute_command`
のツール要求に応じてコマンドを実行し、最終回答まで再問い合わせします。
`think` 以外のキーワード引数はすべて必須です。アプリは `create_config` の
設定値を渡せます。`document_root` はコマンドの作業ディレクトリであり、
ファイルアクセスやコマンドの実行範囲を制限するものではありません。

コマンドの起動失敗、非ゼロ終了、不正な引数、未知のツールはエラーとして
記録し、ツール結果としてモデルに返して続行します。複数のツール要求は順に処理します。

戻り値は `metadata`（開始・終了・経過時刻、モデル、呼び出し回数、
累積トークン数と各上限）、`outputs`（入力、応答、ツール結果）、
`messages`（会話履歴）を含む辞書です。時刻・経過時間はミリ秒です。
ファイル保存は行わず、アプリが結果を保存します。
`think` を指定した場合は各問い合わせに反映し、入力記録にも含めます。
ループ中の失敗では `HarnessError` またはその派生例外
`TokenLimitExceeded`、`LoopLimitExceeded` を送出し、例外の `result` に
通常の戻り値と同形式の途中結果を保持します。引数の不正は `ValueError` です。

## 上限

- 設定の既定値は `harness_max_calls=10`、`harness_max_tokens=20000`、
  `harness_token_buffer=2000` です。
- 各応答の `prompt_eval_count` と `eval_count` を累積します。再送した会話履歴の
  入力トークンも各回分を加算します。
- `累積トークン数 + バッファ > 上限` なら `TokenLimitExceeded` です。
  等しい場合は継続します。応答後に超過した場合は最終回答も例外の結果に含みます。
  事前カウントではないため、バッファを設けても超過を完全に防げません。
- 最後の問い合わせでツール要求が返った場合、再問い合わせできないため
  コマンドを実行せず `LoopLimitExceeded` を送出します。

## CLI

```bash
python -m impl_01_os_tools.src.libs.harness.harness \
  --host http://ollama:11434 \
  --document-root <document_root> \
  --input-system-prompt <system_prompt_file>
```

標準入力で質問を渡します。`--model`、`--timeout`、`--max-calls`、
`--max-tokens`、`--token-buffer`、`--think=true`、`--think=false` を指定できます。
従来の `--no-think` も `--think=false` として使用できます。成功時は結果を JSON で
標準出力に表示します。`HarnessError` 時は途中結果を標準出力に、
エラーを標準エラー出力に表示し、終了コード 1 を返します。
