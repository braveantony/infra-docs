---
title: "第 7 章 接受 CE 授權、更換 admin 密碼、關閉匿名存取"
sidebar_position: 7
---

# 第 7 章　接受 CE 授權、更換 admin 密碼、關閉匿名存取

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/07-admin.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 準備 API 呼叫環境，等待 Nexus 經由 nginx 的 HTTPS 回應就緒

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
U=https://nexus.example.internal
for i in $(seq 1 60); do
  curl -sf --cacert ~/root_ca.crt -o /dev/null $U/service/rest/v1/status && break
  sleep 5
done
curl -s --cacert ~/root_ca.crt -o /dev/null \
  -w 'status: HTTP %{http_code}\n' $U/service/rest/v1/status
```

- `export XDG_RUNTIME_DIR=/run/user/$(id -u)`：systemd user 環境變數，podman 與 systemctl --user 需要
- `U=https://nexus.example.internal`：Nexus 網址
- `for i in $(seq 1 60) ... sleep 5`：每 5 秒檢查一次，最多 5 分鐘
- `curl -sf`：`-f` 遇到 HTTP 錯誤時回傳失敗，迴圈才會繼續等
- `--cacert ~/root_ca.crt`：以第 4 章取得的 Root CA 驗證 Nexus 的 HTTPS 憑證
- `/service/rest/v1/status`：Nexus 的狀態 API
- `-w 'status: HTTP %{http_code}\n'`：只印出 HTTP 狀態碼

## 2. 確認首次使用的 admin 密碼檔存在

```bash
podman exec nexus-nexus ls -l /nexus-data/admin.password
```

- `/nexus-data/admin.password`：首次使用的 admin 密碼，存在資料 volume；`ls -l` 只確認檔案存在，不顯示內容

## 3. 接受 Nexus Community Edition 授權條款，並確認強制遙測（telemetry）


授權條款全文見 https://links.sonatype.com/products/nxrm/ce-eula，維運者須先閱讀


```bash
A() {
  curl -s \
    -K <(printf 'user = "admin:%s"\n' "$(podman exec nexus-nexus cat /nexus-data/admin.password)") \
    --cacert ~/root_ca.crt "$@"
}
A $U/service/rest/v1/system/eula \
  | jq '{accepted: true, disclaimer: .disclaimer}' \
  | A -H 'Content-Type: application/json' -X POST -d @- \
    -w 'eula: HTTP %{http_code}\n' $U/service/rest/v1/system/eula
A -H 'Content-Type: application/json' -X POST -d '{"acknowledgement":true}' \
  -w 'telemetry: HTTP %{http_code}\n' \
  $U/service/rest/v1/system/mandatory-telemetry-acknowledgement
A $U/service/rest/v1/system/eula | jq .accepted
```

- `A()`：API 呼叫函式；`curl -K <(...)` 從 process substitution 讀入 `user = "admin:<密碼>"` 設定，密碼不出現在指令列或畫面
- `podman exec nexus-nexus cat /nexus-data/admin.password`：這時還是用首次使用的密碼
- `jq '{accepted: true, disclaimer: .disclaimer}'`：授權文字照伺服器回傳的原文送回，加上 accepted: true
- `-d @-`：請求內容從管線讀入
- `mandatory-telemetry-acknowledgement` 與 `{"acknowledgement":true}`：確認強制遙測
- `jq .accepted`：讀回授權狀態，應為 true

## 4. 把 admin 密碼換成亂數強密碼，並保存成 podman secret

```bash
NEW=$(head -c 24 /dev/urandom | base64 | tr -d '/+=\n')
printf %s "$NEW" \
  | A -X PUT -H 'Content-Type: text/plain' --data-binary @- \
    -w 'change-password: HTTP %{http_code}\n' \
    $U/service/rest/v1/security/users/admin/change-password
printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: nexus-admin\ndata:\n  password: %s\n' \
  "$(printf %s "$NEW" | base64 -w0)" \
  | podman kube play -
unset NEW
```

- `head -c 24 /dev/urandom | base64 | tr -d '/+=\n'`：產生亂數新密碼並去掉符號，只存在 shell 變數 NEW
- `printf %s "$NEW" | A -X PUT -H 'Content-Type: text/plain' --data-binary @-`：新密碼經管線送給 change-password API，不出現在指令列
- `kind: Secret` 與 `podman kube play -`：存成 podman secret「nexus-admin」，kube Secret YAML 經管線傳遞，不落地也不顯示
- `unset NEW`：清除變數

## 5. 刪除首次使用的密碼檔

```bash
podman exec nexus-nexus rm -f /nexus-data/admin.password
podman exec nexus-nexus ls /nexus-data
```

- `ls /nexus-data`：確認 admin.password 已不在

## 6. 改用新密碼呼叫 API，並關閉匿名存取

```bash
A() {
  curl -s \
    -K <(printf 'user = "admin:%s"\n' "$(podman secret inspect --showsecret --format '{{.SecretData}}' nexus-admin | sed -n 's/^  password: //p' | base64 -d)") \
    --cacert ~/root_ca.crt "$@"
}
A -H 'Content-Type: application/json' -X PUT \
  -d '{"enabled":false,"userId":"anonymous","realmName":"NexusAuthorizingRealm"}' \
  -w 'anonymous disable: HTTP %{http_code}\n' $U/service/rest/v1/security/anonymous
A $U/service/rest/v1/security/anonymous
```

- `A()`：重新定義，密碼改從 secret 取：`podman secret inspect --showsecret --format '{{.SecretData}}'` 輸出 Secret YAML，`sed -n 's/^  password: //p'` 取出 base64 值，`base64 -d` 解碼
- `{"enabled":false,"userId":"anonymous","realmName":"NexusAuthorizingRealm"}`：關閉匿名存取
- `A $U/service/rest/v1/security/anonymous`：讀回確認 enabled 為 false

![匿名存取已關閉](./img/nexus-07-6-anonymous.png)

*畫面佐證：匿名存取已關閉*
