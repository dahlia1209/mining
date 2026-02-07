import requests
from typing import Optional, Dict, Any
from models.blockchain import Block

BASE_URL = "https://api.ryu-nakamura.com"
HEADERS = {"accept": "application/json"}

def get_current_block() -> Optional[Block]:
    """現在のブロック情報を取得"""
    url = f"{BASE_URL}/blockchain/block/current"
    try:
        response = requests.get(url, headers=HEADERS)
        if response.status_code == 200:
            return Block(**response.json())
        else:
            print(f"エラー: {response.status_code}")
            return None
    except Exception as e:
        print(f"リクエストエラー: {e}")
        return None

def post_block(block:Block):
    url = f"{BASE_URL}/blockchain/block"
    try:
        response = requests.post(url, headers=HEADERS,json=block.to_post_data())
        if response.status_code == 200:
            return Block(**response.json())
        else:
            print(f"コード: {response.status_code},エラーメッセージ:{response.text}")
            return None
    except Exception as e:
        print(f"リクエストエラー: {e}")
        return None
    

def get_transaction_mempool_list():
    """mempoolのトランザクション一覧を取得"""
    url = f"{BASE_URL}/blockchain/transaction/mempool/list"
    try:
        response = requests.get(url, headers=HEADERS)
        if response.status_code == 200:
            return response.json()
        else:
            print(f"エラー: {response.status_code}")
            return []
    except Exception as e:
        print(f"リクエストエラー: {e}")
        return []

def get_transaction(txid: str):
    """特定のトランザクション情報を取得"""
    url = f"{BASE_URL}/blockchain/transaction"
    try:
        response = requests.get(url, headers=HEADERS, params={"txid": txid})
        if response.status_code == 200:
            return response.json()
        else:
            print(f"エラー: {response.status_code}")
            return None
    except Exception as e:
        print(f"リクエストエラー: {e}")
        return None
