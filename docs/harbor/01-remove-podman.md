---
title: "第 1 章 完全移除 Podman"
sidebar_position: 1
---

# 第 1 章　完全移除 Podman

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/01-remove-podman.sh`）。
:::

## 1. 清除 root 與 ops 的 Podman 儲存內容（容器、映像檔、volume）

```bash
podman system reset --force
sudo -u ops podman system reset --force
```

## 2. 移除 Podman 與相關套件（保留 docker-ce 需要的 container-selinux）

```bash
dnf -y remove podman buildah cockpit-podman conmon containers-common containers-common-extra crun netavark aardvark-dns criu criu-libs fuse-overlayfs slirp4netns passt passt-selinux libslirp
```

## 3. 刪除殘留的設定與資料目錄

```bash
rm -rf /etc/containers /var/lib/containers /run/containers /home/ops/.local/share/containers /home/ops/.config/containers
```

## 4. 確認已無 Podman 相關套件

```bash
rpm -qa | grep -E 'podman|buildah|conmon|containers-common|netavark|aardvark' || echo "podman packages removed"
```
