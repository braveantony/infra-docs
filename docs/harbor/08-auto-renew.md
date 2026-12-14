---
title: "第 8 章 憑證自動續簽（systemd timer + step ca renew）"
sidebar_position: 8
---

# 第 8 章　憑證自動續簽（systemd timer + step ca renew）

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/08-auto-renew.sh`）。
:::

## 1. 建立換證後的 hook：把新憑證複製到 Harbor 的憑證目錄，並讓 nginx 重新載入（不中斷連線）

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

## 2. 建立續簽服務 cert-renewer@.service：效期剩不到 1/3 才續簽（ExecCondition），續簽成功後執行 hook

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

## 3. 建立計時器 cert-renewer@.timer：每 5 分鐘檢查一次，開機 1 分鐘後也檢查一次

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

## 4. 啟用 Harbor 憑證的續簽計時器

```bash
systemctl daemon-reload
systemctl enable --now cert-renewer@harbor.timer
systemctl list-timers cert-renewer@harbor.timer --no-pager
```

## 5. 手動跑一次續簽服務：憑證還很新，ExecCondition 判定不需續簽而略過

```bash
T=$(date '+%F %T')
systemctl start cert-renewer@harbor.service
journalctl -u cert-renewer@harbor.service --since "$T" --no-pager
```
