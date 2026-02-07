from pydantic import BaseModel, Field, field_validator, computed_field, model_validator
from typing import List, Optional, Literal, Dict, Any
from utils.blockchain import (
    Base
)


class Block(Base):
    hash: str = Field(..., min_length=64, max_length=64)
    height: Optional[int] = Field(None, ge=0, le=2**16 - 1)
    version: int = Field(..., ge=0, le=2**32 - 1)
    previous_hash: str = Field(..., min_length=64, max_length=64)
    merkle_root: str = Field(..., min_length=64, max_length=64)
    timestamp: int = Field(..., ge=0)
    bits: str = Field(..., min_length=8, max_length=8)
    nonce: int = Field(..., ge=0, le=2**32 - 1)
    transaction_count: Optional[int] = Field(None)
    transactions: List["Transaction"] = Field(..., min_length=1)

    @model_validator(mode="after")
    def validate_hash(self):
        raw = self.get_raw_data()
        cal_hash = self.hash256_hex(raw)
        if self.hash != cal_hash:
            raise ValueError(
                f"hashが正しくないです。与えられたhash:{self.hash},計算されたhash:{cal_hash},計算元hash:{raw}"
            )
        return self

    @model_validator(mode="after")
    def validate_merkle_root(self):
        txids = [t.txid for t in self.transactions]
        cal_merkle_root = self.get_merkle_root(txids)
        if self.merkle_root != cal_merkle_root:
            txids_str = " ".join(txids)
            raise ValueError(
                f"merkle_rootが正しくないです。"
                f"与えられたmerkle_root:{self.merkle_root}, "
                f"計算されたmerkle_root:{cal_merkle_root}, "
                f"計算元merkle_root:{txids_str}"
            )
        return self

    @model_validator(mode="after")
    def validate_bits(self):
        target = self.bits_to_target()
        hash_int = int(self.hash, 16)
        target_int = int(target, 16)

        if hash_int > target_int:
            raise ValueError(
                f"与えられたhashはtargetより高いです。"
                f"与えられたhash: {self.hash}, target: {target}"
            )
        return self

    @model_validator(mode="after")
    def update_optional_field(self):
        self.transaction_count = len(self.transactions)

        for t in self.transactions:
            t.block_height = self.height
            t.block_hash = self.hash

            for i, vin in enumerate(t.vin):
                vin.spent_block_hash = self.hash

            for i, out in enumerate(t.outputs):
                out.block_hash = self.hash

        return self

    def get_raw_data(self) -> str:
        version_hex = self.int_to_hex(self.version, 4)
        previous_hash_le = self.hex_to_little_endian(self.previous_hash)
        merkle_root_le = self.hex_to_little_endian(self.merkle_root)
        bits_le = self.hex_to_little_endian(self.bits)
        nonce_hex = self.int_to_hex(self.nonce, 4)
        time_hex = self.int_to_hex(self.timestamp, 4)

        return (
            version_hex
            + previous_hash_le
            + merkle_root_le
            + time_hex
            + bits_le
            + nonce_hex
        )

    def get_merkle_root(self, txids: list[str]) -> str:
        # 終了条件: ハッシュが1つになったら返す
        if len(txids) == 1:
            return txids[0]

        # 結果を格納する配列
        result = []

        # ペアに分割して処理
        for i in range(0, len(txids), 2):
            one = self.hex_to_little_endian(txids[i])
            if i + 1 < len(txids):
                two = self.hex_to_little_endian(txids[i + 1])
                concat = one + two
            else:
                # ペアがない場合は自分自身と結合
                concat = one + one

            # 結合したデータをハッシュして結果に追加
            result.append(self.hash256_hex(concat))

        # 再帰: 結果に対して同じ処理を繰り返す
        return self.get_merkle_root(result)



    def bits_to_target(self) -> str:
        bits_num = int(self.bits, 16)
        exponent = bits_num >> 24
        mantissa = bits_num & 0x00FFFFFF

        if exponent <= 3:
            target = mantissa >> (8 * (3 - exponent))
        else:
            target = mantissa << (8 * (exponent - 3))

        return format(target, "064x")
    
    def to_post_data(self):
        return self.model_dump(include={
            "hash":True,"version":True,"previous_hash":True,"merkle_root":True,"timestamp":True,"bits":True,"nonce":True,
            "transactions": {
                "__all__": {  
                    "txid": True,
                    "version": True,
                    "locktime":True,
                    "vin":{
                        "__all__":{
                            "utxo_txid":True,
                            "utxo_vout":True,
                            "sequence":True,
                            "script_sig_hex":True
                        }
                    },
                    "outputs":{
                        "__all__":{
                            "value":True,
                            "script_pubkey_hex":True
                        }
                    }
                }
    }})


