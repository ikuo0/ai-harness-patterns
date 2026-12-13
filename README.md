# ai-harness-patterns

ローカル LLM とクラウド AI を利用したハーネスの実装パターンを、最小構成で扱うプロジェクトです。

## 開発環境

Docker Compose と VS Code の Dev Containers 拡張機能を使い、このフォルダーをコンテナーで開きます。参照元と同様に Ollama には GPU を割り当てるため、Docker から利用可能な NVIDIA GPU と NVIDIA Container Toolkit が必要です。GPU を使わない場合は `docker-compose.yaml` の `gpus: all` を削除してください。

Python の仮想環境用に、コンテナー内の `/opt/venvs` に Docker ボリュームを用意しています。仮想環境は必要に応じて次のコマンドで作成・有効化できます。

```sh
python -m venv /opt/venvs/.venv
source /opt/venvs/.venv/bin/activate
```

仮想環境はワークスペース外のボリュームに保存されるため、コンテナーを再作成しても保持されます。

開発コンテナー内から Ollama へは `http://ollama:11434` でアクセスできます。モデルは自動でダウンロードされないため、ホストから例えば次のように取得します。

```sh
docker compose exec ollama ollama pull <モデル名>
```

取得したモデルは Docker ボリューム `ollama_data` に保存されます。クラウド AI の API キーが必要な場合は、利用するコンテナー内の環境変数に安全に設定し、リポジトリには保存しないでください。

## 環境準備
作成者の環境は Windows11、WSL,VSCode+devcontainer という構成です
各自環境差などあるため、venv を activate するまでの手順を自動化していません。
次のコマンドで仮想環境を作成し、有効化しますが、環境に合わせて適宜変更してください。

```bash
python -m venv /opt/venvs/.venv
source /opt/venvs/.venv/bin/activate
```
