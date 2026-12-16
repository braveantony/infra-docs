---
title: "第 2 章 安裝 Docker CE"
sidebar_position: 2
---

# 第 2 章　安裝 Docker CE

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/02-docker.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 加入 Docker 官方套件庫

```bash
dnf -y install dnf-plugins-core
dnf config-manager --add-repo https://download.docker.com/linux/rhel/docker-ce.repo
```

- `dnf-plugins-core`：提供 `dnf config-manager` 指令
- `--add-repo https://download.docker.com/linux/rhel/docker-ce.repo`：Docker 官方的 RHEL 套件庫定義

## 2. 安裝 Docker

```bash
dnf -y install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

- `docker-ce`、`docker-ce-cli`：Docker Engine 與 CLI
- `containerd.io`：container 執行期
- `docker-buildx-plugin`：image 建置外掛
- `docker-compose-plugin`：`docker compose` 指令，Harbor 以它管理 container

## 3. 啟動 Docker 並設定開機自動啟動

```bash
systemctl enable --now docker
```

- `enable --now`：設定開機啟動並立即啟動

## 4. 確認 Docker 已安裝

```bash
docker version --format 'Docker Engine {{.Server.Version}}'
docker compose version
```

- `--format 'Docker Engine {{.Server.Version}}'`：只顯示 Engine 版本，也同時確認 daemon 有回應
- `docker compose version`：確認 compose plugin 可用
