---
title: "第 2 章 安裝 Docker CE（官方套件庫）"
sidebar_position: 2
---

# 第 2 章　安裝 Docker CE（官方套件庫）

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/02-docker.sh`）。
:::

## 1. 加入 Docker 官方 RHEL 套件庫

```bash
dnf -y install dnf-plugins-core
dnf config-manager --add-repo https://download.docker.com/linux/rhel/docker-ce.repo
```

## 2. 安裝 Docker Engine、CLI、containerd 與 compose plugin

```bash
dnf -y install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

## 3. 啟動 Docker 並設定開機自動啟動

```bash
systemctl enable --now docker
```

## 4. 確認版本

```bash
docker version --format 'Docker Engine {{.Server.Version}}'
docker compose version
```
