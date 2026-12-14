---
title: "第 4 章 向 Step CA 申請 Harbor 伺服器憑證"
sidebar_position: 4
---

# 第 4 章　向 Step CA 申請 Harbor 伺服器憑證

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/04-first-cert.sh`）。
:::

## 1. 在 CA 主機透過 127.0.0.1 連回 CA 自己，用 provisioner 密碼簽發一次性 token（5 分鐘內有效），直接寫入 0600 檔案，不顯示在畫面上

```bash
sudo -u ops ssh -n 10.0.0.3 'sudo -iu stepca bash -c "XDG_RUNTIME_DIR=/run/user/\$(id -u) podman exec stepca-step-ca step ca token harbor.example.internal --ca-url https://127.0.0.1:9000 --root /home/step/certs/root_ca.crt --san harbor.example.internal --san 10.0.0.71 --provisioner admin --password-file /home/step/secrets/provisioner-password"' | tail -1 | install -m 0600 -o step-renewer -g step-renewer /dev/stdin /etc/harbor/pki/bootstrap.token
```

## 2. 用 token 申請憑證（預設效期 720h），寫入 /etc/harbor/pki/harbor.crt 與 harbor.key

```bash
/usr/local/sbin/step ca certificate harbor.example.internal /pki/harbor.crt /pki/harbor.key --token "$(cat /etc/harbor/pki/bootstrap.token)" --force
```

## 3. 刪除已使用的 token

```bash
rm -f /etc/harbor/pki/bootstrap.token
```

## 4. 私鑰權限只給 step-renewer 讀寫

```bash
chmod 0600 /etc/harbor/pki/harbor.key
ls -l /etc/harbor/pki
```

## 5. 檢查憑證內容：主體、SAN、效期、序號、簽發者

```bash
openssl x509 -in /etc/harbor/pki/harbor.crt -noout -subject -ext subjectAltName -dates -serial -issuer
```
