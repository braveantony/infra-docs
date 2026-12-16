---
title: "附錄 A 修改 nginx 站台設定"
sidebar_position: 13
---

# 附錄 A　修改 nginx 站台設定

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/90-config-change-nginx.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 修改前先備份站台設定，並記下 nginx container 的啟動時間


設定檢查通過才送 SIGHUP 重新載入，不重啟服務


```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
cd ~/.config/containers/systemd
T0=$(podman inspect nexus-nginx --format '{{.State.StartedAt}}'); echo "StartedAt before: $T0"
cp -p nexus-nginx-site.yaml nexus-nginx-site.yaml.$(date +%Y%m%d%H%M%S)
```

- `export XDG_RUNTIME_DIR=/run/user/$(id -u)`：systemd user 環境變數，podman 與 systemctl --user 需要
- `T0=$(podman inspect nexus-nginx --format '{{.State.StartedAt}}')`：nginx container 的啟動時間，第 7 步用來證明 container 沒有重啟
- `cp -p nexus-nginx-site.yaml nexus-nginx-site.yaml.$(date +%Y%m%d%H%M%S)`：備份目前的 ConfigMap，檔名加上時間，保留權限與時間戳記

## 2. 取出目前的站台設定成為可編輯的檔案，並顯示目前生效的值

```bash
awk '/^  site.conf: \|/{f=1;next} f{sub(/^    /,"");print}' nexus-nginx-site.yaml > site.conf.edit
podman exec nexus-nginx nginx -T -c /etc/nginx-main/nginx.conf 2>/dev/null \
  | grep client_max_body_size
```

- `awk '/^  site.conf: \|/{f=1;next} f{sub(/^    /,"");print}'`：從 ConfigMap 的 `site.conf: |` 下一行開始輸出，去掉 4 格縮排，存成 site.conf.edit
- `podman exec nexus-nginx nginx -T -c /etc/nginx-main/nginx.conf`：印出執行中 nginx 的完整生效設定
- `grep client_max_body_size`：只看上傳大小上限

## 3. 定義設定檢查函式，在不影響執行中 nginx 的情況下檢查候選設定

```bash
ngx_check() {
  podman volume rm -f nexus-site-check >/dev/null
  podman volume create nexus-site-check >/dev/null
  podman unshare cp "$1" \
    "$(podman volume inspect nexus-site-check --format '{{.Mountpoint}}')/site.conf"
  podman run --rm --user 1000:1000 --read-only --cap-drop=ALL --security-opt=no-new-privileges \
    --tmpfs /tmp --tmpfs /run/nginx --entrypoint nginx -v nexus-nginx-main:/etc/nginx-main:ro \
    -v nexus-site-check:/etc/nginx-site:ro \
    -v nexus-tls:/tls:ro docker.io/nginxinc/nginx-unprivileged:1.31.2-alpine -t \
    -c /etc/nginx-main/nginx.conf
}
```

- `ngx_check <檔案>`：把候選設定放進暫時 volume 後執行 `nginx -t`
- `nexus-site-check`：暫時 volume，每次先刪除再建立，只放候選的 site.conf
- `--user 1000:1000 --read-only --cap-drop=ALL --security-opt=no-new-privileges`：與正式 nginx 相同的非 root、唯讀根檔案系統與最小權限
- `--tmpfs /tmp --tmpfs /run/nginx`：根檔案系統唯讀，暫存與 pid 目錄改用 tmpfs
- `-v nexus-nginx-main:/etc/nginx-main:ro -v nexus-site-check:/etc/nginx-site:ro -v nexus-tls:/tls:ro`：同一份主設定、候選站台設定與憑證，全部唯讀
- `--entrypoint nginx ... -t -c /etc/nginx-main/nginx.conf`：用同一個 nginx image 只做設定檢查，不啟動服務

## 4. 對照組：證明寫錯的設定會在檢查階段被擋下，不會進到重新載入

