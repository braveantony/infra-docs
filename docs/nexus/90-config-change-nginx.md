---
title: "附錄 A 附錄 A  修改 nginx 站台設定（檢查通過才 SIGHUP 重新載入，不重啟）"
sidebar_position: 11
---

# 附錄 A　附錄 A  修改 nginx 站台設定（檢查通過才 SIGHUP 重新載入，不重啟）

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/90-config-change-nginx.sh`）。
:::

## 1. 設定環境變數，備份目前的 ConfigMap，記錄 nginx 容器的啟動時間

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
cd ~/.config/containers/systemd
T0=$(podman inspect nexus-nginx --format '{{.State.StartedAt}}'); echo "StartedAt before: $T0"
cp -p nexus-nginx-site.yaml nexus-nginx-site.yaml.$(date +%Y%m%d%H%M%S)
```

## 2. 從 ConfigMap 取出目前的 site.conf 成為可編輯的檔案，顯示目前生效的上傳大小上限

```bash
awk '/^  site.conf: \|/{f=1;next} f{sub(/^    /,"");print}' nexus-nginx-site.yaml > site.conf.edit
podman exec nexus-nginx nginx -T -c /etc/nginx-main/nginx.conf 2>/dev/null | grep client_max_body_size
```

## 3. 定義檢查函式：把候選設定放進暫時 volume，用同一個 nginx 映像檔、同一份主設定與憑證執行 nginx -t（不影響執行中的 nginx）

```bash
ngx_check() { podman volume rm -f nexus-site-check >/dev/null; podman volume create nexus-site-check >/dev/null; podman unshare cp "$1" "$(podman volume inspect nexus-site-check --format '{{.Mountpoint}}')/site.conf"; podman run --rm --user 1000:1000 --read-only --cap-drop=ALL --security-opt=no-new-privileges --tmpfs /tmp --tmpfs /run/nginx --entrypoint nginx -v nexus-nginx-main:/etc/nginx-main:ro -v nexus-site-check:/etc/nginx-site:ro -v nexus-tls:/tls:ro docker.io/nginxinc/nginx-unprivileged:1.31.2-alpine -t -c /etc/nginx-main/nginx.conf; }
```

## 4. 對照組：寫錯的設定（指令名稱多一個 e）必須在檢查階段失敗，不會進到重新載入；執行中的 nginx 不受影響

```bash
sed 's/client_max_body_size/client_max_body_sizee/' site.conf.edit > site.conf.bad
if ngx_check site.conf.bad; then echo "FAIL: broken config passed the check"; exit 1; else echo "PASS: broken config rejected by nginx -t, reload not triggered"; fi
podman exec nexus-nginx nginx -T -c /etc/nginx-main/nginx.conf 2>/dev/null | grep client_max_body_size
```

## 5. 修改設定（範例：上傳大小上限由 1g 改為 2g），先檢查

```bash
sed -i 's/client_max_body_size 1g;/client_max_body_size 2g;/' site.conf.edit
ngx_check site.conf.edit
```

## 6. 檢查通過後才套用：先更新 ConfigMap（之後重建 pod 時才不會被舊內容蓋回），再把新檔寫進 ConfigMap volume，最後送 SIGHUP 讓 nginx 重新載入

```bash
{ printf 'apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: nexus-nginx-site\ndata:\n  site.conf: |\n'; sed 's/^/    /' site.conf.edit; } > nexus-nginx-site.yaml
podman unshare cp site.conf.edit "$(podman volume inspect nexus-nginx-site --format '{{.Mountpoint}}')/site.conf"
podman exec nexus-nginx nginx -t -c /etc/nginx-main/nginx.conf
podman kill --signal HUP nexus-nginx
sleep 3
podman logs --since 30s nexus-nginx 2>&1 | grep -E 'SIGHUP|reconfiguring|gracefully' | tail -n 5
```

## 7. 確認新設定生效且 nginx 容器沒有重啟，HTTPS 連線正常

```bash
podman exec nexus-nginx nginx -T -c /etc/nginx-main/nginx.conf 2>/dev/null | grep client_max_body_size
T1=$(podman inspect nexus-nginx --format '{{.State.StartedAt}}'); echo "StartedAt after:  $T1"
curl -s --cacert ~/root_ca.crt -o /dev/null -w 'HTTP %{http_code}\n' https://nexus.example.internal/service/rest/v1/status
if [ "$T0" = "$T1" ] && grep -q 'client_max_body_size 2g' <<<"$(podman exec nexus-nginx nginx -T -c /etc/nginx-main/nginx.conf 2>/dev/null)"; then echo "PASS: SIGHUP applied the new setting without restarting the container"; else echo "FAIL"; exit 1; fi
```

## 8. 清除暫存檔與暫時 volume

```bash
rm -f site.conf.edit site.conf.bad
podman volume rm nexus-site-check
```
