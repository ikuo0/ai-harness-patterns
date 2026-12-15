# 独自関数で MQTT の購読設定を確認する AI ハーネス

「`finance` を配信したら、`finance/#` と `finance/+` のどちらで受け取れるか」をローカル LLM に質問できます。

[impl_01_os_tools](../impl_01_os_tools/) では AI が Linux コマンドで仕様書を調べました。今回は仕様書のルールを [main.py](src/main.py) の `match_topic()` に実装しました。AI は質問から引数を取り出し、判定結果を説明します。同じ入力には毎回同じ判定を返せるので、購読設定の確認を繰り返す用途に向いています。

## 実行方法

リポジトリルートで Ollama を起動し、初回はモデルを取得します。

```bash
docker compose up -d ollama
docker compose exec ollama ollama pull qwen3:8b
```

## 関数呼び出しの流れ

1. `ai_query()` が質問と `MATCH_TOOL` に定義した関数名、説明、引数の型を Ollama に送ります。
2. AI が `tool_calls` で呼び出しを依頼します。標準エラー出力で関数名と引数を確認できます。
3. `run_tool()` が関数名を確認し、`match_topic()` を実行します。シェルやサブプロセスは使いません。
4. 判定結果を会話履歴に追加し、AI が最終回答を返すまで繰り返します。

判定の根拠は MQTT V3.1 付録 A の [42 ページ](../resources/extracted/ibm/mqtt_v3.1ja/page_042.md) と [43 ページ](../resources/extracted/ibm/mqtt_v3.1ja/page_043.md) です。対象はワイルドカードの照合と基本的な入力チェックです。実際のブローカーへの接続や配信確認は行いません。

## 実行例

開発コンテナー内のリポジトリルートから、各コマンドを個別に実行できます。Python の標準ライブラリだけを使います。質問は標準入力から読み取り、第 1 引数で Ollama の接続先を指定します。

標準エラー出力に表示される関数名、引数、判定結果を AI の最終回答と見比べてください。以下の期待値は `match_topic()` の判定です。AI が選ぶ引数や説明は実行ごとに変わることがあります。

### 1. 親トピックに対する `#` と `+` の違いを確かめる

```bash
echo '購読フィルター finance/# と finance/+ はそれぞれ配信トピック finance に一致しますか？' | python3 impl_02_custom_functions/src/main.py http://ollama:11434
```

| 購読フィルター | 配信トピック | 判定 | 理由 |
|---|---|---|---|
| `finance/#` | `finance` | 一致 | `#` は残りがゼロ階層でも一致する |
| `finance/+` | `finance` | 不一致 | `+` に対応する階層がない |

### 2. 部屋ごとの温度だけを購読する

```bash
echo '購読フィルター home/+/temp で、home/kitchen/temp、home/bedroom/temp、home/kitchen/humidity のどれを受け取れますか？ 各トピックの判定を表にしてください。' | python3 impl_02_custom_functions/src/main.py http://ollama:11434
```

最初の 2 件は一致します。3 件目は末尾が `humidity` なので不一致です。

### 3. 階層が増えたときの結果を比較する

```bash
echo '配信トピック factory/line1/motor/temp に対して、購読フィルター factory/+/temp と factory/# をそれぞれ判定してください。' | python3 impl_02_custom_functions/src/main.py http://ollama:11434
```

`factory/+/temp` は `+` ひとつで `line1/motor` の 2 階層を扱えないため不一致です。`factory/#` は一致します。

### 4. 大文字と小文字、先頭のスラッシュを変えてみる

```bash
echo '購読フィルター office/+ で、office/temp、Office/temp、/office/temp をそれぞれ受け取れますか？ 表記の違いに注目して説明してください。' | python3 impl_02_custom_functions/src/main.py http://ollama:11434
```

`office/temp` だけが一致します。大文字と小文字は区別され、先頭に `/` があると空の階層が 1 つ増えます。

### 5. 無効なフィルターと不一致を区別する

```bash
echo '配信トピックが home/kitchen/temp のとき、home/#/temp と home/+/humidity の判定と理由を教えてください。' | python3 impl_02_custom_functions/src/main.py http://ollama:11434
```

`home/#/temp` は `#` が末尾にないため入力エラーです。`home/+/humidity` は有効ですが、末尾が `temp` と異なるため不一致です。
