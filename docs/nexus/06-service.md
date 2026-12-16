---
title: "第 6 章 啟動 Nexus 服務"
sidebar_position: 6
---

# 第 6 章　啟動 Nexus 服務

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/06-service.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 準備 podman 與 systemctl --user 的執行環境

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
```

- `export XDG_RUNTIME_DIR=/run/user/$(id -u)`：systemd user 環境變數，podman 與 systemctl --user 需要

## 2. 撰寫 Pod YAML，定義 Nexus 服務的三個 container；啟動參數只寫在這裡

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

- `containers`：nexus、nginx 與 step 續簽 sidecar 三個 container
- `securityContext`：三個 container 皆非 root（`runAsUser`/`runAsGroup`）、`readOnlyRootFilesystem: true` 唯讀根檔案系統、`capabilities.drop: ["ALL"]` 移除所有 capabilities、`allowPrivilegeEscalation: false` 禁止提權
- `restartPolicy: Always`：container 結束時自動重新啟動
- `shareProcessNamespace: true`：container 共用行程空間，step 續簽後才能用 pid 檔對 nginx 主程序送 SIGHUP
- `INSTALL4J_ADD_VM_PARAMS`：Nexus 的 JVM 參數；`-Xms`/`-Xmx`/`-XX:MaxDirectMemorySize` 皆 2703m，`-Djava.util.prefs.userRoot=/nexus-data/javaprefs` 把 Java preferences 放在可寫的資料 volume
- `subPath: nexus.properties`、`subPath: logback.xml`：只把 ConfigMap 的單一檔案唯讀掛到 Nexus 的設定位置
- `secret: {secretName: nexus-secrets-key, defaultMode: 0400}`：加密金鑰檔掛在 /nexus-secrets，權限 0400
- `command: ["nginx"]`、`args: ["-g", "daemon off;", "-c", "/etc/nginx-main/nginx.conf"]`：nginx 在前景執行，使用 ConfigMap 的主設定
- `containerPort: 8443`、`hostPort: 443`：主機的 443 對應到 nginx 的 8443
- `runAsUser: 1000`（nginx 與 step）：同一使用者才能送訊號給 nginx，也才讀得到 0600 的私鑰
- `step ca renew --daemon --force --pid-file /run/nginx/nginx.pid /tls/snexus.crt /tls/snexus.key`：常駐並在憑證到期前自動續簽，覆寫原檔，續簽後依 pid 檔通知 nginx 重新載入
- `run-nginx`：nginx 寫 pid 檔的 emptyDir，step 以唯讀掛載同一個目錄讀取 pid
- `persistentVolumeClaim: {claimName: ...}`：對應 podman 的 named volume（nexus-data、nexus-tls、nexus-step）
- `emptyDir: {}`：根檔案系統唯讀，/tmp 等需要寫入的目錄改用暫存 volume

## 3. 把 Pod YAML 轉成開機自動啟動的 Quadlet 單元

```bash
cd ~/.config/containers/systemd
podlet --unit-directory --name nexus --install --skip-services-check --overwrite podman kube play \
  --configmap nexus-config.yaml,nexus-nginx-main.yaml,nexus-nginx-site.yaml nexus.yaml
printf '\n[Service]\nRestart=always\n' >> nexus.kube
cat nexus.kube
```

- `--unit-directory`：把單元檔寫進 Quadlet 單元目錄，不只印在畫面上
- `--name nexus`：單元名稱，產生 nexus.kube，systemd 服務名稱為 nexus.service
- `--install`：加入 [Install] WantedBy=default.target，開機自動啟動
- `--skip-services-check`：略過同名 service 已存在的檢查，重跑時才不會失敗
- `--overwrite`：覆寫既有單元
- `podman kube play --configmap nexus-config.yaml,nexus-nginx-main.yaml,nexus-nginx-site.yaml nexus.yaml`：要轉換的指令，Pod YAML 加上三個 ConfigMap
- `[Service] Restart=always`：Pod 異常結束時，systemd 自動重新啟動 nexus.service；手動 `systemctl --user stop` 不受影響
- Pod YAML 的 `restartPolicy: Always` 只會重啟單一 container，整個 Pod 結束時要靠這一行

## 4. 先建立一次 Pod 但不啟動，讓 podman 產生 secret 與 ConfigMap 的 volume

```bash
systemctl --user stop nexus.service || true
podman kube play --start=false --configmap nexus-config.yaml --configmap nexus-nginx-main.yaml \
  --configmap nexus-nginx-site.yaml nexus.yaml \
  && podman kube down nexus.yaml
```

- `systemctl --user stop nexus.service || true`：服務若已在跑則先停止，沒在跑也不報錯
- `--start=false`：只建立 Pod 與 volume，不啟動 container
- `--configmap ...`：三個 ConfigMap 各自指定一次
- `podman kube down nexus.yaml`：移除剛建立的 Pod，volume 保留

## 5. 讓 Nexus 讀得到 secret 加密金鑰檔

```bash
podman unshare chown \
  -R 200:200 "$(podman volume inspect nexus-secrets-key --format '{{.Mountpoint}}')"
podman unshare ls -ln "$(podman volume inspect nexus-secrets-key --format '{{.Mountpoint}}')"
```

- `podman unshare chown -R 200:200`：podman 建立的 secret volume 檔案屬於 container 內 root（0400），Nexus（UID 200）讀不到；擁有者改為 200，權限維持 0400，之後重啟擁有者會保留
- `podman unshare ls -ln`：確認擁有者與權限

## 6. 啟動 nexus 服務

```bash
systemctl --user daemon-reload
systemctl --user start nexus.service
```

- `daemon-reload`：重新載入 systemd user 設定，Quadlet 由 nexus.kube 產生 nexus.service

## 7. 等待 Nexus 啟動完成，確認服務與三個 container 狀態

```bash
for i in $(seq 1 60); do
  grep -q 'Started SonatypeNexusRepositoryApplication' <<<"$(podman logs nexus-nexus 2>&1)" && break
  sleep 5
done
systemctl --user --no-pager status nexus.service | sed -n 1,5p
podman ps --format '{{.Names}} {{.Status}}'
```

- `for i in $(seq 1 60) ... sleep 5`：每 5 秒檢查一次，最多 5 分鐘；首次啟動約 30 到 90 秒
- `grep -q 'Started SonatypeNexusRepositoryApplication' <<<"$(podman logs nexus-nexus 2>&1)"`：Nexus log 出現這行代表啟動完成
- `sed -n 1,5p`：只看服務狀態的前 5 行
- `podman ps --format '{{.Names}} {{.Status}}'`：列出 container 名稱與狀態

## 8. 檢查各 container 日誌：Nexus 啟動完成、nginx 設定載入、step 續簽程序已啟動

```bash
podman logs nexus-nexus 2>&1 | grep 'Started SonatypeNexusRepositoryApplication'
podman logs nexus-nginx 2>&1 | tail -n 5
podman logs nexus-step 2>&1 | tail -n 5
```

- `tail -n 5`：nginx 與 step 只看最後 5 行
