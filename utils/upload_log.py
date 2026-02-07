import os
import shutil
from typing import Optional
from datetime import datetime
from azure.storage.blob import BlobServiceClient, ContentSettings
from pathlib import Path
import logging
from logging.handlers import RotatingFileHandler
import json


class BLOBConnectionManager:
    _instance: Optional['BLOBConnectionManager'] = None
    client: Optional['BlobServiceClient'] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            connection_string = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
            if not connection_string:
                raise ValueError("AZURE_STORAGE_CONNECTION_STRING environment variable is not set")
            cls.client = BlobServiceClient.from_connection_string(connection_string)
        return cls._instance


def upload_mining_log_append(
    log_file_path: str = "/home/ubuntu/blockchain-project/logs/mining.log",
    container_name: Optional[str] = None,
    blob_name: Optional[str] = None,
    use_copy: bool = True,
    track_position: bool = True  # 前回アップロード位置を記録
) -> bool:
    """
    マイニングログをAppend Blobとして追記アップロード
    
    Args:
        log_file_path: アップロードするログファイルのパス
        container_name: Azureのコンテナ名
        blob_name: Blob名
        use_copy: 一時コピーを作成してアップロード
        track_position: 前回アップロード位置を記録（差分のみアップロード）
    
    Returns:
        bool: アップロード成功時True
    """
    temp_file = None
    position_file = None
    
    try:
        log_path = Path(log_file_path).expanduser()
        
        if not log_path.exists():
            logging.error(f"ログファイルが見つかりません: {log_path}")
            return False
        
        # 前回アップロード位置を記録するファイル
        if track_position:
            position_file = log_path.parent / f".{log_path.name}.position"
            last_position = 0
            last_timestamp = None  
            if position_file.exists():
                try:
                    with open(position_file, 'r') as f:
                        data = json.load(f)
                        last_position = data.get('last_position', 0)
                        last_timestamp = data.get('last_timestamp') 
                except json.JSONDecodeError as e:
                    logging.warning(f"JSONの解析に失敗: {e}")
                    last_position = 0
                    last_timestamp = None  
                except Exception as e:
                    logging.warning(f"位置ファイルの読み込みに失敗: {e}")
                    last_position = 0
                    last_timestamp = None  
        else:
            last_position = 0
            last_timestamp = None  # ← 追加
        
        # ファイルロック回避のため一時コピーを作成
        if use_copy:
            temp_file = log_path.with_suffix('.tmp')
            shutil.copy2(log_path, temp_file)
            upload_path = temp_file
        else:
            upload_path = log_path
        
        # 差分データを読み込み
        file_size = upload_path.stat().st_size
        current_mtime = int(upload_path.stat().st_mtime)

        if file_size < last_position:
            if last_timestamp is None or current_mtime > last_timestamp:
                logging.info("ログローテーションを検知しました。最初から読み込みます")
                last_position = 0
            else:
                logging.warning("ファイルサイズが縮小していますが、タイムスタンプが古いため処理をスキップします")
                return True
        elif file_size == last_position:
            logging.info("新しいログデータがありません")
            return True

        with open(upload_path, 'rb') as file:
            file.seek(last_position)
            new_content = file.read()
            
        # ファイルサイズチェック
        max_append_size = 4 * 1024 * 1024  # 4MB per append operation
        new_data_size=len(new_content)
        if new_data_size > max_append_size:
            logging.warning(f"1回の追記サイズが大きいです: {new_data_size:,} bytes (上限: {max_append_size:,} bytes)")
        
        # BlobConnectionManagerのインスタンスを取得
        manager = BLOBConnectionManager()
        
        # コンテナ名とBlob名の設定
        container = container_name or os.getenv("AZURE_BLOB_CONTAINER_NAME", "mining-logs")
        blob = blob_name or os.getenv("AZURE_BLOB_NAME", "mining-logs/mining.log")
        
        # Append Blob クライアントを取得
        blob_client = manager.client.get_blob_client(
            container=container,
            blob=blob
        )
        
        # Append Blobが存在しない場合は作成
        try:
            blob_client.get_blob_properties()
            logging.info(f"既存のAppend Blobに追記: {container}/{blob}")
        except Exception:
            logging.info(f"新規Append Blobを作成: {container}/{blob}")
            blob_client.create_append_blob(
                content_settings=ContentSettings(content_type='text/plain')
            )
        
        # データを追記
        logging.info(f"追記開始: {new_data_size:,} bytes (位置: {last_position} -> {file_size})")
        blob_client.append_block(new_content)
        
        # 位置を記録
        if track_position and position_file:
            try:
                mtime = int(log_path.stat().st_mtime)
                with open(position_file, 'w') as f:
                    data = {
                        'last_position': file_size,
                        'last_timestamp': mtime
                    }
                    json.dump(data, f, indent=4)
            except Exception as e:
                logging.error(f"位置ファイルの保存に失敗: {e}")
        
        logging.info(f"追記完了: {new_data_size:,} bytes")
        logging.info(f"タイムスタンプ: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        
        return True
        
    except Exception as e:
        logging.error(f"アップロードエラー: {type(e).__name__}: {e}")
        return False
        
    finally:
        if temp_file and temp_file.exists():
            try:
                temp_file.unlink()
            except Exception as e:
                logging.warning(f"一時ファイルの削除に失敗: {e}")


def setup_upload_logging():
    """アップロードスクリプト用のロギング設定"""
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    
    # 既存のハンドラーをクリア
    logger.handlers.clear()
    
    # ログディレクトリを作成
    log_dir = Path('/home/ubuntu/blockchain-project/logs')
    log_dir.mkdir(parents=True, exist_ok=True)
    
    # ログフォーマット
    log_format = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    
    # ファイルハンドラー（ローテーション対応）
    # 最大5MB、5世代保持
    file_handler = RotatingFileHandler(
        log_dir / 'upload.log',
        maxBytes=5*1024*1024,  # 5MB
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setFormatter(log_format)
    file_handler.setLevel(logging.INFO)
    
    # コンソールハンドラー
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(log_format)
    console_handler.setLevel(logging.INFO)
    
    # ハンドラーを追加
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)


if __name__ == '__main__':
    setup_upload_logging()
    
    # 環境変数の確認
    required_env_vars = ["AZURE_STORAGE_CONNECTION_STRING"]
    missing_vars = [var for var in required_env_vars if not os.getenv(var)]
    
    if missing_vars:
        logging.error("以下の環境変数が設定されていません:")
        for var in missing_vars:
            logging.error(f"  - {var}")
        exit(1)
    
    log_file = "/home/ubuntu/blockchain-project/logs/mining.log"
    
    logging.info("=== Append Blob モードで実行 ===")
    success = upload_mining_log_append(log_file, track_position=True)
    
    exit(0 if success else 1)