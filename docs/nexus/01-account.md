---
title: "第 1 章 建立 Nexus 專用執行帳號"
sidebar_position: 1
---

# 第 1 章　建立 Nexus 專用執行帳號

:::info 執行位置
主機 `10.0.0.72`，身分 `root`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/01-account.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 建立執行 Nexus 的專用系統帳號

```bash
id nexus >/dev/null 2>&1 \
  || useradd --system --create-home --home-dir /var/lib/nexus --shell /bin/bash nexus
```

- `id nexus >/dev/null 2>&1 ||`：帳號已存在就略過，重跑不會出錯
- `--system`：建立系統帳號；未指定密碼（帳號鎖定），也未加入任何管理群組
- `--create-home --home-dir /var/lib/nexus`：建立家目錄，放在 /var/lib/nexus
- `--shell /bin/bash`：切換到 nexus 帳號時使用 bash

## 2. 配置 nexus 專用的 subuid/subgid 範圍，供 rootless container 對應 container 內的 UID/GID

```bash
grep -q '^nexus:' /etc/subuid \
  || usermod --add-subuids 165536-231071 --add-subgids 165536-231071 nexus
```

- `grep -q '^nexus:' /etc/subuid ||`：已配置過就略過
- `--add-subuids 165536-231071 --add-subgids 165536-231071`：配置 65536 個從屬 UID 與 GID，與 ops 的 100000-165535 不重疊

## 3. 讓 nexus 的 systemd user 服務在開機後不需登入就啟動

```bash
loginctl enable-linger nexus
```

- `enable-linger nexus`：啟用 linger，開機時就啟動 nexus 的 systemd user manager

## 4. 讓切換到 nexus 帳號後可以直接使用 systemctl --user 與 podman


用 sudo -iu nexus 或 su - nexus 切換帳號時不會建立 PAM 登入工作階段，沒有 XDG_RUNTIME_DIR 時 systemctl --user 與 podman 會出現 Failed to connect to bus: No medium found


```bash
grep -q 'XDG_RUNTIME_DIR' /var/lib/nexus/.bash_profile \
  || printf \
    '\n# systemctl --user 與 podman 需要（sudo -iu / su - 切換帳號時不會自動設定）\nexport XDG_RUNTIME_DIR=/run/user/$(id -u)\n' \
    >> /var/lib/nexus/.bash_profile
tail -n 2 /var/lib/nexus/.bash_profile
```

- `grep -q 'XDG_RUNTIME_DIR' /var/lib/nexus/.bash_profile ||`：已加過就略過，避免重複寫入
- `export XDG_RUNTIME_DIR=/run/user/$(id -u)`：指向 nexus 的 systemd user 執行目錄
- `>> /var/lib/nexus/.bash_profile`：附加到登入設定檔，sudo -iu 與 su - 啟動的登入 shell 都會讀取
- `tail -n 2`：顯示剛加入的註解與 export 兩行

## 5. 確認帳號、群組、subuid/subgid 與 linger 狀態

```bash
id nexus
grep '^nexus:' /etc/subuid /etc/subgid
loginctl show-user nexus -p Linger -p State
```

- `-p Linger -p State`：只顯示 linger 是否啟用與使用者工作階段狀態

## 6. 確認兩種切換帳號的方式都不需手動 export 就能連上 systemd user

```bash
for i in $(seq 1 10); do [ -S /run/user/$(id -u nexus)/bus ] && break; sleep 1; done
sudo -iu nexus bash \
  -c 'echo "sudo -iu: XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR"; systemctl --user is-system-running || true'
su - nexus \
  -c 'echo "su -: XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR"; systemctl --user is-system-running || true'
```

- `for i in $(seq 1 10) ... [ -S /run/user/$(id -u nexus)/bus ]`：linger 啟用後 user manager 會自動啟動，最多等 10 秒讓 bus socket 出現
- `sudo -iu nexus`、`su - nexus`：兩種切換方式各測一次，並印出 XDG_RUNTIME_DIR
- `systemctl --user is-system-running || true`：印出 user manager 狀態；狀態不是 running 時會回傳非 0，`|| true` 讓步驟繼續
