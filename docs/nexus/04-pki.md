---
title: "第 4 章 信任 Root CA 並向 Step CA 申請 Nexus 伺服器憑證"
sidebar_position: 4
---

# 第 4 章　信任 Root CA 並向 Step CA 申請 Nexus 伺服器憑證

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/04-pki.sh`）。
:::

## 1. 設定 systemd user 環境變數（sudo -iu 切換帳號時不會自動帶入），並下載固定版本的 step-cli 映像檔

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
podman pull docker.io/smallstep/step-cli:0.31.0
```

## 2. 建立 step 設定 volume（Root CA 與 defaults.json）與憑證 volume（伺服器憑證與私鑰），擁有者改成容器內的 step 使用者（UID 1000）

```bash
for v in nexus-step nexus-tls; do podman volume exists $v || podman volume create $v; done
for v in nexus-step nexus-tls; do podman unshare chown 1000:1000 "$(podman volume inspect $v --format '{{.Mountpoint}}')"; done
```

## 3. 定義 step-cli 容器的執行方式：唯讀根檔案系統、移除所有 capabilities、禁止提權

```bash
S="podman run --rm --read-only --cap-drop=ALL --security-opt=no-new-privileges -v nexus-step:/home/step -v nexus-tls:/tls docker.io/smallstep/step-cli:0.31.0 step"
```

## 4. bootstrap：下載 Root CA 並以第 3 章取得的指紋比對，寫入 defaults.json

```bash
$S ca bootstrap --ca-url https://ca.example.internal:9000 --fingerprint "$(cat ~/root_ca.fingerprint)" --force
$S certificate fingerprint /home/step/certs/root_ca.crt
```

## 5. 用一次性 token 申請伺服器憑證（預設效期 720h），寫入 nexus-tls volume

```bash
$S ca certificate nexus.example.internal /tls/snexus.crt /tls/snexus.key --token "$(cat ~/bootstrap.token)" --force
```

## 6. 刪除已使用的 token

```bash
shred -u ~/bootstrap.token
ls ~
```

## 7. 把 Root CA（公開資料）複製到家目錄，供本機 curl 驗證用

```bash
podman unshare cp "$(podman volume inspect nexus-step --format '{{.Mountpoint}}')/certs/root_ca.crt" ~/root_ca.crt
ls -l ~/root_ca.crt
```

## 8. 確認憑證檔案的擁有者與權限（私鑰 0600、擁有者為 UID 1000 對應的主機 subuid），並檢查憑證內容：主體、SAN、效期、序號、簽發者

```bash
podman unshare ls -ln "$(podman volume inspect nexus-tls --format '{{.Mountpoint}}')"
ls -ln "$(podman volume inspect nexus-tls --format '{{.Mountpoint}}')"
podman unshare openssl x509 -in "$(podman volume inspect nexus-tls --format '{{.Mountpoint}}')/snexus.crt" -noout -subject -ext subjectAltName -dates -serial -issuer
```
