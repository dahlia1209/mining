from typing import Dict, Optional, Tuple,List,Literal,get_args
from pydantic import BaseModel, Field, field_validator, computed_field, model_validator
import hashlib
from coincurve import PublicKey
from datetime import datetime
import logging
from logging.handlers import RotatingFileHandler


class Base(BaseModel):
    def hash256_hex(self, hex_string: str, is_little: bool = True) -> str:
        data = bytes.fromhex(hex_string)
        hash1 = hashlib.sha256(data).digest()
        hash2 = hashlib.sha256(hash1).digest()
        hash256 = hash2.hex()
        if is_little:
            hash256 = self.hex_to_little_endian(hash256)
        return hash256

    def hex_to_little_endian(self, hex_string: str) -> str:
        return bytes.fromhex(hex_string)[::-1].hex()

    def int_to_hex(self, num: int, byte_size: int, is_little: bool = True) -> str:
        return num.to_bytes(byte_size, byteorder="little" if is_little else "big").hex()

    def hex_to_int(self, hex_string: str, is_little: bool = True) -> int:
        return int.from_bytes(
            bytes.fromhex(hex_string), byteorder="little" if is_little else "big"
        )

    def int_to_compact_size(self, value: int) -> str:
        if value < 0:
            raise ValueError("値は0以上である必要があります")
        if value < 253:
            return self.int_to_hex(value, 1)
        elif value <= 0xFFFF:  # 65535
            return "fd" + self.int_to_hex(value, 2)
        elif value <= 0xFFFFFFFF:  # 4294967295
            return "fe" + self.int_to_hex(value, 4)
        elif value <= 0xFFFFFFFFFFFFFFFF:  # 18446744073709551615
            return "ff" + self.int_to_hex(value, 8)
        else:
            raise ValueError(f"値が大きすぎます.{value}")

    def compact_size_to_int(self, data: str) -> int:
        if len(data) == 0:
            raise ValueError("データが空です")
        # 先頭バイトを取得
        leading_byte = self.hex_to_int(data[:2])
        # 長さとleading byteの組み合わせで検証・デコード
        if len(data) == 2:
            if leading_byte < 0xFD:  # 253未満
                return leading_byte
            else:
                raise ValueError(
                    f"compact sizeの形式が不正です。2桁の場合は0xFD未満である必要があります: {data}"
                )

        elif len(data) == 6:
            if leading_byte != 0xFD:
                raise ValueError(
                    f"compact sizeの形式が不正です。6桁の場合は先頭が0xFDである必要があります: {data}"
                )
            return self.hex_to_int(data[2:])

        elif len(data) == 10:
            if leading_byte != 0xFE:
                raise ValueError(
                    f"compact sizeの形式が不正です。10桁の場合は先頭が0xFEである必要があります: {data}"
                )
            return self.hex_to_int(data[2:])

        elif len(data) == 18:
            if leading_byte != 0xFF:
                raise ValueError(
                    f"compact sizeの形式が不正です。18桁の場合は先頭が0xFFである必要があります: {data}"
                )
            return self.hex_to_int(data[2:])

        else:
            raise ValueError(
                f"compact sizeの桁数は2,6,10,18桁である必要があります。実際: {len(data)}桁, データ: {data}"
            )
            

        

def setup_file_logging():
    logger = logging.getLogger('blockchain_miner')
    logger.setLevel(logging.INFO)
    
    # ファイルハンドラー（最大10MB、5世代保持）
    file_handler = RotatingFileHandler(
        '/home/ubuntu/blockchain-project/logs/mining.log',
        maxBytes=10*1024*1024,  # 10MB
        backupCount=5
    )
    file_format = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(file_format)
    
    # コンソールハンドラー
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(file_format)
    
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    
    return logger