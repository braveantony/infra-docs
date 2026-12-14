---
title: "附錄 C 附錄 C  備份（版本升級前必做）"
sidebar_position: 13
---

# 附錄 C　附錄 C  備份（版本升級前必做）

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/92-backup.sh`）。
:::

## 1. 設定環境變數，建立只有 nexus 可讀的備份目錄（umask 077：備份目錄內的檔案也都只有 nexus 可讀）

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
umask 077
B=~/backup/$(date +%Y%m%d%H%M%S)
install -d -m 0700 "$B"
```

## 2. 停止服務，確保 Nexus 內嵌資料庫的檔案一致

```bash
systemctl --user stop nexus.service
```

## 3. 匯出資料 volume、憑證 volume 與 step 設定 volume（podman volume export 產生的檔案為 0644、不受 umask 影響，nexus-tls.tar 內含私鑰，所以改為 0600）

```bash
podman volume export nexus-data -o "$B/nexus-data.tar"
podman volume export nexus-tls -o "$B/nexus-tls.tar"
podman volume export nexus-step -o "$B/nexus-step.tar"
chmod 0600 "$B"/*.tar
```

## 4. 備份 Pod YAML、ConfigMap、Quadlet 單元與 containers.conf（cp -p 會保留原檔的 0644，所以複製後一律改為 0600）

```bash
cp -p ~/.config/containers/systemd/nexus.yaml ~/.config/containers/systemd/nexus-config.yaml ~/.config/containers/systemd/nexus-nginx-main.yaml ~/.config/containers/systemd/nexus-nginx-site.yaml ~/.config/containers/systemd/nexus.kube ~/.config/containers/containers.conf "$B/"
chmod 0600 "$B"/*.yaml "$B"/*.kube "$B"/*.conf
```

## 5. 備份所有 podman secret（admin 密碼、secret 加密金鑰、Docker Hub token、Harbor 拉取帳號密碼；沒有加密金鑰，還原後 Nexus 解不開資料）；每個 secret 存成 secret-&lt;名稱>.yaml，權限 0600，內容不顯示

```bash
for n in $(podman secret ls --format '{{.Name}}'); do (umask 077; podman secret inspect --showsecret --format '{{.SecretData}}' "$n" > "$B/secret-$n.yaml"); done
```

## 6. 啟動服務並等待 Nexus 就緒

```bash
systemctl --user start nexus.service
for i in $(seq 1 60); do curl -sf --cacert ~/root_ca.crt -o /dev/null https://nexus.example.internal/service/rest/v1/status && break; sleep 5; done
systemctl --user is-active nexus.service
```

## 7. 列出備份內容（只看檔名、大小與權限），並確認資料 volume 的壓縮檔可讀、含有資料庫目錄

```bash
ls -l "$B"
tar -tf "$B/nexus-data.tar" | grep -c '^db/' 
tar -tf "$B/nexus-data.tar" | grep -E '^(db|blobs|etc)/?$'
```
