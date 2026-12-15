---
title: "附錄 C 備份（版本升級前必做）"
sidebar_position: 6
---

# 附錄 C　備份（版本升級前必做）

:::info 執行位置
主機 `10.0.0.3`，身分 `stepca`。本頁指令與 Step CA 驗證時錄影執行的指令檔相同（`stepca/steps/92-backup.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 設定 systemd user 環境變數，建立只有 stepca 能存取的備份目錄

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
B=~/backup/$(date +%Y%m%d%H%M%S)
install -d -m 0700 "$B"
```

- `B=~/backup/$(date +%Y%m%d%H%M%S)`：每次備份使用以日期時間命名的新目錄
- `install -d -m 0700`：建立目錄並設定權限 0700，只有 stepca 能讀寫

## 2. 停止服務，確保資料庫檔案一致

```bash
systemctl --user stop stepca.service
```

## 3. 匯出資料庫與憑證 volume

```bash
podman volume export stepca-db -o "$B/stepca-db.tar"
podman volume export stepca-certs -o "$B/stepca-certs.tar"
```

- `podman volume export -o`：把 volume 內容匯出成 tar 檔

## 4. 備份服務定義與設定檔

```bash
cp -p ~/.config/containers/systemd/stepca.yaml \
  ~/.config/containers/systemd/stepca-configmap.yaml \
  ~/.config/containers/systemd/stepca.kube \
  ~/.config/containers/containers.conf \
  "$B/"
```

- `stepca.yaml`：Pod YAML
- `stepca-configmap.yaml`：ConfigMap
- `stepca.kube`：Quadlet 單元
- `containers.conf`：podman 設定
- `cp -p`：保留檔案時間與權限

## 5. 備份 secret，內容不顯示在畫面上

```bash
(
  umask 077
  podman secret inspect --showsecret --format '{{.SecretData}}' stepca-secrets \
    > "$B/stepca-secrets.yaml"
  podman secret inspect --showsecret --format '{{.SecretData}}' stepca-root-key \
    > "$B/stepca-root-key.yaml"
)
```

- `umask 077`：寫出的檔案權限為 0600；放在括號的子 shell 內，只影響這兩個檔案
- `--showsecret`：輸出 secret 的內容
- `--format '{{.SecretData}}'`：只輸出 secret 資料本身，直接寫檔
- `stepca-secrets`、`stepca-root-key`：要備份的兩個 secret

## 6. 啟動服務並確認

```bash
systemctl --user start stepca.service
sleep 5
systemctl --user is-active stepca.service
```

## 7. 列出備份內容

```bash
ls -l "$B"
```

- `ls -l`：只看檔名、大小與權限，不顯示內容
