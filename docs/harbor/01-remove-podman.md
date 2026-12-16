---
title: "第 1 章 完全移除 Podman"
sidebar_position: 1
---

# 第 1 章　完全移除 Podman

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/01-remove-podman.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 清除 root 與 ops 的 Podman 儲存內容

```bash
podman system reset --force
sudo -u ops podman system reset --force
```

- `podman system reset`：刪除所有 container、image 與 volume
- `--force`：不詢問確認
- `sudo -u ops`：以 ops 身分執行，清除該帳號的 rootless 儲存

## 2. 移除 Podman 與相關套件

```bash
dnf -y remove podman buildah cockpit-podman conmon containers-common containers-common-extra \
  crun netavark aardvark-dns criu criu-libs fuse-overlayfs slirp4netns passt passt-selinux \
  libslirp
```

- `-y`：不詢問確認
- 套件清單：Podman 本體、建置工具、執行期（conmon、crun）、網路（netavark、aardvark-dns、slirp4netns、passt）與儲存（fuse-overlayfs）元件
- 清單刻意不含 container-selinux：docker-ce 需要它

## 3. 刪除殘留的設定與資料目錄

```bash
rm -rf /etc/containers /var/lib/containers /run/containers /home/ops/.local/share/containers \
  /home/ops/.config/containers
```

- `/etc/containers`、`/var/lib/containers`、`/run/containers`：系統層級的設定、資料與執行期目錄
- `/home/ops/.local/share/containers`、`/home/ops/.config/containers`：ops 的 rootless 資料與設定

## 4. 確認已無 Podman 相關套件

```bash
rpm -qa \
  | grep -E 'podman|buildah|conmon|containers-common|netavark|aardvark' \
  || echo "podman packages removed"
```

- `rpm -qa | grep -E '...'`：列出名稱符合的已安裝套件
- `|| echo "podman packages removed"`：沒有符合的套件時印出這行
