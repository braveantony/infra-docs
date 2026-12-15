---
title: "附錄 C 備份（版本升級前必做）"
sidebar_position: 13
---

# 附錄 C　備份（版本升級前必做）

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/92-backup.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 建立只有 nexus 可讀的備份目錄

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
umask 077
B=~/backup/$(date +%Y%m%d%H%M%S)
install -d -m 0700 "$B"
```

- `export XDG_RUNTIME_DIR=/run/user/$(id -u)`：systemd user 環境變數，podman 與 systemctl --user 需要
- `umask 077`：之後建立的檔案預設只有 nexus 可讀，備份目錄內的檔案也是
- `B=~/backup/$(date +%Y%m%d%H%M%S)`：備份目錄以時間命名
- `install -d -m 0700`：建立目錄，權限 0700

## 2. 停止服務，確保 Nexus 內嵌資料庫的檔案一致

```bash
systemctl --user stop nexus.service
```

## 3. 匯出資料、憑證與 step 設定三個 volume

```bash
podman volume export nexus-data -o "$B/nexus-data.tar"
podman volume export nexus-tls -o "$B/nexus-tls.tar"
podman volume export nexus-step -o "$B/nexus-step.tar"
chmod 0600 "$B"/*.tar
```

- `podman volume export <volume> -o <檔案>`：nexus-data、nexus-tls、nexus-step 各匯出成一個 tar
- `chmod 0600 "$B"/*.tar`：podman volume export 產生的檔案為 0644、不受 umask 影響，nexus-tls.tar 內含私鑰，所以改為 0600

## 4. 備份 Pod YAML、ConfigMap、Quadlet 單元與 containers.conf

```bash
cp -p ~/.config/containers/systemd/nexus.yaml ~/.config/containers/systemd/nexus-config.yaml \
  ~/.config/containers/systemd/nexus-nginx-main.yaml \
  ~/.config/containers/systemd/nexus-nginx-site.yaml ~/.config/containers/systemd/nexus.kube \
  ~/.config/containers/containers.conf "$B/"
chmod 0600 "$B"/*.yaml "$B"/*.kube "$B"/*.conf
```

- `cp -p`：保留原檔時間，也會保留原檔的 0644
- `chmod 0600 "$B"/*.yaml "$B"/*.kube "$B"/*.conf`：所以複製後一律改為 0600

## 5. 備份所有 podman secret


包含 admin 密碼、secret 加密金鑰、Docker Hub token、Harbor 拉取帳號密碼；沒有加密金鑰，還原後 Nexus 解不開資料


```bash
for n in $(podman secret ls --format '{{.Name}}'); do
  (
    umask 077
    podman secret inspect --showsecret --format '{{.SecretData}}' "$n" > "$B/secret-$n.yaml"
  )
done
```

- `podman secret ls --format '{{.Name}}'`：列出所有 secret 名稱，逐一備份
- `podman secret inspect --showsecret --format '{{.SecretData}}'`：輸出 kube Secret YAML，存成 secret-&lt;名稱>.yaml，內容不顯示
- `(umask 077; ...)`：備份檔權限 0600

## 6. 啟動服務並等待 Nexus 就緒

```bash
systemctl --user start nexus.service
for i in $(seq 1 60); do
  curl -sf --cacert ~/root_ca.crt \
    -o /dev/null https://nexus.example.internal/service/rest/v1/status \
    && break
  sleep 5
done
systemctl --user is-active nexus.service
```

- `for i in $(seq 1 60) ... sleep 5`：每 5 秒檢查一次 Nexus 狀態 API，最多等 5 分鐘

## 7. 確認備份檔完整可讀

```bash
ls -l "$B"
tar -tf "$B/nexus-data.tar" | grep -c '^db/' 
tar -tf "$B/nexus-data.tar" | grep -E '^(db|blobs|etc)/?$'
```

- `ls -l "$B"`：只看檔名、大小與權限
- `tar -tf "$B/nexus-data.tar" | grep -c '^db/'`：資料 volume 的壓縮檔可讀，且含有資料庫目錄內的檔案
- `grep -E '^(db|blobs|etc)/?$'`：確認 db、blobs、etc 三個頂層目錄都在
