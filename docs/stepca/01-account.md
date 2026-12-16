---
title: "第 1 章 建立 Step CA 專用執行帳號"
sidebar_position: 1
---

# 第 1 章　建立 Step CA 專用執行帳號

:::info 執行位置
主機 `10.0.0.3`，身分 `root`。本頁指令與 Step CA 驗證時錄影執行的指令檔相同（`stepca/steps/01-account.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 建立 Step CA 專用的系統帳號，與管理帳號分開

```bash
id stepca >/dev/null 2>&1 \
  || useradd --system --create-home --home-dir /var/lib/stepca \
    --shell /bin/bash stepca
```

- `id stepca ... ||`：帳號已存在就略過，可重複執行
- `--system`：建立系統帳號
- `--create-home --home-dir /var/lib/stepca`：建立家目錄，放在 /var/lib/stepca
- `--shell /bin/bash`：登入 shell，切換帳號後可直接操作
- 不給密碼與群組參數：不設密碼（帳號鎖定），不加入任何管理群組

## 2. 配置 stepca 專用的 subuid/subgid 範圍，供 rootless podman 對應 container 內的 UID/GID

```bash
grep -q '^stepca:' /etc/subuid \
  || usermod --add-subuids 165536-231071 --add-subgids 165536-231071 stepca
```

- `grep -q '^stepca:' /etc/subuid ||`：已配置過就略過
- `--add-subuids 165536-231071`、`--add-subgids 165536-231071`：配置 65536 個 UID/GID，與 ops 的 100000-165535 不重疊

## 3. 讓 stepca 的 systemd user 服務在開機後不需登入就啟動

```bash
loginctl enable-linger stepca
```

- `enable-linger`：開機時就為 stepca 啟動 user manager，不必等到登入

## 4. 讓切換到 stepca 帳號後，systemctl --user 與 podman 能連上 systemd user


用 sudo -iu stepca 或 su - stepca 切換帳號時不會建立 PAM 登入工作階段，缺少 XDG_RUNTIME_DIR 會出現 Failed to connect to bus: No medium found


```bash
grep -q 'XDG_RUNTIME_DIR' /var/lib/stepca/.profile \
  || printf '\n# systemctl --user 與 podman 需要（sudo -iu / su - 切換帳號時不會自動設定）\nexport XDG_RUNTIME_DIR=/run/user/$(id -u)\n' \
    >> /var/lib/stepca/.profile
tail -n 2 /var/lib/stepca/.profile
```

- `grep -q 'XDG_RUNTIME_DIR' ... ||`：已加過就略過，不重複寫入
- `/var/lib/stepca/.profile`：登入設定檔，sudo -iu 與 su - 都會讀取
- `export XDG_RUNTIME_DIR=/run/user/$(id -u)`：指向該帳號的 runtime 目錄，systemd user 的 bus 就在這裡
- `tail -n 2`：顯示新增的內容

## 5. 確認帳號、subuid/subgid 與 linger 都已設定完成

```bash
id stepca
grep '^stepca:' /etc/subuid /etc/subgid
loginctl show-user stepca -p Linger -p State
```

- `-p Linger -p State`：只顯示 linger 是否啟用與使用者狀態

## 6. 確認兩種切換帳號方式都不需手動 export 就能使用 systemd user

```bash
for i in $(seq 1 10); do [ -S /run/user/$(id -u stepca)/bus ] && break; sleep 1; done
sudo -iu stepca bash -c \
  'echo "sudo -iu: XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR"; systemctl --user is-system-running || true'
su - stepca -c \
  'echo "su -: XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR"; systemctl --user is-system-running || true'
```

- `for i in $(seq 1 10) ... [ -S /run/user/.../bus ]`：linger 啟用後 user manager 會自動啟動，最多等 10 秒直到 bus socket 出現
- `sudo -iu stepca`、`su - stepca`：兩種切換方式各測一次
- `systemctl --user is-system-running || true`：有回應狀態就代表已連上 systemd user；狀態不是 running 時不中斷腳本
