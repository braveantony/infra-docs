---
title: "第 7 章 開機自動啟動"
sidebar_position: 7
---

# 第 7 章　開機自動啟動

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/07-service.sh`）。
:::

## 1. 建立 systemd 服務 harbor.service，在 Docker 啟動後執行 docker compose up -d

```bash
cat > /etc/systemd/system/harbor.service <<'UNIT'
[Unit]
Description=Harbor container registry
Requires=docker.service
After=docker.service network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/opt/harbor
ExecStart=/usr/bin/docker compose up -d
ExecStop=/usr/bin/docker compose down
TimeoutStartSec=600

[Install]
WantedBy=multi-user.target
UNIT
```

## 2. 啟用並啟動 harbor.service（開機自動啟動）

```bash
systemctl daemon-reload
systemctl enable --now harbor.service
systemctl is-enabled harbor.service
systemctl is-active harbor.service
```
