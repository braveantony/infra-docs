---
title: "第 7 章 開機自動啟動"
sidebar_position: 7
---

# 第 7 章　開機自動啟動

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/07-service.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 建立啟動 Harbor 的 systemd 服務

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

- `harbor.service`：服務名稱
- `Requires=docker.service`、`After=docker.service network-online.target`：在 Docker 與網路就緒後才啟動
- `Type=oneshot` 與 `RemainAfterExit=yes`：`docker compose up -d` 執行完就結束，服務仍視為啟動中，stop 時才會執行 ExecStop
- `WorkingDirectory=/opt/harbor`：在 Harbor 的 docker-compose.yml 所在目錄執行
- `ExecStart=/usr/bin/docker compose up -d`、`ExecStop=/usr/bin/docker compose down`：啟動與停止所有 Harbor container
- `TimeoutStartSec=600`：啟動最多等 10 分鐘
- `WantedBy=multi-user.target`：enable 後開機自動啟動

## 2. 啟用 Harbor 服務並確認狀態

```bash
systemctl daemon-reload
systemctl enable --now harbor.service
systemctl is-enabled harbor.service
systemctl is-active harbor.service
```

- `daemon-reload`：讓 systemd 讀入新的 unit 檔
- `enable --now`：設定開機啟動並立即啟動
- `is-enabled`、`is-active`：應分別顯示 enabled 與 active
