---
title: "第 1 章 建立 Step CA 專用執行帳號"
sidebar_position: 1
---

# 第 1 章　建立 Step CA 專用執行帳號

:::info 執行位置
主機 `10.0.0.3`，身分 `root`。本頁指令與 Step CA 驗證時錄影執行的指令檔相同（`stepca/steps/01-account.sh`）。
:::

## 1. 建立系統帳號 stepca，家目錄放在 /var/lib/stepca，不設密碼（帳號鎖定），不加入任何管理群組

```bash
id stepca >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/stepca --shell /bin/bash stepca
```

## 2. 配置 stepca 專用的 subuid/subgid 範圍（與 ops 的 100000-165535 不重疊）

```bash
grep -q '^stepca:' /etc/subuid || usermod --add-subuids 165536-231071 --add-subgids 165536-231071 stepca
```

## 3. 啟用 linger，讓 stepca 的 systemd user 服務在開機後不需登入就啟動

```bash
loginctl enable-linger stepca
```

## 4. 登入設定檔加入 XDG_RUNTIME_DIR：用 sudo -iu stepca 或 su - stepca 切換帳號時不會建立 PAM 登入工作階段，沒有這個變數 systemctl --user 與 podman 會出現 Failed to connect to bus: No medium found

```bash
grep -q 'XDG_RUNTIME_DIR' /var/lib/stepca/.profile || printf '\n# systemctl --user 與 podman 需要（sudo -iu / su - 切換帳號時不會自動設定）\nexport XDG_RUNTIME_DIR=/run/user/$(id -u)\n' >> /var/lib/stepca/.profile
tail -n 2 /var/lib/stepca/.profile
```

## 5. 確認帳號、群組、subuid/subgid 與 linger 狀態

```bash
id stepca
grep '^stepca:' /etc/subuid /etc/subgid
loginctl show-user stepca -p Linger -p State
```

## 6. 以 sudo -iu 與 su - 兩種方式切換帳號，確認不需手動 export 即可連上 systemd user（linger 啟用後 user manager 會自動啟動，最多等 10 秒）

```bash
for i in $(seq 1 10); do [ -S /run/user/$(id -u stepca)/bus ] && break; sleep 1; done
sudo -iu stepca bash -c 'echo "sudo -iu: XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR"; systemctl --user is-system-running || true'
su - stepca -c 'echo "su -: XDG_RUNTIME_DIR=$XDG_RUNTIME_DIR"; systemctl --user is-system-running || true'
```
