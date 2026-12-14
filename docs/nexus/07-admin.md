---
title: "第 7 章 接受 CE 授權、更換 admin 密碼、關閉匿名存取"
sidebar_position: 7
---

# 第 7 章　接受 CE 授權、更換 admin 密碼、關閉匿名存取

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/07-admin.sh`）。
:::

## 1. 設定環境變數與 API 呼叫函式（密碼以 curl -K 的設定檔傳入，不出現在指令列或畫面）；等待 Nexus 經由 nginx 的 HTTPS 回應就緒

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
U=https://nexus.example.internal
for i in $(seq 1 60); do curl -sf --cacert ~/root_ca.crt -o /dev/null $U/service/rest/v1/status && break; sleep 5; done
curl -s --cacert ~/root_ca.crt -o /dev/null -w 'status: HTTP %{http_code}\n' $U/service/rest/v1/status
```

## 2. 首次使用的 admin 密碼存在資料 volume 的 admin.password（只確認檔案存在，不顯示內容）

```bash
podman exec nexus-nexus ls -l /nexus-data/admin.password
```

## 3. 接受 Nexus Community Edition 授權條款，並確認強制遙測（telemetry）。授權條款全文見 https://links.sonatype.com/products/nxrm/ce-eula，維運者須先閱讀；授權文字照伺服器回傳的原文送回

```bash
A() { curl -s -K <(printf 'user = "admin:%s"\n' "$(podman exec nexus-nexus cat /nexus-data/admin.password)") --cacert ~/root_ca.crt "$@"; }
A $U/service/rest/v1/system/eula | jq '{accepted: true, disclaimer: .disclaimer}' | A -H 'Content-Type: application/json' -X POST -d @- -w 'eula: HTTP %{http_code}\n' $U/service/rest/v1/system/eula
A -H 'Content-Type: application/json' -X POST -d '{"acknowledgement":true}' -w 'telemetry: HTTP %{http_code}\n' $U/service/rest/v1/system/mandatory-telemetry-acknowledgement
A $U/service/rest/v1/system/eula | jq .accepted
```

## 4. 產生亂數新密碼（只存在 shell 變數），透過 API 更換 admin 密碼，並存成 podman secret「nexus-admin」（kube Secret YAML 經管線傳遞，不落地也不顯示）

```bash
NEW=$(head -c 24 /dev/urandom | base64 | tr -d '/+=\n')
printf %s "$NEW" | A -X PUT -H 'Content-Type: text/plain' --data-binary @- -w 'change-password: HTTP %{http_code}\n' $U/service/rest/v1/security/users/admin/change-password
printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: nexus-admin\ndata:\n  password: %s\n' "$(printf %s "$NEW" | base64 -w0)" | podman kube play -
unset NEW
```

## 5. 刪除首次使用的密碼檔

```bash
podman exec nexus-nexus rm -f /nexus-data/admin.password
podman exec nexus-nexus ls /nexus-data
```

## 6. 之後的 API 呼叫改用 secret 內的新密碼；關閉匿名存取

```bash
A() { curl -s -K <(printf 'user = "admin:%s"\n' "$(podman secret inspect --showsecret --format '{{.SecretData}}' nexus-admin | sed -n 's/^  password: //p' | base64 -d)") --cacert ~/root_ca.crt "$@"; }
A -H 'Content-Type: application/json' -X PUT -d '{"enabled":false,"userId":"anonymous","realmName":"NexusAuthorizingRealm"}' -w 'anonymous disable: HTTP %{http_code}\n' $U/service/rest/v1/security/anonymous
A $U/service/rest/v1/security/anonymous
```

![匿名存取已關閉](./img/nexus-07-6-anonymous.png)

*畫面佐證：匿名存取已關閉*
