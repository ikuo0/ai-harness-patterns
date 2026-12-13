# overview
開発者のポリシーや開発ポリシーなどの情報を保存する

## AI 開発時の Python 仮想環境

- Python の開発には `/opt/venvs/.venv` を使用できる。
- コマンドごとにシェルが独立する場合は、`/opt/venvs/.venv/bin/python` を直接指定してよい。
- 必要なモジュールが不足している場合、AI の判断でインストールしてよい。
- 仮想環境を他の作業と共有する場合、依存パッケージのバージョンが競合する可能性があるため注意する。

## AI の作業用ファイル

- 指示やポリシーへの対応のために作成するスクリプト、テストなどは `.agent` 以下に置く。
- 既存の方針は [coding.md](coding.md) とこのファイルを確認する。

## libs の実装構成

- `libs/<大枠カテゴリ>/<カテゴリ>/` の下に `__init__.py` と `__main__.py` を配置する。
  - 例1: `libs/llm/query/`
  - 例2: `libs/llm/status/`
  - 例3: `libs/harness/harness/` # harness メイン機能は harness/harness とする
  - 例4: `libs/harness/external_access/` # harness が外部アクセスする場合に使うモジュール　とか
  - 例5: `libs/harness/http/`, `libs/harness/curl/` など、状況に応じてある程度具体性を持たせる
- `__init__.py` に他のモジュールから利用できる処理を実装し、`__main__.py` をコマンドライン実行の入口とする。

## impl_01_os_tools の設定と責務

- 既定値は `libs/definitions/config_template.py` にまとめ、アプリの引数などで上書きした
  設定を `create_config()` で作る。アプリ内では生成後の設定を固定値として扱う。
- 環境変数の読み取りはアプリ側で行う。Ollama 接続先はアプリから LLM ライブラリに明示的に渡し、
  ライブラリ側で独自の接続先の既定値や環境変数を使わない。
- ハーネスは問い合わせとツール実行のループを担当し、履歴の保存はアプリが担当する。
  ハーネスのエラーには通常の戻り値と同形式の途中結果を含める。
  詳細は[ハーネス仕様](../impl_01_os_tools/src/libs/harness/harness/spec.md)を参照する。
- 履歴管理は LLM に依存しない汎用ファイル保存とする。アプリが履歴 ID を発行する場合は
  `{category}_{UNIXTIME ms}_{uuid4}` 形式とし、指定された ID を履歴管理側で使用する。
  詳細は[履歴管理仕様](../impl_01_os_tools/src/libs/tools/history/spec.md)を参照する。

## サンプルの安全性について

- `impl_01_os_tools` は最小限のサンプルとするため、現段階ではコマンドの制限や隔離などの
  セキュリティ対策を実装しない方針。公開時には想定されるインシデント例と対策を挙げる。
- `document_root` は作業ディレクトリの指定であり、アクセス範囲の制限ではない。
  安全な隔離が実装されているとみなさず、信頼できる検証環境で扱う。
