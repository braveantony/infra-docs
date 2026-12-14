---
title: "第 1 章 建立 Nexus 專用執行帳號"
sidebar_position: 1
---

# 第 1 章　建立 Nexus 專用執行帳號

:::info 執行位置
主機 `10.0.0.72`，身分 `root`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/01-account.sh`）。
:::

## 1. 建立系統帳號 nexus，家目錄放在 /var/lib/nexus，不設密碼（帳號鎖定），不加入任何管理群組

```bash
id nexus >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/nexus --shell /bin/bash nexus
```

## 2. 配置 nexus 專用的 subuid/subgid 範圍（與 ops 的 100000-165535 不重疊）

```bash
grep -q '^nexus:' /etc/subuid || usermod --add-subuids 165536-231071 --add-subgids 165536-231071 nexus
```

## 3. 啟用 linger，讓 nexus 的 systemd user 服務在開機後不需登入就啟動

```bash
loginctl enable-linger nexus
```

## 4. 登入設定檔加入 XDG_RUNTIME_DIR：用 sudo -iu nexus 或 su - nexus 切換帳號時不會建立 PAM 登入工作階段，沒有這個變數 systemctl --user 與 podman 會出現 Failed to connect to bus: No medium found

```bash
grep -q 'XDG_RUNTIME_DIR' /var/lib/nexus/.bash_profile || printf '\n# systemctl --user 與 podman 需要（sudo -iu / su - 切換帳號時不會自動設定）\nexport XDG_RUNTIME_DIR=/run/user/$(id -u)\n' >> /var/lib/nexus/.bash_profile
tail -n 2 /var/lib/nexus/.bash_profile
```

## 5. 確認帳號、群組、subuid/subgid 與 linger 狀態

```bash
id nexus
grep '^nexus:' /etc/subuid /etc/subgid
loginctl show-user nexus -p Linger -p State
```

## 6. 以 sudo -iu 與 su - 兩種方式切換帳號，確認不需手動 export 即可連上 systemd user（linger 啟用後 user manager 會自動啟動，最多等 10 秒）

```bash
for i in $(seq 1 10); do [ -S /run/user/$(id -u nexus)/bus ] && break; sleep 1; done
sudo -iu nexus bash -c 'echo "sudo -iu: XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR"; systemctl --user is-system-running || true'
su - nexus -c 'echo "su -: XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR"; systemctl --user is-system-running || true'
```
