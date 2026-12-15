---
title: "附錄 E 以 API 建立第 10 章的 Docker Hub proxy 設定（自動化重建用，結果與第 10 章網頁操作相同；執行後再跑第 10 章第 6 步驗證）"
sidebar_position: 15
---

# 附錄 E　以 API 建立第 10 章的 Docker Hub proxy 設定（自動化重建用，結果與第 10 章網頁操作相同；執行後再跑第 10 章第 6 步驗證）

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/94-docker-proxy-api.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 確認 Docker Hub 帳號與 token 已存成 podman secret，並準備 API 呼叫環境


前提：操作者已在 nexus 帳號以 podman secret「nexus-dockerhub」存入 Docker Hub 帳號與 Personal Access Token（權限 Public Repo Read-only），指令如下，輸入時不顯示：

```bash
read -rp 'Docker Hub 帳號: ' U; read -rsp 'Token: ' T; echo
printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: nexus-dockerhub\ndata:\n  username: %s\n  token: %s\n' "$(printf %s "$U" | base64 -w0)" "$(printf %s "$T" | base64 -w0)" | podman kube play -; unset U T
```

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
U=https://nexus.example.internal
A() {
  curl -s \
    -K <(printf 'user = "admin:%s"\n' "$(podman secret inspect --showsecret --format '{{.SecretData}}' nexus-admin | sed -n 's/^  password: //p' | base64 -d)") \
    --cacert ~/root_ca.crt "$@"
}
podman secret inspect --showsecret --format '{{.SecretData}}' nexus-dockerhub \
  | awk '/^  (username|token): /{print $1, "length=" length($2)}'
```

- `export XDG_RUNTIME_DIR=/run/user/$(id -u)`：systemd user 環境變數，podman 與 systemctl --user 需要
- `A()`：API 呼叫函式；`curl -K <(...)` 從 process substitution 讀入 `user = "admin:<密碼>"` 設定，密碼取自 podman secret「nexus-admin」，不出現在指令列或畫面
- `awk '/^  (username|token): /{print $1, "length=" length($2)}'`：只確認 secret 存在與欄位長度，不顯示內容

## 2. 建立 Docker 專用的清除政策，刪除長期沒有被下載的映像檔

```bash
A -o /dev/null -H 'Content-Type: application/json' -X POST \
  -d '{"name":"docker-90d-unused","format":"docker","notes":"docker components not downloaded for 90 days","criteriaLastDownloaded":90}' \
  -w 'cleanup policy: HTTP %{http_code}\n' $U/service/rest/internal/cleanup-policies
```

- `"name":"docker-90d-unused","format":"docker"`：Docker 格式專用的清除政策
- `"criteriaLastDownloaded":90`：90 天沒有被下載的元件刪除（容量上限由第 8 章的 blob store 40 GiB soft quota 共同管制）
- `/service/rest/internal/cleanup-policies`：Nexus 內部管理 API，公開 API 尚未提供
- `-o /dev/null`：不顯示回應內容，只印 HTTP 狀態碼

## 3. 建立 Docker Hub proxy 儲存庫，讓 Harbor 經由 Nexus 拉取 Docker Hub 映像檔

```bash
{
  podman secret inspect --showsecret --format '{{.SecretData}}' nexus-dockerhub \
    | sed -n 's/^  username: //p' \
    | base64 -d
  echo
  podman secret inspect --showsecret --format '{{.SecretData}}' nexus-dockerhub \
    | sed -n 's/^  token: //p' \
    | base64 -d
} \
  | jq -R \
    -s 'split("\n") as $c | {name:"dockerhub-proxy", online:true, storage:{blobStoreName:"default", strictContentTypeValidation:true}, cleanup:{policyNames:["docker-90d-unused"]}, proxy:{remoteUrl:"https://registry-1.docker.io", contentMaxAge:1440, metadataMaxAge:1440}, negativeCache:{enabled:true, timeToLive:1440}, httpClient:{blocked:false, autoBlock:true, authentication:{type:"username", username:$c[0], password:$c[1]}}, docker:{v1Enabled:false, forceBasicAuth:true, httpPort:8082}, dockerProxy:{indexType:"HUB"}}' \
  | A -o /dev/null -H 'Content-Type: application/json' -X POST -d @- \
    -w 'docker proxy: HTTP %{http_code}\n' $U/service/rest/v1/repositories/docker/proxy
