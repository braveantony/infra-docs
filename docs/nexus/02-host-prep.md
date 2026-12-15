---
title: "第 2 章 主機前置：443 埠權限、防火牆與 podlet"
sidebar_position: 2
---

# 第 2 章　主機前置：443 埠權限、防火牆與 podlet

:::info 執行位置
主機 `10.0.0.72`，身分 `root`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/02-host-prep.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 允許 rootless 容器發佈主機的 443 埠

```bash
printf '# Nexus 對外 HTTPS 使用 443，rootless 容器需要此設定\nnet.ipv4.ip_unprivileged_port_start = 443\n' \
  > /etc/sysctl.d/90-unprivileged-port.conf
sysctl --system >/dev/null
sysctl net.ipv4.ip_unprivileged_port_start
```

- `net.ipv4.ip_unprivileged_port_start = 443`：非特權程序可綁定的最小埠號改為 443，443 以上的埠都可綁定
- `/etc/sysctl.d/90-unprivileged-port.conf`：寫成設定檔，重開機後仍生效
- `sysctl --system`：立即載入所有 sysctl 設定檔
- `sysctl net.ipv4.ip_unprivileged_port_start`：顯示目前值確認

## 2. 防火牆開放 HTTPS，讓外部連得到 Nexus


rootless 容器的埠一樣會經過 firewalld INPUT 規則，所以必須開放


```bash
firewall-cmd --permanent --add-service=https
firewall-cmd --reload
firewall-cmd --list-services
```

- `--permanent --add-service=https`：寫入永久規則，開放 https 服務（443/tcp）
- `--reload`：載入永久規則，立即生效
- `--list-services`：列出目前開放的服務確認

## 3. 安裝 podlet（把 Pod YAML 轉成 Quadlet 單元的工具），並確認下載的檔案沒有被竄改

```bash
D=$(mktemp -d)
curl -fsSL -o "$D/podlet.tar.xz" \
  https://github.com/containers/podlet/releases/download/v0.3.2/podlet-x86_64-unknown-linux-gnu.tar.xz
echo "d28975df717ce20374a6dc4176670ce6faf8dcb3ab4af761a39fdd2f863d03f6  $D/podlet.tar.xz" \
  | sha256sum -c -
tar -xJf "$D/podlet.tar.xz" -C "$D" --strip-components=1 podlet-x86_64-unknown-linux-gnu/podlet
install -m 0755 "$D/podlet" /usr/local/bin/podlet
rm -rf "$D"
```

- `D=$(mktemp -d)`：暫存目錄，最後以 `rm -rf "$D"` 刪除
- `curl -fsSL -o ... /v0.3.2/podlet-x86_64-unknown-linux-gnu.tar.xz`：下載固定版本 v0.3.2；`-f` 遇到 HTTP 錯誤時回傳失敗
- `sha256sum -c -`：核對 SHA-256 必須與發佈頁公布的值相同才安裝
- `tar -xJf ... --strip-components=1 podlet-x86_64-unknown-linux-gnu/podlet`：只解出 podlet 執行檔，並去掉外層目錄
- `install -m 0755 ... /usr/local/bin/podlet`：安裝到 PATH 內，權限 0755

## 4. 確認 podlet 版本

```bash
podlet --version
```
