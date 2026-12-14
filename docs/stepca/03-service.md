---
title: "第 3 章 以 Pod YAML 定義服務並轉成 Quadlet 啟動"
sidebar_position: 3
---

# 第 3 章　以 Pod YAML 定義服務並轉成 Quadlet 啟動

:::info 執行位置
主機 `10.0.0.3`，身分 `stepca`。本頁指令與 Step CA 驗證時錄影執行的指令檔相同（`stepca/steps/03-service.sh`）。
:::

## 1. 設定 systemd user 環境變數

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
```

## 2. 設定容器 log 改存檔案（k8s-file），單一容器上限 10 MiB；stepca 是系統帳號，journald 不會替它分出可自行讀取的日誌

```bash
mkdir -p ~/.config/containers
printf '[containers]\nlog_driver = "k8s-file"\nlog_size_max = 10485760\n' > ~/.config/containers/containers.conf
cat ~/.config/containers/containers.conf
```

## 3. 撰寫 Pod YAML：非 root、唯讀根檔案系統、移除所有 capabilities 只加回 NET_BIND_SERVICE、禁止提權，啟動參數只寫在這裡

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

## 4. 用 podlet 把 Pod YAML 轉成 Quadlet .kube 單元（含 [Install] WantedBy=default.target，開機自動啟動；重跑時覆寫既有單元並略過同名 service 檢查）

```bash
cd ~/.config/containers/systemd
podlet --unit-directory --name stepca --install --skip-services-check --overwrite podman kube play --configmap stepca-configmap.yaml stepca.yaml
cat stepca.kube
```

## 5. 先建立 pod 但不啟動，讓 podman 產生 secret 與 ConfigMap 的 volume（若服務已在跑，先停止並移除舊 pod）

```bash
systemctl --user stop stepca.service || true
podman pod exists stepca && podman kube down stepca.yaml
podman kube play --start=false --configmap stepca-configmap.yaml stepca.yaml && podman kube down stepca.yaml
```

## 6. 把 secret volume 內檔案的擁有者改成容器內的 step（UID 1000），權限維持 0400，只有執行身分可讀

```bash
podman unshare chown -R 1000:1000 "$(podman volume inspect stepca-secrets --format '{{.Mountpoint}}')"
```

## 7. 重新載入 systemd user 設定，啟動 stepca 服務

```bash
systemctl --user daemon-reload
systemctl --user start stepca.service
```

## 8. 確認服務狀態與 CA 日誌

```bash
sleep 5
systemctl --user --no-pager status stepca.service | sed -n 1,5p
podman logs stepca-step-ca 2>&1 | tail -15
```

## 9. 顯示 Root CA 的指紋（client 端 bootstrap 時要用）

```bash
podman exec stepca-step-ca step certificate fingerprint /home/step/certs/root_ca.crt
```

## 10. 確認實際執行狀態符合規格：容器內 UID 1000 對應主機 subuid、唯讀根檔案系統、禁止提權、只保留 NET_BIND_SERVICE

```bash
podman inspect stepca-step-ca --format 'User={{.Config.User}} ReadOnlyRootfs={{.HostConfig.ReadonlyRootfs}} SecurityOpt={{.HostConfig.SecurityOpt}} CapDrop={{.HostConfig.CapDrop}} CapAdd={{.HostConfig.CapAdd}}'
podman top stepca-step-ca user huser capeff args
podman unshare ls -ln "$(podman volume inspect stepca-secrets --format '{{.Mountpoint}}')"
```
