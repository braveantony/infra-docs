---
title: "附錄 D 從備份還原"
sidebar_position: 16
---

# 附錄 D　從備份還原

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/93-restore.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 確認還原的前提條件，並檢查備份完整


主機重建或資料毀損時使用


前提：已重做第 1、2 章（帳號、subuid、linger、443 埠權限、防火牆、podlet），並把備份目錄放回 ~/backup/&lt;時間>


```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
umask 077
B=$(ls -1d ~/backup/*/ | sort | tail -n 1); B=${B%/}; echo "restore from: $B"
(cd "$B" && sha256sum -c SHA256SUMS)
```

- `export XDG_RUNTIME_DIR=/run/user/$(id -u)`：systemd user 環境變數，podman 與 systemctl --user 需要
- `umask 077`：還原過程產生的檔案只有 nexus 可讀
- `B=$(ls -1d ~/backup/*/ | sort | tail -n 1); B=${B%/}`：取時間最新的備份目錄，去掉結尾的斜線
- `sha256sum -c SHA256SUMS`：以校驗檔確認備份完整；校驗檔是把備份搬到異地時產生的（nexus/verify/v07b-offhost-copy.sh），只有第 92 章的備份沒有這個檔，需先照 v07b 第 2 步產生

## 2. 確認服務沒有在跑

```bash
systemctl --user stop nexus.service 2>/dev/null || true
```

- `2>/dev/null || true`：服務不存在或沒在跑時不報錯

## 3. 建立三個 named volume 並匯入備份內容

```bash
for v in nexus-data nexus-tls nexus-step; do
  podman volume exists $v || podman volume create $v
  podman volume import $v "$B/$v.tar"
done
```

- `podman volume exists $v || podman volume create $v`：volume 不存在才建立
- `podman volume import $v "$B/$v.tar"`：在 user namespace 內解開，container 內的擁有者 UID 會保留

## 4. 把 volume 根目錄的擁有者改回 container 內的執行身分


podman volume import 只還原 volume 內檔案的擁有者，volume 根目錄仍屬 container 內 root（0:0），不改回的話 step 無法在 /tls 寫入續簽後的憑證


```bash
podman unshare chown 200:200 "$(podman volume inspect nexus-data --format '{{.Mountpoint}}')"
for v in nexus-tls nexus-step; do
  podman unshare chown 1000:1000 "$(podman volume inspect $v --format '{{.Mountpoint}}')"
done
for v in nexus-data nexus-tls nexus-step; do
  echo \
    "$v: $(podman unshare stat -c '%u:%g %a' "$(podman volume inspect $v --format '{{.Mountpoint}}')")"
done
podman unshare ls -ln "$(podman volume inspect nexus-tls --format '{{.Mountpoint}}')"
```

- `chown 200:200`（nexus-data）：Nexus 的 UID 200
- `chown 1000:1000`（nexus-tls、nexus-step）：nginx 與 step 的 UID 1000
- `chown`（不加 `-R`）：只改根目錄，保留匯入的檔案擁有者
- `stat -c '%u:%g %a'`：顯示三個根目錄的擁有者與權限；最後一行列出 nexus-tls 內的檔案

## 5. 取回本機 curl 驗證用的 Root CA


家目錄的 Root CA（公開資料）不在備份內


```bash
podman unshare cp \
  "$(podman volume inspect nexus-step --format '{{.Mountpoint}}')/certs/root_ca.crt" ~/root_ca.crt
ls -l ~/root_ca.crt
```

- `podman unshare cp ".../certs/root_ca.crt" ~/root_ca.crt`：從還原的 nexus-step volume 複製到家目錄

## 6. 放回 Pod YAML、三個 ConfigMap、Quadlet 單元與 containers.conf

