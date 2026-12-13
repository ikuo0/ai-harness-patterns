# overview
開発者のポリシーや開発ポリシーなどの情報を保存する

## AI 開発時の Python 仮想環境

- Python の開発には `/opt/venvs/.venv` を使用できる。
- コマンドごとにシェルが独立する場合は、`/opt/venvs/.venv/bin/python` を直接指定してよい。
- 必要なモジュールが不足している場合、AI の判断でインストールしてよい。
- 仮想環境を他の作業と共有する場合、依存パッケージのバージョンが競合する可能性があるため注意する。

## libs の実装構成

- `libs/<大枠カテゴリ>/<カテゴリ>/` の下に `__init__.py` と `__main__.py` を配置する。
  - 例1: `libs/llm/query/`
  - 例2: `libs/llm/status/`
  - 例3: `libs/harness/harness/` # harness メイン機能は harness/harness とする
  - 例4: `libs/harness/external_access/` # harness が外部アクセスする場合に使うモジュール　とか
  - 例5: `libs/harness/http/`, `libs/harness/curl/` など、状況に応じてある程度具体性を持たせる
- `__init__.py` に他のモジュールから利用できる処理を実装し、`__main__.py` をコマンドライン実行の入口とする。
