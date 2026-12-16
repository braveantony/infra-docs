---
title: "第 2 章 初始化 CA"
sidebar_position: 2
---

# 第 2 章　初始化 CA

:::info 執行位置
主機 `10.0.0.3`，身分 `stepca`。本頁指令與 Step CA 驗證時錄影執行的指令檔相同（`stepca/steps/02-init-ca.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 設定 systemd user 環境變數

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
```

- `XDG_RUNTIME_DIR=/run/user/$(id -u)`：sudo -iu 切換帳號時不會自動帶入，podman 需要它

## 2. 下載官方 step-ca image

```bash
podman pull docker.io/smallstep/step-ca:0.30.2
```

- `docker.io/smallstep/step-ca:0.30.2`：固定版本，不用 latest

## 3. 建立初始化用的暫存 volume，以及正式使用的憑證與資料庫 volume

```bash
for v in stepca-init stepca-certs stepca-db; do
  podman volume exists $v || podman volume create $v
done
```

- `stepca-init`：初始化暫存用，步驟 12 刪除
- `stepca-certs`：Root 與 Intermediate 憑證
- `stepca-db`：CA 資料庫
- `podman volume exists $v ||`：已存在就略過

## 4. 讓 container 內的 step 使用者擁有這三個 volume

```bash
for v in stepca-init stepca-certs stepca-db; do
  podman unshare chown 1000:1000 "$(podman volume inspect $v --format '{{.Mountpoint}}')"
done
```

- `podman unshare`：在 rootless podman 的 user namespace 內執行，chown 的 UID 是 container 內看到的 UID
- `1000:1000`：container 內 step 使用者的 UID/GID
- `podman volume inspect $v --format '{{.Mountpoint}}'`：取得 volume 在主機上的路徑

## 5. 產生 CA 私鑰密碼與 provisioner 密碼，密碼不出現在畫面上

```bash
podman run --rm --read-only --cap-drop=ALL \
  --security-opt=no-new-privileges \
  -v stepca-init:/home/step \
  docker.io/smallstep/step-ca:0.30.2 \
  sh -c 'umask 077; head -c 32 /dev/urandom | base64 > /home/step/password; head -c 32 /dev/urandom | base64 > /home/step/provisioner-password'
```

- `--rm`：執行完刪除 container
- `--read-only`：container 根檔案系統唯讀
- `--cap-drop=ALL`：移除所有 Linux capabilities
- `--security-opt=no-new-privileges`：禁止提權
- `-v stepca-init:/home/step`：暫存 volume 掛在 container 內 step 的家目錄，產生的檔案寫進 volume
- `umask 077`：新檔只有擁有者可讀寫
- `head -c 32 /dev/urandom | base64`：在 container 內取 32 bytes 亂數轉成 base64 當密碼，直接寫檔
- `/home/step/password`：CA 私鑰密碼
- `/home/step/provisioner-password`：provisioner 密碼

## 6. 初始化 CA，產生 Root 與 Intermediate CA 以及第一個 provisioner

```bash
podman run --rm --read-only --cap-drop=ALL \
  --security-opt=no-new-privileges \
  -v stepca-init:/home/step \
  docker.io/smallstep/step-ca:0.30.2 \
  step ca init \
    --deployment-type standalone \
    --name "Example Internal CA" \
    --dns ca.example.internal \
    --dns 10.0.0.3 \
    --address :9000 \
    --provisioner admin \
    --password-file /home/step/password \
    --provisioner-password-file /home/step/provisioner-password
```

- `--rm --read-only --cap-drop=ALL --security-opt=no-new-privileges`：同步驟 5
- `--deployment-type standalone`：單機自行運作的 CA
- `--name "Example Internal CA"`：CA 名稱，用於 Root 與 Intermediate 憑證的名稱
- `--dns ca.example.internal --dns 10.0.0.3`：CA 自身 TLS 憑證的名稱（SAN）
- `--address :9000`：CA 監聽 9000 埠
- `--provisioner admin`：建立名為 admin 的 JWK provisioner
- `--password-file /home/step/password`：加密 Root 與 Intermediate 私鑰的密碼
- `--provisioner-password-file /home/step/provisioner-password`：加密 provisioner 私鑰的密碼

## 7. 設定憑證效期，並讓 CA container 內的 step 指令能連回本機

