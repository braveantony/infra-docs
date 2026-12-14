---
title: "附錄 D 附錄 D  從備份還原（主機重建或資料毀損時）"
sidebar_position: 14
---

# 附錄 D　附錄 D  從備份還原（主機重建或資料毀損時）

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/93-restore.sh`）。
:::

## 1. 前提：已重做第 1、2 章（帳號、subuid、linger、443 埠權限、防火牆、podlet），並把備份目錄放回 ~/backup/&lt;時間>；設定環境變數並以校驗檔確認備份完整

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
umask 077
B=$(ls -1d ~/backup/*/ | sort | tail -n 1); B=${B%/}; echo "restore from: $B"
(cd "$B" && sha256sum -c SHA256SUMS)
```

## 2. 確認服務沒有在跑（還原途中不可啟動）

```bash
systemctl --user stop nexus.service 2>/dev/null || true
```

## 3. 建立三個 named volume 並匯入備份內容（在 user namespace 內解開，容器內的擁有者 UID 會保留）

```bash
for v in nexus-data nexus-tls nexus-step; do podman volume exists $v || podman volume create $v; podman volume import $v "$B/$v.tar"; done
```

## 4. podman volume import 只還原 volume 內檔案的擁有者，volume 根目錄仍屬容器內 root（0:0）：改回容器內執行身分，否則 step 無法在 /tls 寫入續簽後的憑證

（nexus-data 為 200（Nexus），nexus-tls 與 nexus-step 為 1000（nginx 與 step）；只改根目錄，不用 -R，保留匯入的檔案擁有者）

```bash
podman unshare chown 200:200 "$(podman volume inspect nexus-data --format '{{.Mountpoint}}')"
for v in nexus-tls nexus-step; do podman unshare chown 1000:1000 "$(podman volume inspect $v --format '{{.Mountpoint}}')"; done
for v in nexus-data nexus-tls nexus-step; do echo "$v: $(podman unshare stat -c '%u:%g %a' "$(podman volume inspect $v --format '{{.Mountpoint}}')")"; done
podman unshare ls -ln "$(podman volume inspect nexus-tls --format '{{.Mountpoint}}')"
```

## 5. 家目錄的 Root CA（公開資料，本機 curl 驗證用）不在備份內，從還原的 nexus-step volume 取回

```bash
podman unshare cp "$(podman volume inspect nexus-step --format '{{.Mountpoint}}')/certs/root_ca.crt" ~/root_ca.crt
ls -l ~/root_ca.crt
```

## 6. 放回 Pod YAML、三個 ConfigMap、Quadlet 單元與 containers.conf（log driver 與大小上限）

```bash
install -d -m 0700 ~/.config/containers/systemd
cp -p "$B"/nexus.yaml "$B"/nexus-config.yaml "$B"/nexus-nginx-main.yaml "$B"/nexus-nginx-site.yaml "$B"/nexus.kube ~/.config/containers/systemd/
cp -p "$B"/containers.conf ~/.config/containers/containers.conf
ls -l ~/.config/containers/systemd ~/.config/containers/containers.conf
```

## 7. 重建備份中的所有 secret（備份檔 secret-&lt;名稱>.yaml 就是 kube Secret YAML，經 podman kube play 建立，內容不顯示）

```bash
for f in "$B"/secret-*.yaml; do n=$(basename "$f" .yaml); n=${n#secret-}; podman secret exists "$n" || podman kube play "$f"; done
podman secret ls
```

## 8. 先建立 Pod 但不啟動以產生 secret volume，再把金鑰檔擁有者改為 Nexus 的 UID 200（與第 6 章相同）

```bash
cd ~/.config/containers/systemd
podman kube play --start=false --configmap nexus-config.yaml --configmap nexus-nginx-main.yaml --configmap nexus-nginx-site.yaml nexus.yaml && podman kube down nexus.yaml
podman unshare chown -R 200:200 "$(podman volume inspect nexus-secrets-key --format '{{.Mountpoint}}')"
podman unshare ls -ln "$(podman volume inspect nexus-secrets-key --format '{{.Mountpoint}}')"
cd ~
```

## 9. 重新載入 systemd user 設定並啟動（Quadlet 由 nexus.kube 產生 nexus.service；映像檔不存在時會自動下載）

```bash
systemctl --user daemon-reload
systemctl --user start nexus.service
```

## 10. 等待 Nexus 啟動完成，確認服務與三個容器狀態

```bash
for i in $(seq 1 60); do grep -q 'Started SonatypeNexusRepositoryApplication' <<<"$(podman logs nexus-nexus 2>&1)" && break; sleep 5; done
systemctl --user --no-pager status nexus.service | sed -n 1,5p
podman ps --format '{{.Names}} {{.Status}}'
podman logs nexus-nexus 2>&1 | grep 'Started SonatypeNexusRepositoryApplication'
```

## 11. 確認各容器對自己的 volume 有寫入權限（step 續簽要寫 /tls，Nexus 要寫 /nexus-data）

```bash
podman exec nexus-step sh -c 'touch /tls/.write-test && rm /tls/.write-test && echo "step: /tls writable"'
podman exec nexus-nexus sh -c 'touch /nexus-data/.write-test && rm /nexus-data/.write-test && echo "nexus: /nexus-data writable"'
```

## 12. 備份檔內含 TLS 私鑰與 admin 密碼，還原完成後從 Nexus 主機刪除（離線保存的那份才是正本）

```bash
find "$B" -type f -exec shred -u {} +
rmdir "$B"
ls -la ~/backup
```
