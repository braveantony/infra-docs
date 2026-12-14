---
title: "第 5 章 準備資料 volume 與設定檔（ConfigMap）"
sidebar_position: 5
---

# 第 5 章　準備資料 volume 與設定檔（ConfigMap）

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/05-config.sh`）。
:::

## 1. 設定 systemd user 環境變數，並下載固定版本的 Nexus 與 nginx 映像檔

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
podman pull docker.io/sonatype/nexus3:3.99.2
podman pull docker.io/nginxinc/nginx-unprivileged:1.31.2-alpine
```

## 2. 設定容器 log 改存檔案（k8s-file），單一容器上限 10 MiB；nexus 是系統帳號，journald 不會替它分出可自行讀取的日誌

```bash
mkdir -p ~/.config/containers/systemd
printf '[containers]\nlog_driver = "k8s-file"\nlog_size_max = 10485760\n' > ~/.config/containers/containers.conf
cat ~/.config/containers/containers.conf
```

## 3. 建立 Nexus 資料 volume，擁有者改成容器內的 nexus 使用者（UID 200）；預先建好會掛載設定檔的 etc/logback 目錄，避免由 root 建立後 Nexus 寫不進去

```bash
podman volume exists nexus-data || podman volume create nexus-data
D=$(podman volume inspect nexus-data --format '{{.Mountpoint}}')
podman unshare sh -c "mkdir -p $D/etc/logback && chown 200:200 $D $D/etc $D/etc/logback"
podman unshare ls -ln "$D" "$D/etc"
```

## 4. 產生 Nexus 的 secret 加密金鑰（Nexus 用它加密存進資料庫的 proxy 帳密、LDAP、SMTP 等密碼；不設定則使用每套 Nexus 都相同的公開預設金鑰，健康檢查顯示 Default Secret Encryption Key: Unhealthy）


金鑰檔為 JSON（active 指定使用中的金鑰 id），存成 podman secret「nexus-secrets-key」，經管線傳遞、不落地也不顯示；已存在時不重新產生（換掉金鑰會讓既有加密資料無法解開）


Nexus 第一次啟動時就帶著這把金鑰，就不需要另外執行 re-encrypt；之後每次啟動都需要它，備份必須包含它（附錄 C）


```bash
podman secret exists nexus-secrets-key || { K=$(head -c 32 /dev/urandom | base64 -w0); printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: nexus-secrets-key\ndata:\n  nexus-secrets.json: %s\n' "$(printf '{"active":"nexus-key-1","keys":[{"id":"nexus-key-1","key":"%s"}]}' "$K" | base64 -w0)" | podman kube play -; unset K; }
podman secret ls
```

## 5. 建立 Nexus 主設定檔的 ConfigMap：nexus.properties（只聽本機 127.0.0.1:8081，指定金鑰檔路徑；ConfigMap 只放路徑，不放金鑰）與 logback.xml（取自映像檔，只把 log 保留天數 maxHistory 由 90 改為 30）

```bash
{ printf 'apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: nexus-config\ndata:\n  nexus.properties: |\n    application-host=127.0.0.1\n    application-port=8081\n    nexus.secrets.file=/nexus-secrets/nexus-secrets.json\n  logback.xml: |\n'
  podman run --rm --entrypoint cat docker.io/sonatype/nexus3:3.99.2 /opt/sonatype/nexus/etc/logback/logback.xml | sed 's#<maxHistory>90</maxHistory>#<maxHistory>30</maxHistory>#' | sed 's/^/    /'; } > ~/.config/containers/systemd/nexus-config.yaml
grep -c '<maxHistory>30<' ~/.config/containers/systemd/nexus-config.yaml
grep -c '<maxHistory>90<' ~/.config/containers/systemd/nexus-config.yaml || true
```

## 6. 建立 nginx 主設定檔的 ConfigMap（變動少）：行程、log、暫存路徑與 pid 檔位置，並引用另一個唯讀 volume 內的站台設定

```bash
cat > ~/.config/containers/systemd/nexus-nginx-main.yaml <<'YAML'
apiVersion: v1
kind: ConfigMap
metadata:
  name: nexus-nginx-main
data:
  nginx.conf: |
    worker_processes 1;
    pid /run/nginx/nginx.pid;
    error_log /dev/stderr notice;
    events { worker_connections 1024; }
    http {
      access_log /dev/stdout;
      client_body_temp_path /tmp/client_temp;
      proxy_temp_path /tmp/proxy_temp;
      fastcgi_temp_path /tmp/fastcgi_temp;
      uwsgi_temp_path /tmp/uwsgi_temp;
      scgi_temp_path /tmp/scgi_temp;
      include /etc/nginx-site/*.conf;
    }
YAML
```

## 7. 建立 nginx 站台設定的 ConfigMap（經常變動，獨立 volume，可不重啟套用）：TLS 憑證路徑、上傳大小上限與反向代理到 127.0.0.1:8081；


第二個站台 dockerhub.nexus.example.internal 轉到 Docker Hub proxy 的 connector 127.0.0.1:8082（第 10 章建立；Docker client 要求 /v2/ 在網址根目錄，所以用獨立主機名稱）


```bash
cat > ~/.config/containers/systemd/nexus-nginx-site.yaml <<'YAML'
apiVersion: v1
kind: ConfigMap
metadata:
  name: nexus-nginx-site
data:
  site.conf: |
    server {
      listen 8443 ssl;
      http2 on;
      server_name nexus.example.internal;
      ssl_certificate /tls/snexus.crt;
      ssl_certificate_key /tls/snexus.key;
      ssl_protocols TLSv1.2 TLSv1.3;
      client_max_body_size 1g;
      location / {
        proxy_pass http://127.0.0.1:8081;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
        proxy_request_buffering off;
        proxy_read_timeout 300s;
      }
    }
    server {
      listen 8443 ssl;
      http2 on;
      server_name dockerhub.nexus.example.internal;
      ssl_certificate /tls/snexus.crt;
      ssl_certificate_key /tls/snexus.key;
      ssl_protocols TLSv1.2 TLSv1.3;
      client_max_body_size 0;
      location / {
        proxy_pass http://127.0.0.1:8082;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
        proxy_request_buffering off;
        proxy_buffering off;
        proxy_read_timeout 900s;
      }
    }
YAML
```

## 8. 確認三個 ConfigMap 檔案

```bash
ls -l ~/.config/containers/systemd/
```
