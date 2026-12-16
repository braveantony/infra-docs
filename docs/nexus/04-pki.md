---
title: "第 4 章 信任 Root CA 並向 Step CA 申請 Nexus 伺服器憑證"
sidebar_position: 4
---

# 第 4 章　信任 Root CA 並向 Step CA 申請 Nexus 伺服器憑證

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/04-pki.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 準備 podman 執行環境，並下載 step-cli 工具 image

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
podman pull docker.io/smallstep/step-cli:0.31.0
```

- `export XDG_RUNTIME_DIR=/run/user/$(id -u)`：systemd user 環境變數，sudo -iu 切換帳號時不會自動帶入
- `docker.io/smallstep/step-cli:0.31.0`：固定版本的 image

## 2. 建立存放 step 設定與 Nexus 憑證的 volume，讓 container 內的 step 使用者可以寫入

```bash
for v in nexus-step nexus-tls; do podman volume exists $v || podman volume create $v; done
for v in nexus-step nexus-tls; do
  podman unshare chown 1000:1000 "$(podman volume inspect $v --format '{{.Mountpoint}}')"
done
```

- `nexus-step`：step 設定 volume，存放 Root CA 與 defaults.json
- `nexus-tls`：憑證 volume，存放伺服器憑證與私鑰
- `podman volume exists $v ||`：已存在就略過
- `podman unshare chown 1000:1000`：在 rootless 的 user namespace 內，把 volume 根目錄的擁有者改成 container 內的 step 使用者（UID 1000）
- `podman volume inspect $v --format '{{.Mountpoint}}'`：取得 volume 在主機上的路徑

## 3. 定義以最小權限執行 step-cli container 的指令

```bash
S="podman run --rm --read-only --cap-drop=ALL --security-opt=no-new-privileges -v nexus-step:/home/step -v nexus-tls:/tls docker.io/smallstep/step-cli:0.31.0 step"
```

- `--rm`：執行完就刪除 container
- `--read-only`：唯讀根檔案系統
- `--cap-drop=ALL`：移除所有 capabilities
- `--security-opt=no-new-privileges`：禁止提權
- `-v nexus-step:/home/step -v nexus-tls:/tls`：掛載 step 設定與憑證 volume
- `S=...`：之後的 `$S ...` 就是在這個 container 內執行 `step ...`

## 4. 下載並驗證 Root CA，建立 step 連線 CA 的設定

```bash
$S ca bootstrap --ca-url https://ca.example.internal:9000 \
  --fingerprint "$(cat ~/root_ca.fingerprint)" --force
$S certificate fingerprint /home/step/certs/root_ca.crt
```

- `ca bootstrap`：下載 Root CA 並寫入 defaults.json
- `--ca-url https://ca.example.internal:9000`：CA 的位址
- `--fingerprint "$(cat ~/root_ca.fingerprint)"`：以第 3 章取得的指紋比對下載的 Root CA
- `--force`：重跑時覆寫既有設定
- `certificate fingerprint /home/step/certs/root_ca.crt`：顯示寫入的 Root CA 指紋，可與第 3 章的值對照

## 5. 申請 Nexus 的 TLS 伺服器憑證

```bash
$S ca certificate nexus.example.internal /tls/snexus.crt /tls/snexus.key \
  --token "$(cat ~/bootstrap.token)" --force
```

- `ca certificate nexus.example.internal`：申請主體為 nexus.example.internal 的憑證，預設效期 720h
- `/tls/snexus.crt /tls/snexus.key`：憑證與私鑰寫入 nexus-tls volume
- `--token "$(cat ~/bootstrap.token)"`：用第 3 章的一次性 token 證明身分
- `--force`：檔案已存在時直接覆寫

## 6. 刪除已使用的 token

```bash
shred -u ~/bootstrap.token
ls ~
```

- `shred -u`：先覆寫內容再刪除檔案
- `ls ~`：確認 bootstrap.token 已不在

## 7. 取得 Root CA 憑證，供本機 curl 驗證 Nexus 的 HTTPS

```bash
podman unshare cp \
  "$(podman volume inspect nexus-step --format '{{.Mountpoint}}')/certs/root_ca.crt" ~/root_ca.crt
ls -l ~/root_ca.crt
```

- `podman unshare cp`：volume 內的檔案屬於 subuid，在 user namespace 內才能讀取
- `~/root_ca.crt`：Root CA 是公開資料，放在家目錄供 curl `--cacert` 使用

## 8. 確認憑證檔案的權限與憑證內容正確

```bash
podman unshare ls -ln "$(podman volume inspect nexus-tls --format '{{.Mountpoint}}')"
ls -ln "$(podman volume inspect nexus-tls --format '{{.Mountpoint}}')"
podman unshare openssl x509 \
  -in "$(podman volume inspect nexus-tls --format '{{.Mountpoint}}')/snexus.crt" -noout -subject \
  -ext subjectAltName -dates -serial -issuer
```

- `podman unshare ls -ln`：container 視角的擁有者與權限，私鑰應為 0600、擁有者為 UID 1000
- `ls -ln`：主機視角，擁有者為 UID 1000 對應的主機 subuid
- `openssl x509 ... -subject -ext subjectAltName -dates -serial -issuer`：顯示主體、SAN、效期、序號與簽發者
