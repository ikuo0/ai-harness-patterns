# Linux コマンドで MQTT 仕様書を調べる AI ハーネス

[ハーネス本体](src/main.py) は、ローカル LLM が資料を探し、検索結果を読んで次のコマンドを決める過程を観察するためのサンプルです。たとえば、AI は `find` でページの一覧を取得し、`grep` で候補を絞り、`cat` や `sed` で前後の説明を確認できます。どのコマンドをどの順番で使うかは AI が決めます。

本プログラムを実行する際の手順
1. Docker Desktop を起動し、WSL 連携を有効にしておく
2. Ollama コンテナーを起動して状態を確認する
3. 必要に応じてモデルを取得する
4. Ollama の動作確認をする
5. 本書のサンプルコマンドを実行する


## コードの流れ

1. `main()` が固定の調査指示（`SYSTEM_PROMPT`）と標準入力から読んだ質問を会話履歴に入れます。
2. `ai_query()` が会話履歴と、コマンドを実行できる `shell` ツールの定義を Ollama に送ります。
3. AI が `tool_calls` で実行を依頼すると、`run_shell()` が `resources/extracted/ibm/mqtt_v3.1ja` を作業ディレクトリにしてコマンドを実行します。AI の応答と実行結果（終了コード、標準出力、標準エラー）を履歴に加えて、手順 2 に戻ります。
4. 実行依頼がなくなると、最後の回答を標準出力に表示して終了します。

### Landlock によるアクセス制限

Linux x86_64 / aarch64 で Landlock ABI 1 以上と glibc の `/usr/bin/ldd` が必要です。コンテナーの場合はホストカーネルとコンテナーの両方で Landlock のシステムコールが使える必要があります。

[ランチャー](src/landlock_shell.py) はコマンドごとに子プロセスで制限を設定します。資料ディレクトリには読み取りと一覧取得を許可し、外部ではシェル、指定コマンド、依存ライブラリに読み取りと実行を許可します。設定に失敗した場合はシェルを起動しません。

> **注意** Landlock だけではファイル名や属性の取得、通信、CPU 消費などを制限できません。ABI 3 未満では truncate による切り詰めも保護対象外です。機密情報のない隔離環境で使用し、資料は読み取り専用でマウントしてください。

## 開発環境の起動と操作
Windows 11 をホストにして、VS Code の Dev Container で開発する構成です。Docker コマンドは **WSL のターミナル**で、`docker-compose.yaml` があるリポジトリルートから実行します。以下は作業の段階ごとに必要な行だけ実行してください。

```bash
# 1. 起動 — Docker Desktop の WSL 連携を事前に有効にしておく
# Windows 版の Docker Desktop CLI が使える場合は WSL から起動できる
# 使えない場合は Windows のスタートメニューから起動する
docker.exe desktop start
# 又は、Windowsキー押して Docker と入力、Docker Desktop を起動する

# 以降のコマンドは WSL コンソールを起動して実行する

# Ollama コンテナーを起動して状態を確認する
docker compose up -d ollama
docker compose ps

# 2. モデル取得 — 初回またはモデルを更新するときに実行する
docker compose exec ollama ollama pull qwen3:8b
docker compose exec ollama ollama list

# 3. 実験 — VS Code でこのリポジトリを Dev Container で開く
# 下の質問例はコンテナー内の /workspace で実行する
# ここから先の Docker 操作は WSL のターミナルに戻って行う

# 4. KV キャッシュのクリア — 実験の合間に必要な場合のみ実行する
# この構成では OLLAMA_KEEP_ALIVE=0 のため、通常は応答後にモデルが自動で解放される
docker compose exec ollama ollama ps
# qwen3:8b が残っている場合はモデルをアンロードし、メモリ上の KV キャッシュを破棄する
docker compose exec ollama ollama stop qwen3:8b
docker compose exec ollama ollama ps

# 5. 終了 — 作業を保存し、Dev Container を閉じてから実行する
# app と ollama のコンテナーを停止・削除する。取得済みモデルはボリュームに残る
docker compose down
# 任意 — 他のプロジェクトも停止してよい場合のみ Docker Desktop 自体を終了する
# CLI が使えない場合は Windows の通知領域から Quit Docker Desktop を選ぶ
docker.exe desktop stop
```

## 実行例

Ollama に `qwen3:8b` を用意し、開発コンテナー内のリポジトリルートから実行します。第 1 引数は Ollama の接続先 URL です。質問は標準入力から読み取るので、パイプのほかに `< prompt.txt` も使えます。手入力の場合は改行後に Ctrl+D で入力を終えます。

以下の質問では、調べ方を AI に任せています。標準エラーに表示される実行コマンドを追うと、AI が何を手がかりに資料を絞り込むかがわかります。同じ質問でも、選ぶコマンドや実行順は変わることがあります。

### 1. 第 3 章の各節が始まるページを知る

```bash
echo '第 3 章の各 MQTT コマンドの説明は、どのファイルから始まりますか？ 節番号、コマンド名、本文の開始ファイル名を表にしてください。' | python3 impl_01_os_tools/src/main.py http://ollama:11434
```

### 2. QoS ごとの配送手順を比較する

```bash
echo 'QoS 0、1、2 でメッセージを 1 件届けるとき、送信側と受信側はそれぞれ何をどの順番で送りますか？ 各手順に根拠のファイル名を添えてください。' | python3 impl_01_os_tools/src/main.py http://ollama:11434
```

### 3. 通信が途絶えたときの動作を追う

```bash
echo '送るデータがないとき、クライアントとサーバーはどうやって接続が生きているか確認しますか？ キープアライブを 60 秒にした場合と 0 秒にした場合の違いを、参照ファイルとともに教えてください。' | python3 impl_01_os_tools/src/main.py http://ollama:11434
```

### 4. 購読の開始と解除を対比する

```bash
echo '複数のトピックをまとめて購読するときと購読を解除するときで、要求と応答のペイロードはどう違いますか？ メッセージ名と出典ファイルを含む比較表にしてください。' | python3 impl_01_os_tools/src/main.py http://ollama:11434
```

### 5. メッセージ識別子の扱いを調べる

```bash
echo 'QoS 2 でメッセージを送るとき、どの応答で元の PUBLISH と同じメッセージ識別子を使いますか？ その識別子を別のメッセージに再利用できるタイミングも、根拠のファイル名とともに教えてください。' | python3 impl_01_os_tools/src/main.py http://ollama:11434
```
