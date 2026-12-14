---
title: "附錄 B 附錄 B  修改 ca.json（參考做法：不重啟，送 SIGHUP 重新載入）"
sidebar_position: 5
---

# 附錄 B　附錄 B  修改 ca.json（參考做法：不重啟，送 SIGHUP 重新載入）

:::info 執行位置
主機 `10.0.0.3`，身分 `stepca`。本頁指令與 Step CA 驗證時錄影執行的指令檔相同（`stepca/steps/91-config-change-sighup.sh`）。
:::

## 1. 設定 systemd user 環境變數，切換到 Quadlet 目錄

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
cd ~/.config/containers/systemd
```

## 2. 備份目前的 ConfigMap，記錄容器目前的啟動時間

```bash
T0=$(podman inspect stepca-step-ca --format '{{.State.StartedAt}}'); echo "StartedAt before: $T0"
cp -p stepca-configmap.yaml stepca-configmap.yaml.$(date +%Y%m%d%H%M%S)
```

## 3. 從 ConfigMap 取出 ca.json 與 defaults.json

```bash
awk '/^  ca.json: \|/{f=1;next} /^  [a-z.]+: \|/{f=0} f{sub(/^    /,"");print}' stepca-configmap.yaml > ca.json.edit
awk '/^  defaults.json: \|/{f=1;next} /^  [a-z.]+: \|/{f=0} f{sub(/^    /,"");print}' stepca-configmap.yaml > defaults.json.edit
```

## 4. 修改設定（範例：CA 自身憑證加上 localhost）

```bash
jq 'if (.dnsNames | index("localhost")) then . else .dnsNames += ["localhost"] end' ca.json.edit > ca.json.new && mv ca.json.new ca.json.edit
```

## 5. 驗證設定（jq 檢查 JSON 語法）

```bash
jq empty ca.json.edit defaults.json.edit && jq -c .dnsNames ca.json.edit
```

## 6. 先更新 ConfigMap（下次重啟時才不會被舊內容蓋回）

```bash
{ printf 'apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: stepca-config\ndata:\n  ca.json: |\n'; sed 's/^/    /' ca.json.edit; printf '  defaults.json: |\n'; sed 's/^/    /' defaults.json.edit; } > stepca-configmap.yaml
```

## 7. 把新的 ca.json 直接寫進 ConfigMap volume（容器以唯讀方式掛載同一目錄，會立即看到新檔）

```bash
podman unshare sh -c "cat ca.json.edit > $(podman volume inspect stepca-config --format '{{.Mountpoint}}')/ca.json"
rm -f ca.json.edit defaults.json.edit
```

## 8. 送 SIGHUP 讓 step-ca 重新載入設定（設定有誤時 step-ca 會保留舊設定繼續運作）

```bash
podman kill --signal HUP stepca-step-ca
sleep 3
podman logs --since 30s stepca-step-ca 2>&1 | tail -n 5
```

## 9. 確認服務未重啟且新設定生效：容器啟動時間不變、CA 的 TLS 憑證 SAN 已包含 localhost

```bash
T1=$(podman inspect stepca-step-ca --format '{{.State.StartedAt}}'); echo "StartedAt after:  $T1"
grep -q "DNS:localhost" <<<"$(echo | openssl s_client -connect 10.0.0.3:9000 2>/dev/null | openssl x509 -noout -ext subjectAltName)" && [ "$T0" = "$T1" ] && echo "PASS: SIGHUP applied the new SAN without restarting the container"
```
