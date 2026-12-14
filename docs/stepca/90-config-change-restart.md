---
title: "附錄 A 附錄 A  修改 ca.json（標準做法：改 ConfigMap 後重啟）"
sidebar_position: 4
---

# 附錄 A　附錄 A  修改 ca.json（標準做法：改 ConfigMap 後重啟）

:::info 執行位置
主機 `10.0.0.3`，身分 `stepca`。本頁指令與 Step CA 驗證時錄影執行的指令檔相同（`stepca/steps/90-config-change-restart.sh`）。
:::

## 1. 設定 systemd user 環境變數，切換到 Quadlet 目錄

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
cd ~/.config/containers/systemd
```

## 2. 備份目前的 ConfigMap，並記錄修改前 CA 憑證的 SAN

```bash
echo | openssl s_client -connect 10.0.0.3:9000 2>/dev/null | openssl x509 -noout -ext subjectAltName
cp -p stepca-configmap.yaml stepca-configmap.yaml.$(date +%Y%m%d%H%M%S)
```

## 3. 從 ConfigMap 取出 ca.json 與 defaults.json 成為可編輯的檔案

```bash
awk '/^  ca.json: \|/{f=1;next} /^  [a-z.]+: \|/{f=0} f{sub(/^    /,"");print}' stepca-configmap.yaml > ca.json.edit
awk '/^  defaults.json: \|/{f=1;next} /^  [a-z.]+: \|/{f=0} f{sub(/^    /,"");print}' stepca-configmap.yaml > defaults.json.edit
```

## 4. 修改設定（範例：CA 自身憑證加上主機名稱 core-netowrk-system，已存在則不重複加入）

```bash
jq 'if (.dnsNames | index("core-netowrk-system")) then . else .dnsNames += ["core-netowrk-system"] end' ca.json.edit > ca.json.new && mv ca.json.new ca.json.edit
```

## 5. 驗證設定：step-ca 沒有提供設定檢查指令，以 jq 檢查 JSON 語法並顯示修改後的 dnsNames

```bash
jq empty ca.json.edit defaults.json.edit && jq -c .dnsNames ca.json.edit
```

## 6. 重新產生 ConfigMap

```bash
{ printf 'apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: stepca-config\ndata:\n  ca.json: |\n'; sed 's/^/    /' ca.json.edit; printf '  defaults.json: |\n'; sed 's/^/    /' defaults.json.edit; } > stepca-configmap.yaml
rm -f ca.json.edit defaults.json.edit
```

## 7. 重啟服務：Quadlet 重新執行 kube play，把 ConfigMap 內容寫入 volume，step-ca 以新設定啟動

```bash
systemctl --user restart stepca.service
sleep 5
systemctl --user is-active stepca.service
```

## 8. 確認新設定生效：CA 的 TLS 憑證 SAN 已包含 core-netowrk-system

```bash
grep -q "DNS:core-netowrk-system" <<<"$(echo | openssl s_client -connect 10.0.0.3:9000 2>/dev/null | openssl x509 -noout -ext subjectAltName)" && echo "PASS: restarted step-ca serves the new SAN"
```
