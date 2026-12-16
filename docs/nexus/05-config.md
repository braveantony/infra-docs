---
title: "第 5 章 準備資料 volume 與設定檔"
sidebar_position: 5
---

# 第 5 章　準備資料 volume 與設定檔

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/05-config.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 準備 podman 執行環境，並下載 Nexus 與 nginx image

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
podman pull docker.io/sonatype/nexus3:3.99.2
podman pull docker.io/nginxinc/nginx-unprivileged:1.31.2-alpine
```

- `export XDG_RUNTIME_DIR=/run/user/$(id -u)`：systemd user 環境變數
- `docker.io/sonatype/nexus3:3.99.2`、`docker.io/nginxinc/nginx-unprivileged:1.31.2-alpine`：固定版本的 image；nginx-unprivileged 以非 root 執行

## 2. 讓 container log 存成檔案並限制大小


nexus 是系統帳號，journald 不會替它分出可自行讀取的日誌


```bash
mkdir -p ~/.config/containers/systemd
printf '[containers]\nlog_driver = "k8s-file"\nlog_size_max = 10485760\n' \
  > ~/.config/containers/containers.conf
cat ~/.config/containers/containers.conf
```

- `mkdir -p ~/.config/containers/systemd`：建立之後存放 ConfigMap 與 Quadlet 單元的目錄
- `log_driver = "k8s-file"`：container log 改存檔案
- `log_size_max = 10485760`：單一 container 的 log 上限 10 MiB
- `~/.config/containers/containers.conf`：nexus 帳號自己的 podman 設定檔

## 3. 建立 Nexus 資料 volume，讓 container 內的 Nexus 可以寫入

```bash
podman volume exists nexus-data || podman volume create nexus-data
D=$(podman volume inspect nexus-data --format '{{.Mountpoint}}')
podman unshare sh -c "mkdir -p $D/etc/logback && chown 200:200 $D $D/etc $D/etc/logback"
podman unshare ls -ln "$D" "$D/etc"
```

- `podman volume exists nexus-data ||`：已存在就略過
- `mkdir -p $D/etc/logback`：預先建好會掛載設定檔的 etc/logback 目錄，避免由 root 建立後 Nexus 寫不進去
- `chown 200:200 $D $D/etc $D/etc/logback`：擁有者改成 container 內的 nexus 使用者（UID 200）
- `podman unshare sh -c`：在 user namespace 內執行，UID 200 才會對應到正確的主機 subuid

## 4. 產生 Nexus 專屬的 secret 加密金鑰，取代每套 Nexus 都相同的公開預設金鑰


Nexus 用它加密存進資料庫的 proxy 帳密、LDAP、SMTP 等密碼；不設定時健康檢查顯示 Default Secret Encryption Key: Unhealthy


Nexus 第一次啟動時就帶著這把金鑰，就不需要另外執行 re-encrypt；之後每次啟動都需要它，備份必須包含它（附錄 C）


```bash
podman secret exists nexus-secrets-key || {
  K=$(head -c 32 /dev/urandom | base64 -w0)
  printf \
    'apiVersion: v1\nkind: Secret\nmetadata:\n  name: nexus-secrets-key\ndata:\n  nexus-secrets.json: %s\n' \
    "$(printf '{"active":"nexus-key-1","keys":[{"id":"nexus-key-1","key":"%s"}]}' "$K" | base64 -w0)" \
    | podman kube play -
  unset K
}
podman secret ls
```

- `podman secret exists nexus-secrets-key ||`：已存在時不重新產生（換掉金鑰會讓既有加密資料無法解開）
- `head -c 32 /dev/urandom | base64 -w0`：32 bytes 亂數金鑰，只存在 shell 變數 K
- `{"active":"nexus-key-1","keys":[...]}`：金鑰檔為 JSON，active 指定使用中的金鑰 id
- `kind: Secret` 與 `nexus-secrets.json: %s`：包成 kube Secret YAML，secret 內的檔名為 nexus-secrets.json
- `podman kube play -`：從管線讀入，建立 podman secret「nexus-secrets-key」，金鑰不落地也不顯示
- `unset K`：清除變數
- `podman secret ls`：只列出名稱，不顯示內容

## 5. 產生 Nexus 主設定的 ConfigMap

```bash
{
  printf \
    'apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: nexus-config\ndata:\n  nexus.properties: |\n    application-host=127.0.0.1\n    application-port=8081\n    nexus.secrets.file=/nexus-secrets/nexus-secrets.json\n  logback.xml: |\n'
  podman run --rm --entrypoint cat \
    docker.io/sonatype/nexus3:3.99.2 /opt/sonatype/nexus/etc/logback/logback.xml \
    | sed 's#<maxHistory>90</maxHistory>#<maxHistory>30</maxHistory>#' \
    | sed 's/^/    /'
} > ~/.config/containers/systemd/nexus-config.yaml
grep -c '<maxHistory>30<' ~/.config/containers/systemd/nexus-config.yaml
grep -c '<maxHistory>90<' ~/.config/containers/systemd/nexus-config.yaml || true
```

- `name: nexus-config`：ConfigMap 名稱，內含 nexus.properties 與 logback.xml
- `application-host=127.0.0.1`、`application-port=8081`：Nexus 只聽本機 127.0.0.1:8081，對外由 nginx 負責
- `nexus.secrets.file=/nexus-secrets/nexus-secrets.json`：金鑰檔路徑；ConfigMap 只放路徑，不放金鑰
- `podman run --rm --entrypoint cat ... /opt/sonatype/nexus/etc/logback/logback.xml`：從 image 取出原本的 logback.xml
- `sed 's#<maxHistory>90</maxHistory>#<maxHistory>30</maxHistory>#'`：只把 log 保留天數 maxHistory 由 90 改為 30
- `sed 's/^/    /'`：每行縮排 4 格，放進 YAML 的區塊字串
- `> ~/.config/containers/systemd/nexus-config.yaml`：輸出的 ConfigMap 檔
- `grep -c '<maxHistory>30<'`、`grep -c '<maxHistory>90<' || true`：確認已改成 30、不再有 90（計數為 0 時 grep 回傳非 0，`|| true` 讓步驟繼續）

## 6. 產生 nginx 主設定的 ConfigMap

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

- `name: nexus-nginx-main`：ConfigMap 名稱，內含 nginx.conf
- `worker_processes 1`：只開一個 worker 行程
- `pid /run/nginx/nginx.pid`：pid 檔位置
- `error_log /dev/stderr`、`access_log /dev/stdout`：log 輸出到 container 的標準輸出，由 podman 收集
- `*_temp_path /tmp/...`：暫存路徑都放在 /tmp
- `include /etc/nginx-site/*.conf`：引用另一個唯讀 volume 內的站台設定

## 7. 產生 nginx 站台設定的 ConfigMap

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

- `name: nexus-nginx-site`：ConfigMap 名稱，內含 site.conf
- `listen 8443 ssl`、`http2 on`：container 內聽 8443，啟用 TLS 與 HTTP/2
- `ssl_certificate /tls/snexus.crt`、`ssl_certificate_key /tls/snexus.key`：TLS 憑證與私鑰路徑（第 4 章申請）
- `ssl_protocols TLSv1.2 TLSv1.3`：只允許 TLS 1.2 與 1.3
- `server_name nexus.example.internal`：主站台；`client_max_body_size 1g` 上傳大小上限，`proxy_pass http://127.0.0.1:8081` 反向代理到 Nexus
- `server_name dockerhub.nexus.example.internal`：第二個站台，`proxy_pass http://127.0.0.1:8082` 轉到 Docker Hub proxy 的 connector（第 10 章建立）；Docker client 要求 /v2/ 在網址根目錄，所以用獨立主機名稱
- `client_max_body_size 0`：第二個站台不限制請求大小
- `proxy_set_header Host / X-Real-IP / X-Forwarded-For / X-Forwarded-Proto https`：把原始主機名稱、來源 IP 與 https 協定傳給 Nexus
- `proxy_request_buffering off`、`proxy_buffering off`：請求與回應直接串流，不先暫存
- `proxy_read_timeout 300s`、`900s`：等待 Nexus 回應的逾時

## 8. 確認三個 ConfigMap 檔案

```bash
ls -l ~/.config/containers/systemd/
```
