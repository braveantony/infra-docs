---
title: "第 3 章 從 Step CA 取得 Root CA 指紋與一次性 token"
sidebar_position: 3
---

# 第 3 章　從 Step CA 取得 Root CA 指紋與一次性 token

:::info 執行位置
主機 `10.0.0.71`，身分 `ops`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/03-ca-token.sh`）。
:::

## 1. 在 CA 主機（10.0.0.3）取得 Root CA 指紋（公開資料），寫到 Nexus 主機（10.0.0.72）nexus 帳號的家目錄

```bash
ssh -n 10.0.0.3 'sudo -iu stepca bash -c "XDG_RUNTIME_DIR=/run/user/\$(id -u) podman exec stepca-step-ca step certificate fingerprint /home/step/certs/root_ca.crt"' | tail -1 | ssh 10.0.0.72 'sudo install -m 0644 -o nexus -g nexus /dev/stdin /var/lib/nexus/root_ca.fingerprint'
ssh -n 10.0.0.72 'sudo cat /var/lib/nexus/root_ca.fingerprint'
```

## 2. 在 CA 主機透過 127.0.0.1 連回 CA 自己，用 provisioner 密碼簽發一次性 token（5 分鐘內有效），直接寫入 Nexus 主機 0600 檔案，不顯示在畫面上

```bash
ssh -n 10.0.0.3 'sudo -iu stepca bash -c "XDG_RUNTIME_DIR=/run/user/\$(id -u) podman exec stepca-step-ca step ca token nexus.example.internal --ca-url https://127.0.0.1:9000 --root /home/step/certs/root_ca.crt --san nexus.example.internal --san dockerhub.nexus.example.internal --san 10.0.0.72 --provisioner admin --password-file /home/step/secrets/provisioner-password"' | tail -1 | ssh 10.0.0.72 'sudo install -m 0600 -o nexus -g nexus /dev/stdin /var/lib/nexus/bootstrap.token'
```

## 3. 只確認 token 檔案的擁有者、權限與大小，不顯示內容

```bash
ssh -n 10.0.0.72 'sudo ls -l /var/lib/nexus/bootstrap.token'
```