```bash
install -d -m 0700 ~/.config/containers/systemd
cp -p "$B"/nexus.yaml "$B"/nexus-config.yaml "$B"/nexus-nginx-main.yaml "$B"/nexus-nginx-site.yaml \
  "$B"/nexus.kube ~/.config/containers/systemd/
cp -p "$B"/containers.conf ~/.config/containers/containers.conf
ls -l ~/.config/containers/systemd ~/.config/containers/containers.conf
```

- `install -d -m 0700 ~/.config/containers/systemd`：建立 Quadlet 單元目錄
- `cp -p`：保留備份檔的權限與時間
- `containers.conf`：log driver 與大小上限設定

## 7. 重建備份中的所有 secret

```bash
for f in "$B"/secret-*.yaml; do
  n=$(basename "$f" .yaml)
  n=${n#secret-}
  podman secret exists "$n" || podman kube play "$f"
done
podman secret ls
```

- `secret-<名稱>.yaml`：備份檔就是 kube Secret YAML
- `n=${n#secret-}`：從檔名取出 secret 名稱
- `podman secret exists "$n" || podman kube play "$f"`：不存在才經 podman kube play 建立，內容不顯示

## 8. 讓 Nexus 讀得到 secret 加密金鑰檔

```bash
cd ~/.config/containers/systemd
podman kube play --start=false --configmap nexus-config.yaml --configmap nexus-nginx-main.yaml \
  --configmap nexus-nginx-site.yaml nexus.yaml \
  && podman kube down nexus.yaml
podman unshare chown \
  -R 200:200 "$(podman volume inspect nexus-secrets-key --format '{{.Mountpoint}}')"
podman unshare ls -ln "$(podman volume inspect nexus-secrets-key --format '{{.Mountpoint}}')"
cd ~
```

- `podman kube play --start=false ... && podman kube down nexus.yaml`：先建立 Pod 但不啟動，產生 secret volume 後再移除 Pod
- `podman unshare chown -R 200:200`：金鑰檔擁有者改為 Nexus 的 UID 200

## 9. 啟動 nexus 服務

```bash
systemctl --user daemon-reload
systemctl --user start nexus.service
```

- `daemon-reload`：重新載入 systemd user 設定，Quadlet 由 nexus.kube 產生 nexus.service
- `start`：image 不存在時會自動下載

## 10. 等待 Nexus 啟動完成，確認服務與三個 container 狀態

```bash
for i in $(seq 1 60); do
  grep -q 'Started SonatypeNexusRepositoryApplication' <<<"$(podman logs nexus-nexus 2>&1)" && break
  sleep 5
done
systemctl --user --no-pager status nexus.service | sed -n 1,5p
podman ps --format '{{.Names}} {{.Status}}'
podman logs nexus-nexus 2>&1 | grep 'Started SonatypeNexusRepositoryApplication'
```

- `for i in $(seq 1 60) ... sleep 5`：每 5 秒檢查一次 Nexus log 是否出現 Started SonatypeNexusRepositoryApplication，最多等 5 分鐘

## 11. 確認各 container 對自己的 volume 有寫入權限

```bash
podman exec nexus-step sh \
  -c 'touch /tls/.write-test && rm /tls/.write-test && echo "step: /tls writable"'
podman exec nexus-nexus sh \
  -c 'touch /nexus-data/.write-test && rm /nexus-data/.write-test && echo "nexus: /nexus-data writable"'
```

- `touch /tls/.write-test && rm /tls/.write-test`：step 續簽要寫 /tls
- `touch /nexus-data/.write-test`：Nexus 要寫 /nexus-data

## 12. 從 Nexus 主機刪除還原用的備份檔


備份檔內含 TLS 私鑰與 admin 密碼，離線保存的那份才是正本


```bash
find "$B" -type f -exec shred -u {} +
rmdir "$B"
ls -la ~/backup
```

- `find "$B" -type f -exec shred -u {} +`：逐檔覆寫內容後刪除
- `rmdir "$B"`：刪除空的備份目錄