class Transaction(Base):
    txid: str = Field(..., min_length=64, max_length=64)
    block_height: Optional[int] = Field(None, ge=0, le=2**16 - 1)
    block_hash: Optional[str] = Field(None, min_length=64, max_length=64)
    wtxid: Optional[str] = None
    version: int = Field(..., ge=1, le=2**32 - 1)
    size: Optional[int] = None
    weight: Optional[int] = None
    locktime: int = Field(..., ge=0, le=2**32 - 1)
    vin: List["TransactionVin"] = Field(default_factory=list)
    outputs: List["TransactionOutput"] = Field(default_factory=list)

    @model_validator(mode="after")
    def update_optional_field(self):
        for i, vin in enumerate(self.vin):
            vin.spent_txid = self.txid
            vin.n = i

        for i, out in enumerate(self.outputs):
            out.txid = self.txid
            out.n = i

        return self

    @model_validator(mode="after")
    def validate_hash(self):
        raw = self.get_raw_data()
        cal_hash = self.hash256_hex(raw)
        if self.txid != cal_hash:
            raise ValueError(
                f"txidが正しくないです。与えられたhash:{self.txid},計算されたhash:{cal_hash},計算元hash:{raw}"
            )
        return self

    def get_raw_data(self):
        version_le = self.int_to_hex(self.version, 4)
        vin_count = self.int_to_compact_size(len(self.vin))
        vin_raw_data = "".join([vin.get_raw_data() for vin in self.vin])
        vout_count = self.int_to_compact_size(len(self.outputs))
        vout_raw_data = "".join([vout.get_raw_data() for vout in self.outputs])
        locktime_le = self.int_to_hex(self.locktime, 4)

        # 全てを連結
        return (
            version_le
            + vin_count
            + vin_raw_data
            + vout_count
            + vout_raw_data
            + locktime_le
        )


    def is_coinbase(self):
        return self.vin[0].is_coinbase()

    def get_hash_raw_message(self, target_index: int, sighash: int = 0x01):
        version_le = self.int_to_hex(self.version, 4)
        vin_count = self.int_to_compact_size(len(self.vin))
        input_raw = "".join(
            [
                vin.get_unsigned_data(target_index == i)
                for (i, vin) in enumerate(self.vin)
            ]
        )
        vout_count = self.int_to_compact_size(len(self.outputs))
        vout_raw_data = "".join([vout.get_raw_data() for vout in self.outputs])
        locktime_le = self.int_to_hex(self.locktime, 4)
        sighash_hex = self.int_to_hex(sighash, 4)

        return (
            version_le
            + vin_count
            + input_raw
            + vout_count
            + vout_raw_data
            + locktime_le
            + sighash_hex
        )
        
ScriptType = Literal[
    "P2PK",
    "P2PKH",
    "P2MS",
    "P2SH",
    "OP_RETURN",
    "P2WPKH",
    "P2WSH",
    "P2TR",
    "CUSTOM",
    "COINBASE",
]


class TransactionVin(Base):
    utxo_block_hash: Optional[str] = Field(None, min_length=64, max_length=64)
    utxo_txid: str = Field(..., min_length=64, max_length=64)
    utxo_vout: int = Field(..., ge=0, le=2**32 - 1)
    utxo_script_pubkey: Optional[str] = None
    sequence: int = Field(..., ge=0, le=2**32 - 1)
    script_sig_asm: Optional[str] = None
    script_sig_hex: Optional[str] = None
    script_type: Optional[ScriptType] = None
    spent_block_hash: Optional[str] = Field(None, min_length=64, max_length=64)
    spent_txid: Optional[str] = Field(None, min_length=64, max_length=64)
    spent_witness: Optional[str] = None
    n: Optional[int] = None

    def is_coinbase(self):
        return self.utxo_txid == "0" * 64 and self.utxo_vout == 0xFFFFFFFF

    def get_raw_data(self) -> str:
        utxo_txid_le = self.hex_to_little_endian(self.utxo_txid)
        utxo_vout_le = self.int_to_hex(self.utxo_vout, 4)
        script_size = self.int_to_compact_size(len(self.script_sig_hex) // 2)
        sequence_le = self.int_to_hex(self.sequence, 4)

        # 全てを連結
        return (
            utxo_txid_le
            + utxo_vout_le
            + script_size
            + self.script_sig_hex
            + sequence_le
        )


    def get_unsigned_data(self, is_target: bool = True):
        if is_target and self.utxo_script_pubkey is None :
            raise ValueError(f"署名検証のためにutxo_script_pubkeyをセットしてください,txid:{self.spent_txid},vin_n:{self.n}")
        utxo_txid_le = self.hex_to_little_endian(self.utxo_txid)
        utxo_vout_le = self.int_to_hex(self.utxo_vout, 4)
        script_size = self.int_to_compact_size(len(self.utxo_script_pubkey) // 2) if is_target else "00"
        script_pubkey = self.utxo_script_pubkey if is_target else ""
        sequence_le = self.int_to_hex(self.sequence, 4)
        # 全てを連結
        return utxo_txid_le + utxo_vout_le + script_size + script_pubkey + sequence_le
    
class TransactionOutput(Base):
    value: int = Field(
        ..., ge=1, le=2**64 - 1, description="サトシ単位: 1 BTC = 100,000,000 satoshi"
    )
    script_pubkey_asm: Optional[str] = None
    script_pubkey_hex: Optional[str] = None
    script_type: Optional[ScriptType] = None
    block_hash: Optional[str] = Field(None, min_length=64, max_length=64)
    txid: Optional[str] = Field(None, min_length=64, max_length=64)
    n: Optional[int] = None


    def get_raw_data(self) -> str:
        value_hex = self.int_to_hex(self.value, 8)
        script_size = self.int_to_compact_size(len(self.script_pubkey_hex) // 2)

        # 全てを連結
        return value_hex + script_size + self.script_pubkey_hex
    
