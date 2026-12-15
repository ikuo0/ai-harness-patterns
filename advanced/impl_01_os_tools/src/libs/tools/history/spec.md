# 履歴管理

LLM に依存しない、ファイル単位の履歴保存モジュールです。指定フォルダは履歴専用とします。

## 仕様

- `generate_history_id(root, category, history_id=None, created_at_ms=None)` で履歴を作成します。
  ID の指定がなければ `{category}_{UNIXTIME ms}_{uuid4}` を生成します。
  指定・生成した ID が既に存在する場合は `FileExistsError` になります。
  アプリ側で ID を再発行できます。
- カテゴリと作成日時は ID に依存せずメタデータに保存します。日時は Unix ミリ秒で、
  省略時は現在時刻です。
- `save_history(root, history_id, filename, content)` で UTF-8 文字列またはバイト列を保存します。
  履歴は事前に作成し、既存ファイルの上書きはできません。１履歴に複数ファイルを保存できます。
- `get_history(root, history_id=None, category=None, start_time=None, end_time=None)` で
  メタデータとファイル名の一覧を取得します。期間は Unix ミリ秒で両端を含みます。
  `read_history_file(root, history_id, filename)` で内容をバイト列として取得します。
- `delete_history(root, history_id)` で１履歴をフォルダごと削除します。
- `cleanup_history(root, retention_days=7, max_files=100)` で古い履歴を削除します。
  設定の既定値は `definitions/config_template.py` の `history_retention_days` と
  `history_max_files` です。保存時にも同じ条件で削除処理を行います。

## 削除条件

- 作成日時から 7 日以上経過した履歴を削除し、その後もファイル数が上限を超える場合は
  古い履歴フォルダから丸ごと削除します。
- ファイル数にはメタデータと指定フォルダ内の全ファイルを含みます。直下の通常ファイルも
  更新日時に基づいて削除されるため、**履歴以外のファイルを置かないでください**。
  メタデータのないサブフォルダは削除しませんが、中のファイルは数に含みます。
- 保存中の履歴はその保存に伴う削除から保護します。削除失敗や上限超過はログとエラーで
  通知し、ほかの削除候補は処理します。保存後の削除でエラーが発生した場合、
  保存したファイルは残ります。次回も削除処理を試みます。
- `retention_days` と `max_files` は 0 以上の整数です。メタデータを含めて数えるため、
  例えば１履歴のメタデータと保存ファイル１個で２ファイルです。

## コマンドライン

リポジトリルートで実行します。

```bash
# ID の発行・予約。--id を省略すると自動生成
python -m impl_01_os_tools.src.libs.tools.history generate <root> <category> --id <history_id>

# 同じ履歴に複数回保存できる。content は UTF-8 の文字列
python -m impl_01_os_tools.src.libs.tools.history save <root> <history_id> <filename> <content>

# 一覧取得とファイル内容の取得
python -m impl_01_os_tools.src.libs.tools.history get <root> --category <category>
python -m impl_01_os_tools.src.libs.tools.history get <root> --id <history_id> --file <filename>

# 指定履歴の削除、または保存期限・ファイル数に基づく削除
python -m impl_01_os_tools.src.libs.tools.history delete <root> <history_id>
python -m impl_01_os_tools.src.libs.tools.history cleanup <root> --retention-days 7 --max-files 100
```

`generate` の `--created-at-ms`、`get` の `--start-time` と `--end-time` は Unix ミリ秒です。
`save` でも `--retention-days` と `--max-files` を指定できます。
