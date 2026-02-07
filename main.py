from models.blockchain import Block
from services.blockchain import get_current_block,post_block,get_transaction_mempool_list,get_transaction
import requests
import json
from models.blockchain import Block,Transaction,TransactionVin,TransactionOutput
from utils.blockchain import setup_file_logging,Base
from typing import Optional
import time
import psutil
import os

logger = setup_file_logging()

def mining_block(current_block: Optional[Block]) -> Optional[Block]:
    utility=Base()
    
    # プロセス情報を取得
    process = psutil.Process(os.getpid())
    
    # 1. 新しいブロックの高さを計算
    new_height = current_block.height + 1 if current_block is not None else 0
    height_hex = utility.int_to_hex(new_height, 3)
    
    # 2. Coinbase TransactionのInput（Vin）を作成
    extra_nonce = 0
    extra_nonce_hex = "00000000"
    genesis_data="4c5f"+"49206761766520796f7520686f70652e20596f75206d6179206e6f7420756e6465727374616e64206974206e6f772c2062757420736f6d6564617920796f752077696c6c20737572656c7920636f6d6520746f20756e6465727374616e642e"
    coinbase_vin = TransactionVin(
        utxo_txid="0" * 64,
        utxo_vout=0xffffffff,
        sequence=0xffffffff,
        script_sig_hex=(("03" + height_hex + "04" + extra_nonce_hex + genesis_data)
                    if new_height == 0
                    else ("03" + height_hex + "04" + extra_nonce_hex))
    )
    
    # 3. Coinbase TransactionのOutput（報酬）を作成
    coinbase_output = TransactionOutput(
        value=5000000000,
        script_pubkey_hex="76a914" + "b058645b33e0dfeaf2b5541361a309fad2c3ad66" + "88ac"
    )
    
    # 4. Coinbase Transactionを作成
    coinbase_transaction = Transaction.model_construct(
        txid="0" * 64,
        version=1,
        locktime=0,
        vin=[coinbase_vin],
        outputs=[coinbase_output]
    )
    
    # 5. Coinbase TransactionのtxidをRAWデータから計算
    coinbase_raw_data = coinbase_transaction.get_raw_data()
    coinbase_transaction.txid = coinbase_transaction.hash256_hex(coinbase_raw_data)
    
    # mempoolのトランザクション一覧取得
    mempool_trans_list = get_transaction_mempool_list()

    #トランザクションそれぞれの詳細情報取得
    mempool_transactions = []
    for txid in [tran["txid"] for tran in mempool_trans_list]:
        tx_data = get_transaction(txid)
        if tx_data:
            vins = [TransactionVin(
                utxo_txid=vin["utxo_txid"],
                utxo_vout=vin["utxo_vout"],
                sequence=vin["sequence"],
                script_sig_hex=vin["script_sig_hex"]
            ) for vin in tx_data["vin"] ]
            outputs = [TransactionOutput(
                value=output["value"],
                script_pubkey_hex=output["script_pubkey_hex"]
            ) for output in tx_data["outputs"]]
            
            mempool_transactions.append(Transaction.model_construct(
                txid=tx_data["txid"],
                version=tx_data["version"],
                locktime=tx_data["locktime"],
                vin=vins,
                outputs=outputs
            ))


    #mempoolトランザクションの構築
    all_transactions = [coinbase_transaction] + mempool_transactions
    
    # 6. 新しいBlockを作成
    new_block = Block.model_construct(
        version=1,
        height=new_height,
        previous_hash=current_block.hash if current_block is not None else "0"*64,
        timestamp=int(time.time()),
        bits="1d00ffff",
        nonce=0,
        transactions=all_transactions, #mempoolトランザクションを追加
        merkle_root=coinbase_transaction.txid, #仮のmerklerootを設定
        hash="0" * 64
    )
    
    # merkle_rootの計算
    txids = [tx.txid for tx in all_transactions]
    new_block.merkle_root = new_block.get_merkle_root(txids)

    # 7. ブロックのハッシュを計算
    new_block.hash = new_block.hash256_hex(new_block.get_raw_data())

    # ブロックデータのサンプル出力
    print(f"\n{'='*70}")
    print(f"ブロックデータ (マイニング前)")
    print(f"{'='*70}")
    print(f"Height:         {new_block.height}")
    print(f"Version:        {new_block.version}")
    print(f"Previous Hash:  {new_block.previous_hash}")
    print(f"Merkle Root:    {new_block.merkle_root}")
    print(f"Timestamp:      {new_block.timestamp}")
    print(f"Bits:           {new_block.bits}")
    print(f"Nonce:          {new_block.nonce}")
    print(f"Hash:           {new_block.hash}")
    print(f"Transactions:   {len(new_block.transactions)}")
    print(f"  - Coinbase:   {new_block.transactions[0].txid}")
    for i, tx in enumerate(new_block.transactions[1:], 1):
        print(f"  - TX {i}:       {tx.txid}")
    print(f"{'='*70}\n")

    # 8. マイニング（Proof of Work）
    logger.info(f"Mining started - Block Height: {new_block.height}, Target: {new_block.bits}")
    
    # CPU使用率の初期測定
    psutil.cpu_percent(interval=None)
    
    max_nonce = 0xFFFFFFFF
    max_extra_nonce = 0xFFFFFFFF
    start_time = time.time()
    last_log_time = start_time
    log_interval = 10.0  # 10秒ごとにsyslogに記録
    
    while extra_nonce < max_extra_nonce:
        while new_block.nonce < max_nonce:  
            try:
                new_block.validate_bits()
                
                # マイニング成功
                elapsed_time = time.time() - start_time
                total_attempts = (extra_nonce * (max_nonce + 1)) + new_block.nonce
                hash_rate = total_attempts / elapsed_time if elapsed_time > 0 else 0
                cpu_percent = psutil.cpu_percent(interval=None)
                mem_info = process.memory_info()
                mem_mb = mem_info.rss / 1024 / 1024
                
                logger.info(f"Mining SUCCESS - Block: {new_block.height}, "
                        f"ExtraNonce: {extra_nonce}, Nonce: {new_block.nonce}, "
                        f"Time: {elapsed_time:.2f}s, Rate: {hash_rate:.0f} H/s, "
                        f"CPU: {cpu_percent:.1f}%, Mem: {mem_mb:.1f}MB")
                logger.info(f"Block Hash: {new_block.hash}")
                
                # コンソールにも詳細表示
                print(f"\n{'='*70}")
                print(f"✓ マイニング成功!")
                print(f"{'='*70}")
                print(f"ExtraNonce:     {extra_nonce}")
                print(f"Nonce:          {new_block.nonce:,}")
                print(f"Hash:           {new_block.hash}")
                print(f"所要時間:       {elapsed_time:.2f}秒")
                print(f"平均速度:       {hash_rate:,.2f} H/s")
                print(f"CPU使用率:      {cpu_percent:.1f}%")
                print(f"メモリ使用量:   {mem_mb:.1f} MB")
                print(f"{'='*70}\n")
                return new_block
                
            except Exception:
                # 進捗をmininglogに記録
                current_time = time.time()
                if (current_time - last_log_time) >= log_interval:
                    elapsed = current_time - start_time
                    total_attempts = (extra_nonce * (max_nonce + 1)) + new_block.nonce
                    hash_rate = total_attempts / elapsed if elapsed > 0 else 0
                    progress = (new_block.nonce / max_nonce) * 100
                    cpu_percent = psutil.cpu_percent(interval=None)
                    mem_info = process.memory_info()
                    mem_mb = mem_info.rss / 1024 / 1024
                    
                    logger.info(f"Mining progress - Block: {new_block.height}, "
                            f"ExtraNonce: {extra_nonce}, Nonce: {new_block.nonce} ({progress:.1f}%), "
                            f"Rate: {hash_rate:.0f} H/s, CPU: {cpu_percent:.1f}%")
                    
                    # コンソールにも表示
                    print(f"ExtraNonce: {extra_nonce} | "
                        f"Nonce: {new_block.nonce:>10,} / {max_nonce:,} ({progress:>5.1f}%) | "
                        f"Rate: {hash_rate:>8,.0f} H/s | CPU: {cpu_percent:>5.1f}% | "
                        f"Mem: {mem_mb:>6.1f}MB | Time: {elapsed:>6.1f}s")
                    
                    last_log_time = current_time
                
                # nonceをインクリメント
                new_block.nonce += 1
                new_block.hash = new_block.hash256_hex(new_block.get_raw_data())
        
        # nonceが最大値に達した場合、extra_nonceをインクリメント
        if extra_nonce >= max_extra_nonce:
            break
            
        extra_nonce += 1
        extra_nonce_hex = new_block.int_to_hex(extra_nonce, 4)
        
        logger.info(f"ExtraNonce incremented to {extra_nonce}")
        
        # Coinbase Transactionを再作成
        coinbase_vin = TransactionVin(
            utxo_txid="0" * 64,
            utxo_vout=0xffffffff,
            sequence=0xffffffff,
            script_sig_hex=("03" + height_hex + "04" + extra_nonce_hex)
        )
        
        coinbase_transaction = Transaction.model_construct(
            txid="0" * 64,
            version=1,
            locktime=0,
            vin=[coinbase_vin],
            outputs=[coinbase_output]
        )
        
        # 新しいtxidを計算
        coinbase_raw_data = coinbase_transaction.get_raw_data()
        coinbase_transaction.txid = coinbase_transaction.hash256_hex(coinbase_raw_data)

        # ブロックを更新
        all_transactions = [coinbase_transaction] + mempool_transactions
        new_block.transactions = all_transactions
        txids = [tx.txid for tx in all_transactions]
        new_block.merkle_root = new_block.get_merkle_root(txids)
        new_block.nonce = 0
        new_block.hash = new_block.hash256_hex(new_block.get_raw_data())

    # すべてのnonce値を使い切った場合
    elapsed_time = time.time() - start_time
    logger.warning(f"Mining FAILED - Block: {new_block.height}, "
                f"All nonce values exhausted (ExtraNonce: {extra_nonce}, Nonce: {new_block.nonce}), "
                f"Time: {elapsed_time:.2f}s")
    print(f"\n✗ マイニング失敗: すべてのnonce値を使い切りました")
    return None
        

if __name__ == '__main__':
    current_block = get_current_block()
    current_height=current_block.height if current_block is not None else 0
    
    max_height = 100
    while current_height <= max_height:
        new_mined_block = mining_block(current_block)
        
        if new_mined_block is None:
            logger.error("Mining failed, stopping.")
            break
            
        post_block(new_mined_block)
        current_block = get_current_block()
        current_height=current_block.height
        
        logger.info(f"Block {current_block.height} mined and posted successfully")