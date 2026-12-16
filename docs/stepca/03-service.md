---
title: "第 3 章 啟動 Step CA 服務"
sidebar_position: 3
---

# 第 3 章　啟動 Step CA 服務

:::info 執行位置
主機 `10.0.0.3`，身分 `stepca`。本頁指令與 Step CA 驗證時錄影執行的指令檔相同（`stepca/steps/03-service.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 設定 systemd user 環境變數

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
```

## 2. 讓 stepca 能自行讀取 container 日誌


stepca 是系統帳號，journald 不會替它分出可自行讀取的日誌，所以 container log 改存檔案


```bash
mkdir -p ~/.config/containers
printf '[containers]\nlog_driver = "k8s-file"\nlog_size_max = 10485760\n' \
  > ~/.config/containers/containers.conf
cat ~/.config/containers/containers.conf
```

- `~/.config/containers/containers.conf`：stepca 帳號自己的 podman 設定
- `log_driver = "k8s-file"`：container log 寫成檔案
- `log_size_max = 10485760`：單一 container log 上限 10 MiB

## 3. 撰寫 Pod YAML，集中定義 step-ca 的 image、啟動參數、權限與掛載

```bash
cat > ~/.config/containers/systemd/stepca.yaml <<'YAML'
apiVersion: v1
kind: Pod
metadata:
  name: stepca
spec:
  restartPolicy: Always
  containers:
  - name: step-ca
    image: docker.io/smallstep/step-ca:0.30.2
    command: ["/usr/local/bin/step-ca"]
    args: ["--password-file", "/home/step/secrets/password", "/home/step/config/ca.json"]
    ports:
    - containerPort: 9000
      hostPort: 9000
    securityContext:
      runAsUser: 1000
      runAsGroup: 1000
      readOnlyRootFilesystem: true
      allowPrivilegeEscalation: false
      capabilities:
        drop: ["ALL"]
        # 映像檔的 step-ca 執行檔帶有 file capability (setcap CAP_NET_BIND_SERVICE=+eip)，
        # 在禁止提權的情況下必須先持有此 capability 才能執行，否則 exec 會回報 Operation not permitted
        add: ["NET_BIND_SERVICE"]
    volumeMounts:
    - {name: config, mountPath: /home/step/config, readOnly: true}
    - {name: certs, mountPath: /home/step/certs, readOnly: true}
    - {name: secrets, mountPath: /home/step/secrets, readOnly: true}
    - {name: db, mountPath: /home/step/db}
    - {name: tmp, mountPath: /tmp}
  volumes:
  - name: config
    configMap: {name: stepca-config}
  - name: certs
    persistentVolumeClaim: {claimName: stepca-certs}
  - name: secrets
    secret: {secretName: stepca-secrets, defaultMode: 0400}
  - name: db
    persistentVolumeClaim: {claimName: stepca-db}
  - name: tmp
    emptyDir: {}
YAML
```

- `restartPolicy: Always`：container 結束後自動重啟
- `command`、`args`：啟動 step-ca，`--password-file` 指向 secret 裡的 CA 私鑰密碼，最後一個參數是 ca.json；啟動參數只寫在這裡
- `hostPort: 9000`：主機 9000 埠對應 container 9000 埠
- `runAsUser: 1000`、`runAsGroup: 1000`：以非 root 的 step 使用者執行
- `readOnlyRootFilesystem: true`：唯讀根檔案系統
- `allowPrivilegeEscalation: false`：禁止提權
- `drop: ["ALL"]`、`add: ["NET_BIND_SERVICE"]`：移除所有 capabilities，只加回 NET_BIND_SERVICE，原因寫在 YAML 的註解
- `config`：ConfigMap stepca-config，唯讀掛載
- `certs`：stepca-certs volume，唯讀掛載
- `secrets`：secret stepca-secrets，唯讀掛載，`defaultMode: 0400` 讓檔案只有擁有者可讀
- `db`：stepca-db volume，CA 資料庫，可寫
- `tmp`：`emptyDir`，根檔案系統唯讀時提供可寫的 /tmp

## 4. 把 Pod YAML 轉成 Quadlet 單元，交給 systemd 管理並開機自動啟動

