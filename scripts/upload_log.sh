#!/bin/bash

# エラー時に停止
set -e

# 作業ディレクトリに移動
cd ~/blockchain-project

# 仮想環境を有効化
source .venv/bin/activate

# 環境変数を読み込み
source .mining_log_upload.env

# Pythonスクリプトを実行
python3 ~/blockchain-project/utils/upload_log.py

# 実行結果を記録
echo "Upload completed at $(date)" >> ~/blockchain-project/logs/upload_success.log