```bash
sed 's/client_max_body_size/client_max_body_sizee/' site.conf.edit > site.conf.bad
if ngx_check site.conf.bad; then
  echo "FAIL: broken config passed the check"
  exit 1
else
  echo "PASS: broken config rejected by nginx -t, reload not triggered"
fi
podman exec nexus-nginx nginx -T -c /etc/nginx-main/nginx.conf 2>/dev/null \
  | grep client_max_body_size
```

- `sed 's/client_max_body_size/client_max_body_sizee/'`：故意把指令名稱多打一個 e，存成 site.conf.bad
- `if ngx_check site.conf.bad`：錯誤設定竟然通過檢查就 FAIL 並中止
- `nginx -T ... | grep client_max_body_size`：確認執行中的 nginx 不受影響，仍是原本的值

## 5. 修改設定，並先檢查

```bash
sed -i 's/client_max_body_size 1g;/client_max_body_size 2g;/' site.conf.edit
ngx_check site.conf.edit
```

- `sed -i 's/client_max_body_size 1g;/client_max_body_size 2g;/'`：範例，上傳大小上限由 1g 改為 2g
- `ngx_check site.conf.edit`：檢查失敗就停在這裡，不會套用

## 6. 檢查通過後才套用，讓 nginx 不重啟就載入新設定

```bash
{
  printf \
    'apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: nexus-nginx-site\ndata:\n  site.conf: |\n'
  sed 's/^/    /' site.conf.edit
} > nexus-nginx-site.yaml
podman unshare cp site.conf.edit \
  "$(podman volume inspect nexus-nginx-site --format '{{.Mountpoint}}')/site.conf"
podman exec nexus-nginx nginx -t -c /etc/nginx-main/nginx.conf
podman kill --signal HUP nexus-nginx
sleep 3
podman logs --since 30s nexus-nginx 2>&1 | grep -E 'SIGHUP|reconfiguring|gracefully' | tail -n 5
```

- `> nexus-nginx-site.yaml`：先更新 ConfigMap 檔，之後重建 pod 時才不會被舊內容蓋回
- `podman unshare cp site.conf.edit ".../site.conf"`：再把新檔寫進執行中的 ConfigMap volume
- `podman exec nexus-nginx nginx -t`：在執行中的 container 內再檢查一次
- `podman kill --signal HUP nexus-nginx`：送 SIGHUP，nginx 重新載入設定
- `podman logs --since 30s ... | grep -E 'SIGHUP|reconfiguring|gracefully'`：從最近 30 秒的 log 確認 nginx 收到訊號並重新載入

## 7. 確認新設定生效、nginx container 沒有重啟，HTTPS 連線正常

```bash
podman exec nexus-nginx nginx -T -c /etc/nginx-main/nginx.conf 2>/dev/null \
  | grep client_max_body_size
T1=$(podman inspect nexus-nginx --format '{{.State.StartedAt}}'); echo "StartedAt after:  $T1"
curl -s --cacert ~/root_ca.crt -o /dev/null \
  -w 'HTTP %{http_code}\n' https://nexus.example.internal/service/rest/v1/status
if [ "$T0" = "$T1" ] \
  && grep -q 'client_max_body_size 2g' <<<"$(podman exec nexus-nginx nginx -T -c /etc/nginx-main/nginx.conf 2>/dev/null)"; then
  echo "PASS: SIGHUP applied the new setting without restarting the container"
else
  echo "FAIL"
  exit 1
fi
```

- `T1`：重新讀取啟動時間，與 `T0` 相同代表 container 沒有重啟
- `curl ... /service/rest/v1/status`：經 HTTPS 存取 Nexus 狀態 API
- `[ "$T0" = "$T1" ] && grep -q 'client_max_body_size 2g'`：兩個條件都成立才 PASS，否則 FAIL 並中止

## 8. 清除暫存檔與暫時 volume

```bash
rm -f site.conf.edit site.conf.bad
podman volume rm nexus-site-check
```