```bash
cd ~/.config/containers/systemd
podlet --unit-directory --name stepca --install \
  --skip-services-check --overwrite \
  podman kube play --configmap stepca-configmap.yaml stepca.yaml
printf '\n[Service]\nRestart=always\n' >> stepca.kube
cat stepca.kube
```

- `--unit-directory`：產生的單元檔寫進 Quadlet 單元目錄，不只印在畫面上
- `--name stepca`：單元名稱，產生 stepca.kube
- `--install`：加上 `[Install] WantedBy=default.target`，開機自動啟動
- `--skip-services-check`：略過同名 service 檢查，重跑時不會因 stepca.service 已存在而失敗
- `--overwrite`：覆寫既有的單元檔
- `podman kube play --configmap stepca-configmap.yaml stepca.yaml`：要轉換的指令，啟動時帶入 ConfigMap
- `[Service] Restart=always`：Pod 異常結束時，systemd 自動重新啟動 stepca.service；手動 `systemctl --user stop` 不受影響
- Pod YAML 的 `restartPolicy: Always` 只會重啟單一 container，整個 Pod 結束時要靠這一行

## 5. 先建立 pod 但不啟動，讓 podman 產生 secret 與 ConfigMap 的 volume

```bash
systemctl --user stop stepca.service || true
podman pod exists stepca && podman kube down stepca.yaml
podman kube play --start=false --configmap stepca-configmap.yaml stepca.yaml \
  && podman kube down stepca.yaml
```

- `systemctl --user stop`、`podman pod exists stepca && podman kube down`：服務已在跑時，先停止並移除舊 pod
- `--start=false`：只建立 pod，不啟動 container
- `&& podman kube down stepca.yaml`：volume 產生後移除 pod，之後由 systemd 啟動

## 6. 讓 container 內的 step 使用者能讀取 secret 檔案

```bash
podman unshare chown -R 1000:1000 \
  "$(podman volume inspect stepca-secrets --format '{{.Mountpoint}}')"
```

- `podman unshare chown -R 1000:1000`：擁有者改成 container 內的 step（UID 1000）
- 權限維持 0400，只有執行身分可讀

## 7. 啟動 stepca 服務

```bash
systemctl --user daemon-reload
systemctl --user start stepca.service
```

- `daemon-reload`：讓 Quadlet 依 stepca.kube 產生 stepca.service

## 8. 確認服務狀態與 CA 日誌

```bash
sleep 5
systemctl --user --no-pager status stepca.service | sed -n 1,5p
podman logs stepca-step-ca 2>&1 | tail -15
```

- `sed -n 1,5p`：只看狀態的前 5 行
- `stepca-step-ca`：container 名稱，由 pod 名稱與 container 名稱組成

## 9. 取得 Root CA 的指紋，client 端 bootstrap 時要用

```bash
podman exec stepca-step-ca step certificate fingerprint /home/step/certs/root_ca.crt
```

- `step certificate fingerprint`：計算憑證的指紋
- `/home/step/certs/root_ca.crt`：Root CA 憑證

## 10. 確認實際執行狀態符合 Pod YAML 的安全規格

```bash
podman inspect stepca-step-ca \
  --format 'User={{.Config.User}} ReadOnlyRootfs={{.HostConfig.ReadonlyRootfs}} SecurityOpt={{.HostConfig.SecurityOpt}} CapDrop={{.HostConfig.CapDrop}} CapAdd={{.HostConfig.CapAdd}}'
podman top stepca-step-ca user huser capeff args
podman unshare ls -ln "$(podman volume inspect stepca-secrets --format '{{.Mountpoint}}')"
```

- `ReadOnlyRootfs`：唯讀根檔案系統
- `SecurityOpt`：應包含 `no-new-privileges`，container 內的程序不能提權
- `CapDrop`、`CapAdd`：只保留 NET_BIND_SERVICE
- `podman top ... user huser`：container 內 UID 1000 與它對應的主機 subuid
- `capeff`：程序實際生效的 capabilities
- `podman unshare ls -ln`：secret 檔案的擁有者與權限
