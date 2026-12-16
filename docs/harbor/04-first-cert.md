---
title: "第 4 章 向 Step CA 申請 Harbor 伺服器憑證"
sidebar_position: 4
---

# 第 4 章　向 Step CA 申請 Harbor 伺服器憑證

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/04-first-cert.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 在 CA 主機簽發申請憑證用的一次性 token

```bash
sudo -u ops ssh -n 10.0.0.3 \
  'sudo -iu stepca bash -c "XDG_RUNTIME_DIR=/run/user/\$(id -u) podman exec stepca-step-ca step ca token harbor.example.internal --ca-url https://127.0.0.1:9000 --root /home/step/certs/root_ca.crt --san harbor.example.internal --san 10.0.0.71 --provisioner admin --password-file /home/step/secrets/provisioner-password"' \
  | tail -1 \
  | install -m 0600 -o step-renewer -g step-renewer /dev/stdin /etc/harbor/pki/bootstrap.token
```

- `sudo -u ops ssh -n 10.0.0.3 'sudo -iu stepca ...'`：經 SSH 在 CA 主機以 stepca 帳號執行；`-n` 不讀取 stdin
- `step ca token harbor.example.internal`：簽發主體為 harbor.example.internal 的一次性 token，5 分鐘內有效
- `--ca-url https://127.0.0.1:9000`：在 CA 主機透過 127.0.0.1 連回 CA 自己
- `--root /home/step/certs/root_ca.crt`：驗證 CA 連線用的 Root CA
- `--san harbor.example.internal --san 10.0.0.71`：憑證的 SAN，主機名稱與 IP
- `--provisioner admin --password-file /home/step/secrets/provisioner-password`：用 provisioner admin 與其密碼檔簽發
- `tail -1`：只取最後一行（token）
- `install -m 0600 -o step-renewer -g step-renewer /dev/stdin /etc/harbor/pki/bootstrap.token`：直接寫入只有 step-renewer 可讀寫的檔案，不顯示在畫面上

## 2. 申請 Harbor 的 TLS 伺服器憑證

```bash
/usr/local/sbin/step ca certificate harbor.example.internal /pki/harbor.crt /pki/harbor.key \
  --token "$(cat /etc/harbor/pki/bootstrap.token)" --force
```

- `ca certificate harbor.example.internal`：申請主體為 harbor.example.internal 的憑證，預設效期 720h
- `/pki/harbor.crt /pki/harbor.key`：container 內路徑，對應主機的 /etc/harbor/pki/harbor.crt 與 harbor.key
- `--token "$(cat /etc/harbor/pki/bootstrap.token)"`：用上一步的一次性 token 證明身分
- `--force`：檔案已存在時直接覆寫

## 3. 刪除已使用的 token

```bash
rm -f /etc/harbor/pki/bootstrap.token
```

## 4. 限制私鑰權限

```bash
chmod 0600 /etc/harbor/pki/harbor.key
ls -l /etc/harbor/pki
```

- `chmod 0600`：私鑰只給擁有者 step-renewer 讀寫

## 5. 確認憑證內容正確

```bash
openssl x509 -in /etc/harbor/pki/harbor.crt -noout -subject -ext subjectAltName -dates -serial \
  -issuer
```

- `-noout`：不輸出憑證本身
- `-subject -ext subjectAltName -dates -serial -issuer`：顯示主體、SAN、效期、序號與簽發者
