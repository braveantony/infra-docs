---
title: "第 8 章 憑證自動續簽（systemd timer + step ca renew）"
sidebar_position: 8
---

# 第 8 章　憑證自動續簽（systemd timer + step ca renew）

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/08-auto-renew.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 建立換證後讓 Harbor 套用新憑證的 hook

```bash
cat > /usr/local/sbin/harbor-cert-reload <<'SH'
#!/bin/bash
set -euo pipefail
install -m 0600 -o 10000 -g 10000 /etc/harbor/pki/harbor.crt /var/lib/harbor/secret/cert/server.crt
install -m 0600 -o 10000 -g 10000 /etc/harbor/pki/harbor.key /var/lib/harbor/secret/cert/server.key
docker exec nginx nginx -s reload
logger -t harbor-cert-reload "reloaded $(openssl x509 -in /etc/harbor/pki/harbor.crt -noout -serial -enddate | tr '\n' ' ')"
SH
chmod 0755 /usr/local/sbin/harbor-cert-reload
```

- `/usr/local/sbin/harbor-cert-reload`：hook 路徑，名稱對應下一步的 `%i-cert-reload`
- `set -euo pipefail`：任何一步失敗就中止
- `install -m 0600 -o 10000 -g 10000 ... /var/lib/harbor/secret/cert/`：把新憑證與私鑰複製到 Harbor 的憑證目錄，擁有者為 Harbor 容器的 UID 10000
- `docker exec nginx nginx -s reload`：讓 nginx 重新載入憑證，不中斷連線
- `logger -t harbor-cert-reload`：把新憑證的序號與到期時間寫入 journal

## 2. 建立憑證續簽服務

```bash
cat > /etc/systemd/system/cert-renewer@.service <<'UNIT'
[Unit]
Description=Certificate renewer for %I
Requires=docker.service
After=docker.service network-online.target
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
Type=oneshot
ExecCondition=/usr/local/sbin/step certificate needs-renewal /pki/%i.crt
ExecStart=/usr/local/sbin/step ca renew --force /pki/%i.crt /pki/%i.key
ExecStartPost=/usr/local/sbin/%i-cert-reload
UNIT
```

- `cert-renewer@.service`：範本服務，`@` 後的實例名稱（例如 harbor）代入 `%i`
- `Requires=docker.service`：step 包裝指令在 Docker 容器中執行
- `StartLimitIntervalSec=0`：不限制啟動頻率，計時器頻繁觸發也不會被 systemd 擋下
- `ExecCondition=... step certificate needs-renewal /pki/%i.crt`：效期剩不到 1/3 才續簽，否則略過且不算失敗
- `ExecStart=... step ca renew --force /pki/%i.crt /pki/%i.key`：用現有憑證向 CA 續簽，`--force` 直接覆寫檔案
- `ExecStartPost=/usr/local/sbin/%i-cert-reload`：續簽成功後執行上一步的 hook

## 3. 建立定期檢查憑證的計時器

```bash
cat > /etc/systemd/system/cert-renewer@.timer <<'UNIT'
[Unit]
Description=Timer for certificate renewal of %I

[Timer]
OnBootSec=1min
OnCalendar=*:1/5
RandomizedDelaySec=30
Persistent=true

[Install]
WantedBy=timers.target
UNIT
```

- `cert-renewer@.timer`：範本計時器，觸發同名實例的 cert-renewer@.service
- `OnBootSec=1min`：開機 1 分鐘後檢查一次
- `OnCalendar=*:1/5`：每小時第 1 分起每 5 分鐘檢查一次
- `RandomizedDelaySec=30`：隨機延後最多 30 秒
- `Persistent=true`：關機期間錯過的排程，開機後補跑

## 4. 啟用 Harbor 憑證的續簽計時器

```bash
systemctl daemon-reload
systemctl enable --now cert-renewer@harbor.timer
systemctl list-timers cert-renewer@harbor.timer --no-pager
```

- `cert-renewer@harbor.timer`：實例名稱 harbor，對應 /pki/harbor.crt 與 harbor-cert-reload
- `list-timers`：顯示下次觸發時間

## 5. 手動跑一次續簽服務，確認判斷正確


憑證還很新，ExecCondition 判定不需續簽而略過。


```bash
T=$(date '+%F %T')
systemctl start cert-renewer@harbor.service
journalctl -u cert-renewer@harbor.service --since "$T" --no-pager
#    -`T=$(date '+%F %T')` 與 `--since "$T"`：只顯示這次執行的紀錄
```
