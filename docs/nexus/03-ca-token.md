---
title: "第 3 章 從 Step CA 取得 Root CA 指紋與一次性 token"
sidebar_position: 3
---

# 第 3 章　從 Step CA 取得 Root CA 指紋與一次性 token

:::info 執行位置
主機 `10.0.0.71`，身分 `ops`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/03-ca-token.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 取得 Root CA 指紋，交給 Nexus 主機用來確認下載的 Root CA 是真的

```bash
ssh -n 10.0.0.3 \
  'sudo -iu stepca bash -c "XDG_RUNTIME_DIR=/run/user/\$(id -u) podman exec stepca-step-ca step certificate fingerprint /home/step/certs/root_ca.crt"' \
  | tail -1 \
  | ssh 10.0.0.72 \
    'sudo install -m 0644 -o nexus -g nexus /dev/stdin /var/lib/nexus/root_ca.fingerprint'
ssh -n 10.0.0.72 'sudo cat /var/lib/nexus/root_ca.fingerprint'
```

- `ssh -n 10.0.0.3`：在 CA 主機執行；`-n` 不讀取標準輸入
- `sudo -iu stepca bash -c "XDG_RUNTIME_DIR=/run/user/\$(id -u) ..."`：切換到 stepca 帳號並設定 XDG_RUNTIME_DIR，才能操作它的 rootless container
- `podman exec stepca-step-ca step certificate fingerprint /home/step/certs/root_ca.crt`：在 CA container 內計算 Root CA 憑證的指紋（公開資料）
- `tail -1`：只保留最後一行的指紋
- `ssh 10.0.0.72 'sudo install -m 0644 -o nexus -g nexus /dev/stdin /var/lib/nexus/root_ca.fingerprint'`：經管線寫到 Nexus 主機（10.0.0.72）nexus 帳號的家目錄，擁有者 nexus、權限 0644
- `ssh -n 10.0.0.72 'sudo cat ...'`：顯示寫入的指紋確認

## 2. 簽發一次性 token，讓 Nexus 主機自行向 CA 申請伺服器憑證

```bash
ssh -n 10.0.0.3 \
  'sudo -iu stepca bash -c "XDG_RUNTIME_DIR=/run/user/\$(id -u) podman exec stepca-step-ca step ca token nexus.example.internal --ca-url https://127.0.0.1:9000 --root /home/step/certs/root_ca.crt --san nexus.example.internal --san dockerhub.nexus.example.internal --san 10.0.0.72 --provisioner admin --password-file /home/step/secrets/provisioner-password"' \
  | tail -1 \
  | ssh 10.0.0.72 \
    'sudo install -m 0600 -o nexus -g nexus /dev/stdin /var/lib/nexus/bootstrap.token'
```

- `step ca token nexus.example.internal`：簽發主體為 nexus.example.internal 的一次性 token，5 分鐘內有效
- `--ca-url https://127.0.0.1:9000`：在 CA 主機透過 127.0.0.1 連回 CA 自己
- `--root /home/step/certs/root_ca.crt`：連線 CA 時用來驗證伺服器憑證的 Root CA
- `--san nexus.example.internal --san dockerhub.nexus.example.internal --san 10.0.0.72`：token 允許的 SAN：主網域、Docker Hub proxy 的主機名稱與 Nexus 主機 IP
- `--provisioner admin --password-file /home/step/secrets/provisioner-password`：用 admin provisioner 簽發，密碼從檔案讀取，不出現在指令列
- `ssh 10.0.0.72 'sudo install -m 0600 -o nexus -g nexus /dev/stdin /var/lib/nexus/bootstrap.token'`：經管線直接寫入 Nexus 主機，權限 0600 只有 nexus 可讀，不顯示在畫面上

## 3. 確認 token 檔案已就位，不顯示內容

```bash
ssh -n 10.0.0.72 'sudo ls -l /var/lib/nexus/bootstrap.token'
```

- `ls -l`：只看擁有者、權限與大小
