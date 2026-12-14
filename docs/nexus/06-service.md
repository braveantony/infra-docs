---
title: "第 6 章 以 Pod YAML 定義服務並轉成 Quadlet 啟動"
sidebar_position: 6
---

# 第 6 章　以 Pod YAML 定義服務並轉成 Quadlet 啟動

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/06-service.sh`）。
:::

## 1. 設定 systemd user 環境變數

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
```

## 2. 撰寫 Pod YAML：一個 Pod、三個容器（nexus、nginx、step 續簽 sidecar），皆非 root、唯讀根檔案系統、移除所有 capabilities、禁止提權；啟動參數只寫在這裡

```bash
cat > ~/.config/containers/systemd/nexus.yaml <<'YAML'
apiVersion: v1
kind: Pod
metadata:
  name: nexus
spec:
  restartPolicy: Always
  # 與 nginx 共用行程空間：step 續簽後才能用 pid 檔對 nginx 主程序送 SIGHUP
  shareProcessNamespace: true
  containers:
  - name: nexus
    image: docker.io/sonatype/nexus3:3.99.2
    env:
    - name: INSTALL4J_ADD_VM_PARAMS
      value: "-Xms2703m -Xmx2703m -XX:MaxDirectMemorySize=2703m -Djava.util.prefs.userRoot=/nexus-data/javaprefs"
    securityContext:
      runAsUser: 200
      runAsGroup: 200
      readOnlyRootFilesystem: true
      allowPrivilegeEscalation: false
      capabilities:
        drop: ["ALL"]
    volumeMounts:
    - {name: data, mountPath: /nexus-data}
    - {name: nexus-config, mountPath: /nexus-data/etc/nexus.properties, subPath: nexus.properties, readOnly: true}
    - {name: nexus-config, mountPath: /nexus-data/etc/logback/logback.xml, subPath: logback.xml, readOnly: true}
    - {name: secrets-key, mountPath: /nexus-secrets, readOnly: true}
    - {name: tmp, mountPath: /tmp}
  - name: nginx
    image: docker.io/nginxinc/nginx-unprivileged:1.31.2-alpine
    command: ["nginx"]
    args: ["-g", "daemon off;", "-c", "/etc/nginx-main/nginx.conf"]
    ports:
    - containerPort: 8443
      hostPort: 443
    securityContext:
      # 與 step sidecar 同為 UID 1000：同一使用者才能送訊號給 nginx，也才讀得到 0600 的私鑰
      runAsUser: 1000
      runAsGroup: 1000
      readOnlyRootFilesystem: true
      allowPrivilegeEscalation: false
      capabilities:
        drop: ["ALL"]
    volumeMounts:
    - {name: nginx-main, mountPath: /etc/nginx-main, readOnly: true}
    - {name: nginx-site, mountPath: /etc/nginx-site, readOnly: true}
    - {name: tls, mountPath: /tls, readOnly: true}
    - {name: run-nginx, mountPath: /run/nginx}
    - {name: nginx-tmp, mountPath: /tmp}
  - name: step
    image: docker.io/smallstep/step-cli:0.31.0
    command: ["step"]
    args: ["ca", "renew", "--daemon", "--force", "--pid-file", "/run/nginx/nginx.pid", "/tls/snexus.crt", "/tls/snexus.key"]
    securityContext:
      runAsUser: 1000
      runAsGroup: 1000
      readOnlyRootFilesystem: true
      allowPrivilegeEscalation: false
      capabilities:
        drop: ["ALL"]
    volumeMounts:
    - {name: step, mountPath: /home/step, readOnly: true}
    - {name: tls, mountPath: /tls}
    - {name: run-nginx, mountPath: /run/nginx, readOnly: true}
    - {name: step-tmp, mountPath: /tmp}
  volumes:
  - name: data
    persistentVolumeClaim: {claimName: nexus-data}
  - name: nexus-config
    configMap: {name: nexus-config}
  - name: secrets-key
    secret: {secretName: nexus-secrets-key, defaultMode: 0400}
  - name: nginx-main
    configMap: {name: nexus-nginx-main}
  - name: nginx-site
    configMap: {name: nexus-nginx-site}
  - name: tls
    persistentVolumeClaim: {claimName: nexus-tls}
  - name: step
    persistentVolumeClaim: {claimName: nexus-step}
  - name: tmp
    emptyDir: {}
  - name: nginx-tmp
    emptyDir: {}
  - name: step-tmp
    emptyDir: {}
  - name: run-nginx
    emptyDir: {}
YAML
```

## 3. 用 podlet 把 Pod YAML 轉成 Quadlet .kube 單元（含 [Install] WantedBy=default.target，開機自動啟動；重跑時覆寫既有單元並略過同名 service 檢查）

```bash
cd ~/.config/containers/systemd
podlet --unit-directory --name nexus --install --skip-services-check --overwrite podman kube play --configmap nexus-config.yaml,nexus-nginx-main.yaml,nexus-nginx-site.yaml nexus.yaml
cat nexus.kube
```

## 4. 先建立 Pod 但不啟動，讓 podman 產生 secret 與 ConfigMap 的 volume（若服務已在跑則先停止）

```bash
systemctl --user stop nexus.service || true
podman kube play --start=false --configmap nexus-config.yaml --configmap nexus-nginx-main.yaml --configmap nexus-nginx-site.yaml nexus.yaml && podman kube down nexus.yaml
```

## 5. podman 建立的 secret volume 檔案屬於容器內 root（0400），Nexus（UID 200）讀不到：擁有者改為 200，權限維持 0400；之後重啟擁有者會保留

```bash
podman unshare chown -R 200:200 "$(podman volume inspect nexus-secrets-key --format '{{.Mountpoint}}')"
podman unshare ls -ln "$(podman volume inspect nexus-secrets-key --format '{{.Mountpoint}}')"
```

## 6. 重新載入 systemd user 設定，啟動 nexus 服務

```bash
systemctl --user daemon-reload
systemctl --user start nexus.service
```

## 7. 等待 Nexus 啟動完成（首次啟動約 30 到 90 秒），確認服務與三個容器狀態

```bash
for i in $(seq 1 60); do grep -q 'Started SonatypeNexusRepositoryApplication' <<<"$(podman logs nexus-nexus 2>&1)" && break; sleep 5; done
systemctl --user --no-pager status nexus.service | sed -n 1,5p
podman ps --format '{{.Names}} {{.Status}}'
```

## 8. 檢查各容器日誌：Nexus 啟動完成、nginx 設定載入、step 續簽程序已啟動

```bash
podman logs nexus-nexus 2>&1 | grep 'Started SonatypeNexusRepositoryApplication'
podman logs nexus-nginx 2>&1 | tail -n 5
podman logs nexus-step 2>&1 | tail -n 5
```
