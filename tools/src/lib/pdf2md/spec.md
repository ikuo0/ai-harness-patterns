
# PDF to Markdown Specification

pymupdf4llm を使用して PDF を解析し、Markdown に変換する仕様です。
１ページ１マークダウンファイルに変換します。

# 使い方
python -m tools.src.lib.pdf2md --input-pdf <input.pdf> --output-dir <output_dir> --prefix <prefix, default="page_"> --suffix <suffix, default=""> --overwrite <overwrite, default=False>

ファイル名は prefix、3 桁以上のページ番号、suffix、`.md` をそのまま連結します。
例えば `prefix="page"`, `suffix="hoge"` なら `page001hoge.md`、
`prefix="page_"`, `suffix="_hoge"` なら `page_001_hoge.md` です。

--overwrite を True にすると、既存のファイルが上書きされます。
省略時または False の場合、対象の Markdown ファイルまたは `index.json` が
既に存在すると処理を開始せずエラーになります。既存の無関係なファイルは削除しません。

事前に `python -m pip install -r tools/src/lib/pdf2md/requirements.txt` を実行してください。
`--overwrite` は単独で指定するか、`--overwrite True` と指定できます。

--output-dir には `index.json` が保存され各ページのマークダウンファイルの情報が記録されます。

```json
{
    "metadata": {
        "input_pdf": "<input.pdf>",
        "output_dir": "<output_dir>",
        "prefix": "<prefix>",
        "suffix": "<suffix>",
        "overwrite": "<overwrite>",
        "start_time": "<start_time unix ms>",
        "end_time": "<end_time unix ms>",
        "elapsed_time": "<elapsed_time unix ms>",
        "pdf_info": {...pdf info... 元ファイル名、ページ数やファイルサイズ、作成日など取れる情報は入れておく}
    },
    "pages": {
        "<page_number>": {
            "file": "<markdown_file>",
            "start_time": "<start_time unix ms>",
            "end_time": "<end_time unix ms>"
        }
    }

}
```

# 実装指示
昔ながらのpythonモジュール方式を使用して実装します。具体的には、`tools/src/lib/pdf2md` 内にモジュールを作成し、`__main__.py` を用意してコマンドラインから実行できるようにします。

__init__.py に関数を実装し、必要ならそれを import して他のソースから利用できるようにします、主処理もここに実装
__main__.py は引数処理、__init__.py の主処理呼び出しだけを実装する、引数の "100"文字列を int(args[1]) のように変換するなど、型変換もここで行う

`index.json` のページ番号は 1 始まり、`file` は出力ディレクトリからの相対ファイル名です。
時刻と経過時間は整数のミリ秒で記録します。PDF の変換に失敗した場合、途中まで
生成されたファイルは残りますが、完了した変換を示す新しい `index.json` は生成しません。

