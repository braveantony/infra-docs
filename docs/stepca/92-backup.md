---
title: "附錄 C 附錄 C  備份（版本升級前必做）"
sidebar_position: 6
---

# 附錄 C　附錄 C  備份（版本升級前必做）

:::info 執行位置
主機 `10.0.0.3`，身分 `stepca`。本頁指令與 Step CA 驗證時錄影執行的指令檔相同（`stepca/steps/92-backup.sh`）。
:::

## 1. 設定 systemd user 環境變數，建立只有 stepca 可讀的備份目錄

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
B=~/backup/$(date +%Y%m%d%H%M%S)
install -d -m 0700 "$B"
```

## 2. 停止服務，確保資料庫檔案一致

```bash
systemctl --user stop stepca.service
```

## 3. 匯出資料庫與憑證 volume

```bash
podman volume export stepca-db -o "$B/stepca-db.tar"
podman volume export stepca-certs -o "$B/stepca-certs.tar"
```

## 4. 備份 Pod YAML、ConfigMap、Quadlet 單元與 containers.conf

```bash
cp -p ~/.config/containers/systemd/stepca.yaml ~/.config/containers/systemd/stepca-configmap.yaml ~/.config/containers/systemd/stepca.kube ~/.config/containers/containers.conf "$B/"
```

## 5. 備份 secret（內容直接寫檔，權限 0600，不顯示在畫面上）

```bash
(umask 077; podman secret inspect --showsecret --format '{{.SecretData}}' stepca-secrets > "$B/stepca-secrets.yaml"; podman secret inspect --showsecret --format '{{.SecretData}}' stepca-root-key > "$B/stepca-root-key.yaml")
```

## 6. 啟動服務並確認

```bash
systemctl --user start stepca.service
sleep 5
systemctl --user is-active stepca.service
```

## 7. 列出備份內容（只看檔名、大小與權限）

```bash
ls -l "$B"
```
