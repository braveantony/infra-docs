---
title: "附錄 B 修改 ca.json 不重啟"
sidebar_position: 5
---

# 附錄 B　修改 ca.json 不重啟

:::info 執行位置
主機 `10.0.0.3`，身分 `stepca`。本頁指令與 Step CA 驗證時錄影執行的指令檔相同（`stepca/steps/91-config-change-sighup.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 設定 systemd user 環境變數，進入存放 ConfigMap 的目錄


參考做法：不重啟，送 SIGHUP 重新載入


```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
cd ~/.config/containers/systemd
```

- `~/.config/containers/systemd`：Quadlet 目錄

## 2. 備份目前的 ConfigMap，並記錄 container 目前的啟動時間

```bash
T0=$(podman inspect stepca-step-ca --format '{{.State.StartedAt}}'); echo "StartedAt before: $T0"
cp -p stepca-configmap.yaml stepca-configmap.yaml.$(date +%Y%m%d%H%M%S)
```

- `{{.State.StartedAt}}`：container 啟動時間，存在 `T0`，步驟 9 用來確認 container 沒有重啟
- `cp -p`：保留檔案時間與權限
- `.$(date +%Y%m%d%H%M%S)`：備份檔名加上日期時間

## 3. 從 ConfigMap 取出 ca.json 與 defaults.json

```bash
awk '/^  ca.json: \|/{f=1;next} /^  [a-z.]+: \|/{f=0} f{sub(/^    /,"");print}' \
  stepca-configmap.yaml > ca.json.edit
awk '/^  defaults.json: \|/{f=1;next} /^  [a-z.]+: \|/{f=0} f{sub(/^    /,"");print}' \
  stepca-configmap.yaml > defaults.json.edit
```

- `awk`：從 `  ca.json: |` 的下一行開始輸出，遇到下一個 `  <檔名>: |` 停止，並去掉每行開頭的 4 格縮排
- `ca.json.edit`、`defaults.json.edit`：取出的可編輯檔案

## 4. 修改設定

```bash
jq 'if (.dnsNames | index("localhost")) then . else .dnsNames += ["localhost"] end' \
  ca.json.edit > ca.json.new \
  && mv ca.json.new ca.json.edit
```

- `.dnsNames += ["localhost"]`：CA 自身憑證加上 localhost
- `if (.dnsNames | index(...)) then .`：已存在則不重複加入
- `> ca.json.new && mv`：先寫新檔再取代

## 5. 確認修改後的設定格式正確

```bash
jq empty ca.json.edit defaults.json.edit && jq -c .dnsNames ca.json.edit
```

- `jq empty`：只解析 JSON，語法錯誤時回傳非 0
- `jq -c .dnsNames`：以單行顯示修改後的 dnsNames

## 6. 先更新 ConfigMap，下次重啟時才不會被舊內容蓋回

```bash
{
  printf 'apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: stepca-config\ndata:\n  ca.json: |\n'
  sed 's/^/    /' ca.json.edit
  printf '  defaults.json: |\n'
  sed 's/^/    /' defaults.json.edit
} > stepca-configmap.yaml
```

- `sed 's/^/    /'`：每行前面加 4 格縮排，成為 YAML `|` 區塊的內容

## 7. 把新的 ca.json 直接寫進執行中 container 讀取的設定目錄

```bash
podman unshare sh -c \
  "cat ca.json.edit > $(podman volume inspect stepca-config --format '{{.Mountpoint}}')/ca.json"
rm -f ca.json.edit defaults.json.edit
```

- `stepca-config`：ConfigMap 對應的 volume，container 以唯讀方式掛載同一目錄，會立即看到新檔
- `podman unshare`：在 rootless podman 的 user namespace 內執行，才能寫入 volume 內的檔案
- `cat ... > .../ca.json`：只覆寫 ca.json 的內容
- `rm -f`：刪除編輯用的暫存檔

## 8. 讓 step-ca 不重啟就重新載入設定

```bash
podman kill --signal HUP stepca-step-ca
sleep 3
podman logs --since 30s stepca-step-ca 2>&1 | tail -n 5
```

- `--signal HUP`：送 SIGHUP 給 step-ca；設定有誤時 step-ca 會保留舊設定繼續運作
- `--since 30s`：只看最近 30 秒的日誌

## 9. 確認服務未重啟且新設定已生效

```bash
T1=$(podman inspect stepca-step-ca --format '{{.State.StartedAt}}'); echo "StartedAt after:  $T1"
grep -q "DNS:localhost" \
  <<<"$(echo | openssl s_client -connect 10.0.0.3:9000 2>/dev/null | openssl x509 -noout -ext subjectAltName)" \
  && [ "$T0" = "$T1" ] \
  && echo "PASS: SIGHUP applied the new SAN without restarting the container"
```

- `[ "$T0" = "$T1" ]`：container 啟動時間不變，代表沒有重啟
- `grep -q "DNS:localhost"`：CA 的 TLS 憑證 SAN 已包含 localhost
- `<<<"$(...)"`：以 here-string 傳入，避免 grep -q 提早結束讓前面的指令收到 SIGPIPE
