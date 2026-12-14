---
title: "第 2 章 安裝 Docker CE（官方套件庫）"
sidebar_position: 2
---

# 第 2 章　安裝 Docker CE（官方套件庫）

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/02-docker.sh`）。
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
- `containerd.io`：容器執行期
- `docker-buildx-plugin`：映像檔建置外掛
- `docker-compose-plugin`：`docker compose` 指令，Harbor 以它管理容器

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
