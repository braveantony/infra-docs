---
title: "第 11 章 建立 Trivy 資料庫 proxy 儲存庫"
sidebar_position: 11
---

# 第 11 章　建立 Trivy 資料庫 proxy 儲存庫

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/11-trivy-db-proxy.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 準備 API 呼叫環境

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
U=https://nexus.example.internal
A() {
  curl -s \
    -K <(printf 'user = "admin:%s"\n' "$(podman secret inspect --showsecret --format '{{.SecretData}}' nexus-admin | sed -n 's/^  password: //p' | base64 -d)") \
    --cacert ~/root_ca.crt "$@"
}
J='Content-Type: application/json'
```

- `A()`：API 呼叫函式，admin 密碼取自 podman secret「nexus-admin」，不出現在指令列或畫面
- `J`：JSON 請求標頭

## 2. 建立 ghcr.io 的 proxy 儲存庫，Trivy 資料庫放在 ghcr.io

```bash
REPO='{
  "name": "ghcr-proxy", "online": true,
  "storage": {"blobStoreName": "default", "strictContentTypeValidation": true},
  "cleanup": {"policyNames": ["docker-90d-unused"]},
  "proxy": {"remoteUrl": "https://ghcr.io", "contentMaxAge": 1440, "metadataMaxAge": 60},
  "negativeCache": {"enabled": true, "timeToLive": 60},
  "httpClient": {"blocked": false, "autoBlock": true},
  "docker": {"v1Enabled": false, "forceBasicAuth": false, "pathEnabled": true},
  "dockerProxy": {"indexType": "REGISTRY"}
}'
P=$U/service/rest/v1/repositories/docker/proxy
if A -f -o /dev/null $P/ghcr-proxy; then
  A -H "$J" -X PUT -d "$REPO" -o /dev/null -w 'update repo: HTTP %{http_code}\n' $P/ghcr-proxy
else
  A -H "$J" -X POST -d "$REPO" -o /dev/null -w 'create repo: HTTP %{http_code}\n' $P
fi
```

- `remoteUrl`：上游 `https://ghcr.io`，公開資料，不需要帳號
- `metadataMaxAge: 60`：每 60 分鐘向 ghcr.io 確認一次最新版，資料庫每天更新數次
- `pathEnabled: true`：用網址路徑區分儲存庫，例如 nexus.example.internal/ghcr-proxy/...，不必另開 nginx 站台
- `forceBasicAuth: false`：允許匿名下載
- `docker-90d-unused`：舊版資料庫 90 天沒人下載就清除
- 已存在時改用 PUT 更新，可重複執行

## 3. 建立只能讀取這個儲存庫的角色

```bash
ROLE='{
  "id": "trivy-db-anonymous", "name": "trivy-db-anonymous",
  "description": "read ghcr-proxy only",
  "privileges": ["nx-repository-view-docker-ghcr-proxy-read", "nx-repository-view-docker-ghcr-proxy-browse"],
  "roles": []
}'
R=$U/service/rest/v1/security/roles
if A -f -o /dev/null $R/trivy-db-anonymous; then
  A -H "$J" -X PUT -d "$ROLE" -o /dev/null -w 'update role: HTTP %{http_code}\n' $R/trivy-db-anonymous
else
  A -H "$J" -X POST -d "$ROLE" -o /dev/null -w 'create role: HTTP %{http_code}\n' $R
fi
```

## 4. 匿名身分只保留上一步的角色

```bash
A "$U/service/rest/v1/security/users?userId=anonymous" \
  | jq -c '.[0] | .roles = ["trivy-db-anonymous"]' \
  | A -H "$J" -X PUT -d @- -w 'anonymous user: HTTP %{http_code}\n' \
    $U/service/rest/v1/security/users/anonymous
```

- 預設角色 nx-anonymous 可以讀取所有儲存庫，必須先換掉才能開放匿名

## 5. 啟用 Docker Bearer Token Realm 與匿名存取

```bash
A $U/service/rest/v1/security/realms/active \
  | jq -c 'if index("DockerToken") then . else . + ["DockerToken"] end' \
  | A -H "$J" -X PUT -d @- -w 'realms: HTTP %{http_code}\n' \
    $U/service/rest/v1/security/realms/active
A -H "$J" -X PUT -o /dev/null -w 'anonymous: HTTP %{http_code}\n' \
  -d '{"enabled": true, "userId": "anonymous", "realmName": "NexusAuthorizingRealm"}' \
  $U/service/rest/v1/security/anonymous
```

- `DockerToken`：路徑式儲存庫以 Bearer token 驗證，匿名用戶也要先取得 token
- 保留原本已啟用的 realm，只加入 DockerToken

## 6. 驗證匿名只能讀取 Trivy 資料庫

```bash
CA=~/root_ca.crt
M='Accept: application/vnd.oci.image.manifest.v1+json'
TOK=$(curl -s --cacert $CA \
  "$U/repository/ghcr-proxy/v2/token?scope=repository:ghcr-proxy/aquasecurity/trivy-db:pull" \
  | jq -r .token)
DB=$(curl -s --cacert $CA -o /dev/null -w '%{http_code}' -H "$M" \
  -H "Authorization: Bearer $TOK" $U/v2/ghcr-proxy/aquasecurity/trivy-db/manifests/2)
RAW=$(curl -s --cacert $CA -o /dev/null -w '%{http_code}' $U/repository/raw-hosted/)
HUB=$(curl -s --cacert $CA -o /dev/null -w '%{http_code}' \
  https://dockerhub.nexus.example.internal/v2/)
echo "anonymous trivy-db: $DB, raw-hosted: $RAW, dockerhub: $HUB"
[ "$DB" = 200 ] && [ "$RAW" = 401 ] && [ "$HUB" = 401 ] \
  && echo "PASS: anonymous can read trivy-db only"
```

- 匿名取得 token 後下載 trivy-db 的 manifest，應為 200
- raw-hosted 與 Docker Hub proxy 仍需登入，應為 401
