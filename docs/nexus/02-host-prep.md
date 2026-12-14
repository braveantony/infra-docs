---
title: "第 2 章 主機前置：443 埠權限、防火牆與 podlet"
sidebar_position: 2
---

# 第 2 章　主機前置：443 埠權限、防火牆與 podlet

:::info 執行位置
主機 `10.0.0.72`，身分 `root`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/02-host-prep.sh`）。
:::

## 1. 讓非特權程序可以綁定 443 以上的埠（持久化到 /etc/sysctl.d 並立即生效）；rootless 容器才能發佈主機的 443 埠

```bash
printf '# Nexus 對外 HTTPS 使用 443，rootless 容器需要此設定\nnet.ipv4.ip_unprivileged_port_start = 443\n' > /etc/sysctl.d/90-unprivileged-port.conf
sysctl --system >/dev/null
sysctl net.ipv4.ip_unprivileged_port_start
```

## 2. firewalld 開放 https 服務（永久規則並立即生效）。rootless 容器的埠一樣會經過 firewalld INPUT 規則，所以必須開放

```bash
firewall-cmd --permanent --add-service=https
firewall-cmd --reload
firewall-cmd --list-services
```

## 3. 下載固定版本的 podlet v0.3.2，核對 SHA-256 與發佈頁公布的值相同才安裝

```bash
D=$(mktemp -d)
curl -fsSL -o "$D/podlet.tar.xz" https://github.com/containers/podlet/releases/download/v0.3.2/podlet-x86_64-unknown-linux-gnu.tar.xz
echo "d28975df717ce20374a6dc4176670ce6faf8dcb3ab4af761a39fdd2f863d03f6  $D/podlet.tar.xz" | sha256sum -c -
tar -xJf "$D/podlet.tar.xz" -C "$D" --strip-components=1 podlet-x86_64-unknown-linux-gnu/podlet
install -m 0755 "$D/podlet" /usr/local/bin/podlet
rm -rf "$D"
```

## 4. 確認 podlet 版本

```bash
podlet --version
```
