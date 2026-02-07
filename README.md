## マイニング実行
```sh
source .venv/bin/activate
python3 main.py
```

## ファイルアップロード
```sh
source .venv/bin/activate
source .mining_log_upload.env
python3 ~/blockchain-project/utils/upload_log.py
```
## cron
```sh
crontab -e
crontab -l

```


```sh
screen -S mining
python3 main.py 
# Ctrl + A, D でバックグランド実行
screen -ls
screen -r mining # セッションに再接続
exit # セッションを完全に終了（セッション内で）
```

```sh
# ログファイルを表示
cat ~/blockchain-project/mining.log

# リアルタイム監視
tail -f ~/blockchain-project/mining.log

# 最新100行
tail -n 100 ~/blockchain-project/mining.log
```