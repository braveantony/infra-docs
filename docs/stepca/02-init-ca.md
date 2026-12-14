---
title: "第 2 章 初始化 CA 並分離設定、憑證、機敏資料"
sidebar_position: 2
---

# 第 2 章　初始化 CA 並分離設定、憑證、機敏資料

:::info 執行位置
主機 `10.0.0.3`，身分 `stepca`。本頁指令與 Step CA 驗證時錄影執行的指令檔相同（`stepca/steps/02-init-ca.sh`）。
:::

## 1. 設定 systemd user 環境變數（sudo -iu 切換帳號時不會自動帶入）

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
```

## 2. 下載固定版本的官方 step-ca 映像檔

```bash
podman pull docker.io/smallstep/step-ca:0.30.2
```

## 3. 建立初始化用的暫存 volume，以及正式使用的憑證與資料庫 volume

```bash
for v in stepca-init stepca-certs stepca-db; do podman volume exists $v || podman volume create $v; done
```

## 4. 把三個 volume 的擁有者改成容器內的 step 使用者（UID 1000）

```bash
for v in stepca-init stepca-certs stepca-db; do podman unshare chown 1000:1000 "$(podman volume inspect $v --format '{{.Mountpoint}}')"; done
```

## 5. 在容器內產生 CA 私鑰密碼與 provisioner 密碼（亂數直接寫檔，不出現在畫面上）

```bash
podman run --rm --read-only --cap-drop=ALL --security-opt=no-new-privileges -v stepca-init:/home/step docker.io/smallstep/step-ca:0.30.2 sh -c 'umask 077; head -c 32 /dev/urandom | base64 > /home/step/password; head -c 32 /dev/urandom | base64 > /home/step/provisioner-password'
```

## 6. 初始化 CA：Root 與 Intermediate CA、CA 自身的 TLS 名稱、監聽 9000、建立 JWK provisioner "admin"

```bash
podman run --rm --read-only --cap-drop=ALL --security-opt=no-new-privileges -v stepca-init:/home/step docker.io/smallstep/step-ca:0.30.2 step ca init --deployment-type standalone --name "Example Internal CA" --dns ca.example.internal --dns 10.0.0.3 --address :9000 --provisioner admin --password-file /home/step/password --provisioner-password-file /home/step/provisioner-password
```

## 7. 設定憑證效期：預設與上限 720h（30 天），最短 5 分鐘，允許過期後續簽；CA 自身憑證加上 127.0.0.1，讓 CA 容器內的 step 指令能連回本機

```bash
INIT=$(podman volume inspect stepca-init --format '{{.Mountpoint}}')
podman unshare sh -c "jq '.dnsNames += [\"127.0.0.1\"] | .authority.claims = {minTLSCertDuration: \"5m\", maxTLSCertDuration: \"720h\", defaultTLSCertDuration: \"720h\", allowRenewalAfterExpiry: true}' $INIT/config/ca.json > $INIT/config/ca.json.new && mv $INIT/config/ca.json.new $INIT/config/ca.json && chown 1000:1000 $INIT/config/ca.json"
```

## 8. 把 Root 與 Intermediate 憑證（公開資料）複製到正式的憑證 volume

```bash
podman unshare cp -a "$INIT/certs/." "$(podman volume inspect stepca-certs --format '{{.Mountpoint}}')/"
```

## 9. 把 ca.json 與 defaults.json 轉成 ConfigMap，存到 Quadlet 目錄（主設定檔，唯讀掛載）

```bash
mkdir -p ~/.config/containers/systemd
podman unshare sh -c "cd $INIT/config && printf 'apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: stepca-config\ndata:\n  ca.json: |\n' && sed 's/^/    /' ca.json && printf '  defaults.json: |\n' && sed 's/^/    /' defaults.json" > ~/.config/containers/systemd/stepca-configmap.yaml
```

## 10. 把 CA 私鑰密碼、Intermediate 私鑰、provisioner 密碼建成 podman secret「stepca-secrets」（內容經管線傳遞，不落地也不顯示）

```bash
podman secret exists stepca-secrets || podman unshare sh -c "cd $INIT && printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: stepca-secrets\ndata:\n  password: %s\n  intermediate_ca_key: %s\n  provisioner-password: %s\n' \$(base64 -w0 password) \$(base64 -w0 secrets/intermediate_ca_key) \$(base64 -w0 provisioner-password)" | podman kube play -
```

## 11. 把 Root 私鑰另外建成 podman secret「stepca-root-key」，只保存、不掛進容器

```bash
podman secret exists stepca-root-key || podman unshare sh -c "cd $INIT && printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: stepca-root-key\ndata:\n  root_ca_key: %s\n' \$(base64 -w0 secrets/root_ca_key)" | podman kube play -
```

## 12. 安全刪除暫存 volume 裡的私鑰與密碼，再移除暫存 volume

```bash
podman unshare sh -c "shred -u $INIT/password $INIT/provisioner-password $INIT/secrets/*"
podman volume rm stepca-init
```

## 13. 確認結果：secret 只列名稱、ConfigMap 與憑證 volume 內容

```bash
podman secret ls
ls -l ~/.config/containers/systemd/
podman unshare ls -ln "$(podman volume inspect stepca-certs --format '{{.Mountpoint}}')"
```