```bash
INIT=$(podman volume inspect stepca-init --format '{{.Mountpoint}}')
podman unshare sh -c \
  "jq '.dnsNames += [\"127.0.0.1\"] | .authority.claims = {minTLSCertDuration: \"5m\", maxTLSCertDuration: \"720h\", defaultTLSCertDuration: \"720h\", allowRenewalAfterExpiry: true}' $INIT/config/ca.json > $INIT/config/ca.json.new && mv $INIT/config/ca.json.new $INIT/config/ca.json && chown 1000:1000 $INIT/config/ca.json"
```

- `INIT`：暫存 volume 在主機上的路徑，後續步驟沿用
- `.dnsNames += ["127.0.0.1"]`：CA 自身憑證加上 127.0.0.1，讓 CA container 內的 step 指令能連回本機
- `minTLSCertDuration: "5m"`：憑證效期最短 5 分鐘
- `defaultTLSCertDuration: "720h"`、`maxTLSCertDuration: "720h"`：預設與上限都是 720h（30 天）
- `allowRenewalAfterExpiry: true`：憑證過期後仍允許續簽
- `> ca.json.new && mv`：先寫新檔再取代原檔
- `chown 1000:1000`：取代後的檔案擁有者改回 container 內的 step 使用者

## 8. 把公開的 Root 與 Intermediate 憑證放到正式的憑證 volume

```bash
podman unshare cp -a "$INIT/certs/." \
  "$(podman volume inspect stepca-certs --format '{{.Mountpoint}}')/"
```

- `cp -a`：保留擁有者與權限
- `"$INIT/certs/."`：複製目錄內的檔案，不含目錄本身

## 9. 把 CA 設定檔轉成 ConfigMap，讓服務以唯讀方式掛載主設定檔

```bash
mkdir -p ~/.config/containers/systemd
podman unshare sh -c \
  "cd $INIT/config && printf 'apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: stepca-config\ndata:\n  ca.json: |\n' && sed 's/^/    /' ca.json && printf '  defaults.json: |\n' && sed 's/^/    /' defaults.json" \
  > ~/.config/containers/systemd/stepca-configmap.yaml
```

- `~/.config/containers/systemd`：rootless Quadlet 目錄
- `name: stepca-config`：ConfigMap 名稱
- `ca.json`、`defaults.json`：放進 ConfigMap 的兩個檔案
- `sed 's/^/    /'`：每行前面加 4 格縮排，成為 YAML `|` 區塊的內容

## 10. 把 CA 執行時需要的機敏資料存成 podman secret，內容不落地也不顯示

```bash
podman secret exists stepca-secrets \
  || podman unshare sh -c \
    "cd $INIT && printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: stepca-secrets\ndata:\n  password: %s\n  intermediate_ca_key: %s\n  provisioner-password: %s\n' \$(base64 -w0 password) \$(base64 -w0 secrets/intermediate_ca_key) \$(base64 -w0 provisioner-password)" \
  | podman kube play -
```

- `podman secret exists stepca-secrets ||`：已存在就略過
- `stepca-secrets`：secret 名稱
- `password`：CA 私鑰密碼
- `intermediate_ca_key`：Intermediate 私鑰
- `provisioner-password`：provisioner 密碼
- `base64 -w0`：Secret 的 data 需要 base64，`-w0` 不換行
- `| podman kube play -`：Secret YAML 經管線傳給 podman 建立 secret，不寫成檔案

## 11. 把 Root 私鑰另外保存，與 CA 執行時使用的機敏資料分開

```bash
podman secret exists stepca-root-key \
  || podman unshare sh -c \
    "cd $INIT && printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: stepca-root-key\ndata:\n  root_ca_key: %s\n' \$(base64 -w0 secrets/root_ca_key)" \
  | podman kube play -
```

- `stepca-root-key`：secret 名稱，只保存、不掛進 container
- `root_ca_key`：Root 私鑰

## 12. 清除暫存 volume 裡的私鑰與密碼，再移除暫存 volume

```bash
podman unshare sh -c "shred -u $INIT/password $INIT/provisioner-password $INIT/secrets/*"
podman volume rm stepca-init
```

- `shred -u`：覆寫檔案內容後刪除
- `$INIT/secrets/*`：Root 與 Intermediate 私鑰

## 13. 確認 secret、ConfigMap 與憑證都已就位

```bash
podman secret ls
ls -l ~/.config/containers/systemd/
podman unshare ls -ln "$(podman volume inspect stepca-certs --format '{{.Mountpoint}}')"
```

- `podman secret ls`：只列 secret 名稱，不顯示內容
- `ls -ln`：以數字顯示擁有者，確認是 UID 1000
