---
title: "附錄 A 修改 ca.json（標準做法：改 ConfigMap 後重啟）"
sidebar_position: 4
---

# 附錄 A　修改 ca.json（標準做法：改 ConfigMap 後重啟）

:::info 執行位置
主機 `10.0.0.3`，身分 `stepca`。本頁指令與 Step CA 驗證時錄影執行的指令檔相同（`stepca/steps/90-config-change-restart.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 設定 systemd user 環境變數，進入存放 ConfigMap 的目錄

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
cd ~/.config/containers/systemd
```

- `~/.config/containers/systemd`：Quadlet 目錄

## 2. 備份目前的 ConfigMap，並記錄修改前 CA 憑證的 SAN

```bash
echo | openssl s_client -connect 10.0.0.3:9000 2>/dev/null \
  | openssl x509 -noout -ext subjectAltName
cp -p stepca-configmap.yaml stepca-configmap.yaml.$(date +%Y%m%d%H%M%S)
```

- `echo | openssl s_client -connect 10.0.0.3:9000`：連到 CA 取得它的 TLS 憑證，空輸入讓連線立即結束
- `openssl x509 -noout -ext subjectAltName`：只顯示憑證的 SAN
- `cp -p`：保留檔案時間與權限
- `.$(date +%Y%m%d%H%M%S)`：備份檔名加上日期時間

## 3. 從 ConfigMap 取出 ca.json 與 defaults.json 成為可編輯的檔案

```bash
awk '/^  ca.json: \|/{f=1;next} /^  [a-z.]+: \|/{f=0} f{sub(/^    /,"");print}' \
  stepca-configmap.yaml > ca.json.edit
awk '/^  defaults.json: \|/{f=1;next} /^  [a-z.]+: \|/{f=0} f{sub(/^    /,"");print}' \
  stepca-configmap.yaml > defaults.json.edit
```

- `awk`：從 `  ca.json: |` 的下一行開始輸出，遇到下一個 `  <檔名>: |` 停止，並去掉每行開頭的 4 格縮排
- `ca.json.edit`、`defaults.json.edit`：取出的可編輯檔案

## 4. 修改設定（範例：CA 自身憑證加上一個主機名稱）

```bash
jq 'if (.dnsNames | index("core-netowrk-system")) then . else .dnsNames += ["core-netowrk-system"] end' \
  ca.json.edit > ca.json.new \
  && mv ca.json.new ca.json.edit
```

- `.dnsNames += ["core-netowrk-system"]`：CA 自身憑證加上主機名稱 core-netowrk-system
- `if (.dnsNames | index(...)) then .`：已存在則不重複加入
- `> ca.json.new && mv`：先寫新檔再取代

## 5. 確認修改後的設定格式正確


step-ca 沒有提供設定檢查指令，改用 jq 檢查


```bash
jq empty ca.json.edit defaults.json.edit && jq -c .dnsNames ca.json.edit
```

- `jq empty`：只解析 JSON，語法錯誤時回傳非 0
- `jq -c .dnsNames`：以單行顯示修改後的 dnsNames

## 6. 用修改後的內容重新產生 ConfigMap

```bash
{
  printf 'apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: stepca-config\ndata:\n  ca.json: |\n'
  sed 's/^/    /' ca.json.edit
  printf '  defaults.json: |\n'
  sed 's/^/    /' defaults.json.edit
} > stepca-configmap.yaml
rm -f ca.json.edit defaults.json.edit
```

- `sed 's/^/    /'`：每行前面加 4 格縮排，成為 YAML `|` 區塊的內容
- `rm -f`：刪除編輯用的暫存檔

## 7. 重啟服務，讓 step-ca 以新設定啟動

```bash
systemctl --user restart stepca.service
sleep 5
systemctl --user is-active stepca.service
```

- `restart`：Quadlet 重新執行 kube play，把 ConfigMap 內容寫入 volume，step-ca 以新設定啟動
- `is-active`：確認服務已回到 active

## 8. 確認新設定已生效

```bash
grep -q "DNS:core-netowrk-system" \
  <<<"$(echo | openssl s_client -connect 10.0.0.3:9000 2>/dev/null | openssl x509 -noout -ext subjectAltName)" \
  && echo "PASS: restarted step-ca serves the new SAN"
```

- `grep -q "DNS:core-netowrk-system"`：CA 的 TLS 憑證 SAN 已包含 core-netowrk-system 才印出 PASS
- `<<<"$(...)"`：以 here-string 傳入，避免 grep -q 提早結束讓前面的指令收到 SIGPIPE
