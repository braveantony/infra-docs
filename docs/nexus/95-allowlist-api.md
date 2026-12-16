---
title: "附錄 F 以 API 設定 Docker Hub 白名單"
sidebar_position: 19
---

# 附錄 F　以 API 設定 Docker Hub 白名單

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/95-allowlist-api.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 準備 API 呼叫環境


自動化用，結果與第 12 章網頁操作相同；可重複執行，規則已存在時改為更新。


日後增減允許的 image：修改第 2 步的 matchers 再執行本附錄，立即生效，不需重啟。


```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
U=https://nexus.example.internal
A() {
  curl -s \
    -K <(printf 'user = "admin:%s"\n' "$(podman secret inspect --showsecret --format '{{.SecretData}}' nexus-admin | sed -n 's/^  password: //p' | base64 -d)") \
    --cacert ~/root_ca.crt "$@"
}
```

## 2. 建立或更新白名單 dockerhub-allowlist

```bash
cat > ~/dockerhub-allowlist.json <<'JSON'
{
  "name": "dockerhub-allowlist",
  "description": "Docker Hub images clients may pull",
  "mode": "ALLOW",
  "matchers": [
    "^/v2/$",
    "^/v2/(library/)?alpine/.*",
    "^/v2/(library/)?busybox/.*",
    "^/v2/redhat/ubi10/manifests/(10\\.3|sha256:[0-9a-f]{64})$",
    "^/v2/redhat/ubi10/blobs/sha256:[0-9a-f]{64}$"
  ]
}
JSON
R=$U/service/rest/v1/routing-rules
if [ "$(A -o /dev/null -w '%{http_code}' $R/dockerhub-allowlist)" = 200 ]; then
  A -o /dev/null -w 'update rule: HTTP %{http_code}\n' \
    -H 'Content-Type: application/json' -X PUT -d @$HOME/dockerhub-allowlist.json $R/dockerhub-allowlist
else
  A -o /dev/null -w 'create rule: HTTP %{http_code}\n' \
    -H 'Content-Type: application/json' -X POST -d @$HOME/dockerhub-allowlist.json $R
fi
```

- `~/dockerhub-allowlist.json`：白名單內容，正規表示式寫法見第 12 章第 2 步；JSON 裡的 `\` 要寫成 `\\`
- 規則已存在（HTTP 200）就用 PUT 更新，否則用 POST 建立

## 3. 把白名單套用到 dockerhub-proxy

```bash
P=$U/service/rest/v1/repositories/docker/proxy/dockerhub-proxy
A $P \
  | jq --rawfile t <(podman secret inspect --showsecret --format '{{.SecretData}}' nexus-dockerhub | sed -n 's/^  token: //p' | base64 -d) \
    '.routingRule = "dockerhub-allowlist" | .httpClient.authentication.password = $t' \
  | A -o /dev/null -w 'attach rule: HTTP %{http_code}\n' \
    -H 'Content-Type: application/json' -X PUT -d @- $P
A $P | jq -c '{routingRuleName}'
```

- API 讀回的儲存庫設定不含 Docker Hub token，PUT 時要從 podman secret 補回，否則上游登入會被清掉
- token 經管線傳給 jq 與 curl，不出現在畫面與指令列

## 4. 確認規則內容

```bash
A $R/dockerhub-allowlist | jq -c '{mode, matchers}'
[ "$(A $P | jq -r .routingRuleName)" = dockerhub-allowlist ] \
  && cmp -s <(A $R/dockerhub-allowlist | jq -S '{name, description, mode, matchers}') <(jq -S . ~/dockerhub-allowlist.json) \
  && echo "PASS: dockerhub-allowlist matches the file and is attached to dockerhub-proxy"
```