```

- `{ ... sed -n 's/^  username: //p' | base64 -d; echo; ... token ... }`：從 secret「nexus-dockerhub」取出帳號與 token 各一行，經管線組成 JSON，不出現在指令列或畫面
- `jq -R -s 'split("\n") as $c'`：把整段輸入讀成一個字串再依換行拆開，`$c[0]` 是帳號、`$c[1]` 是 token
- `name:"dockerhub-proxy", online:true`：儲存庫名稱，建立後立即上線
- `storage:{blobStoreName:"default", strictContentTypeValidation:true}`：使用預設 blob store，並檢查內容類型
- `cleanup:{policyNames:["docker-90d-unused"]}`：套用第 2 步的清除政策
- `proxy:{remoteUrl:"https://registry-1.docker.io", contentMaxAge:1440, metadataMaxAge:1440}`：上游為 Docker Hub，元件與 metadata 快取 1440 分鐘
- `negativeCache:{enabled:true, timeToLive:1440}`：上游查無的結果也快取 1440 分鐘
- `httpClient:{blocked:false, autoBlock:true}`：上游無法連線時自動暫停連線
- `authentication:{type:"username", ...}`：用 Docker Hub 帳號登入，避免匿名拉取次數限制；Nexus 以第 5 章的自訂金鑰加密保存
- `docker:{v1Enabled:false, forceBasicAuth:true, httpPort:8082}`：connector 開在 8082（只在 Pod 內，由 nginx 的 dockerhub.nexus.example.internal 站台轉入），強制帳密驗證、關閉 v1 API
- `dockerProxy:{indexType:"HUB"}`：使用 Docker Hub 的 index

## 4. 建立 Harbor 專用的唯讀角色與帳號，並保存帳號密碼供 Harbor 使用

```bash
A -o /dev/null -H 'Content-Type: application/json' -X POST \
  -d '{"id":"harbor-pull-role","name":"harbor-pull-role","description":"read dockerhub-proxy only","privileges":["nx-repository-view-docker-dockerhub-proxy-read","nx-repository-view-docker-dockerhub-proxy-browse"],"roles":[]}' \
  -w 'role: HTTP %{http_code}\n' $U/service/rest/v1/security/roles
P=$(head -c 24 /dev/urandom | base64 | tr -d '/+=\n')
printf %s "$P" \
  | jq -R \
    -s '{userId:"harbor-pull", firstName:"Harbor", lastName:"Pull", emailAddress:"harbor-pull@example.internal", password:., status:"active", roles:["harbor-pull-role"]}' \
  | A -o /dev/null -H 'Content-Type: application/json' -X POST -d @- \
    -w 'user harbor-pull: HTTP %{http_code}\n' $U/service/rest/v1/security/users
printf \
  'apiVersion: v1\nkind: Secret\nmetadata:\n  name: nexus-harbor-pull\ndata:\n  password: %s\n' \
  "$(printf %s "$P" | base64 -w0)" \
  | podman kube play -
unset P
```

- `"id":"harbor-pull-role"`：角色只有 dockerhub-proxy 的 read 與 browse 權限，`"roles":[]` 不繼承其他角色
- `P=$(head -c 24 /dev/urandom | base64 | tr -d '/+=\n')`：亂數產生密碼，只存在 shell 變數
- `jq -R -s '{userId:"harbor-pull", ..., password:., ...}'`：密碼從管線讀入放進 JSON，帳號狀態 active、只有 harbor-pull-role
- `kind: Secret` 與 `podman kube play -`：密碼存成 podman secret「nexus-harbor-pull」，不顯示
- `unset P`：清除變數
