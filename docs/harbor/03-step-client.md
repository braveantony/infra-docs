---
title: "第 3 章 設定 step-cli（容器）並信任 Root CA"
sidebar_position: 3
---

# 第 3 章　設定 step-cli（容器）並信任 Root CA

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/03-step-client.sh`）。
:::

## 1. 建立續簽專用的系統帳號 step-renewer（不可登入）

```bash
id step-renewer >/dev/null 2>&1 || useradd --system --no-create-home --shell /sbin/nologin step-renewer
```

## 2. 建立 step 設定目錄 /etc/step 與 Harbor 憑證目錄 /etc/harbor/pki，擁有者為 step-renewer

```bash
install -d -m 0750 -o step-renewer -g step-renewer /etc/step /etc/harbor/pki
```

## 3. 下載固定版本的 step-cli 映像檔

```bash
docker pull docker.io/smallstep/step-cli:0.31.0
```

## 4. 建立包裝指令 /usr/local/sbin/step：以 step-renewer 身分、唯讀根檔案系統、無 capabilities 在容器中執行 step-cli

```bash
cat > /usr/local/sbin/step <<'SH'
#!/bin/bash
exec docker run --rm --user "$(id -u step-renewer):$(id -g step-renewer)" --read-only --cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp -v /etc/step:/home/step -v /etc/harbor/pki:/pki docker.io/smallstep/step-cli:0.31.0 step "$@"
SH
chmod 0755 /usr/local/sbin/step
```

## 5. 從 CA 主機（經 SSH）取得 Root CA 指紋，用來安全地 bootstrap

```bash
FP=$(sudo -u ops ssh -n 10.0.0.3 'sudo -iu stepca bash -c "XDG_RUNTIME_DIR=/run/user/\$(id -u) podman exec stepca-step-ca step certificate fingerprint /home/step/certs/root_ca.crt"' | tail -1)
echo "Root CA fingerprint: $FP"
```

## 6. bootstrap：下載 Root CA 並比對指紋，寫入 /etc/step/config/defaults.json

```bash
/usr/local/sbin/step ca bootstrap --ca-url https://ca.example.internal:9000 --fingerprint "$FP" --force
cat /etc/step/config/defaults.json
```

## 7. 把 Root CA 加入系統信任清單

```bash
install -m 0644 /etc/step/certs/root_ca.crt /etc/pki/ca-trust/source/anchors/internal-root-ca.crt
update-ca-trust
```

## 8. 把 Root CA 放到 Docker 的 registry 信任目錄

```bash
install -d -m 0755 /etc/docker/certs.d/harbor.example.internal
install -m 0644 /etc/step/certs/root_ca.crt /etc/docker/certs.d/harbor.example.internal/ca.crt
```

## 9. 確認系統已信任 CA（不加 -k 也能連上 CA 的 health 端點）

```bash
curl -s https://ca.example.internal:9000/health
```
