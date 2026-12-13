# コマンド実行

`execute_command(command, args, document_root)` は、コマンドと引数のリストを受け取り、
`document_root` を作業ディレクトリとして実行します。LLM の応答を解析する処理は含みません。
戻り値は `subprocess.CompletedProcess[str]` で、`stdout`、`stderr`、`returncode` を取得できます。
コマンドが非ゼロで終了した場合も結果を返し、起動に失敗した場合は例外を送出します。
`command` は空でない文字列、`args` は文字列のリストである必要があります。
シェルを介さないため、パイプやリダイレクトは自動的に解釈されません。

```python
from impl_01_os_tools.src.libs.tools.command_executor import execute_command

result = execute_command("find", [".", "-name", "hoge.py"], "/path/to/documents")
print(result.stdout, result.stderr, result.returncode)
```

CLI はリポジトリルートで実行します。コマンド名以降をそのまま引数として渡し、
標準出力・標準エラー・終了コードを JSON で出力します。CLI の終了コードもコマンドに従います。

```bash
python -m impl_01_os_tools.src.libs.tools.command_executor \
  --document-root /path/to/documents find . -name hoge.py
```

`document_root` は作業ディレクトリの指定であり、アクセス範囲の制限ではありません。
コマンドの制限や隔離は行わないため、信頼できる検証環境で使用してください。