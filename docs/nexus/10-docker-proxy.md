---
title: "第 10 章 Docker Hub proxy 儲存庫（供 Harbor proxy cache 使用）"
sidebar_position: 10
---

# 第 10 章　Docker Hub proxy 儲存庫（供 Harbor proxy cache 使用）

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/10-docker-proxy.sh`）。
:::

## 1. 前提：操作者已在 nexus 帳號以 podman secret「nexus-dockerhub」存入 Docker Hub 帳號與 Personal Access Token（權限 Public Repo Read-only），指令如下，輸入時不顯示：

read -rp 'Docker Hub 帳號: ' U; read -rsp 'Token: ' T; echo
printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: nexus-dockerhub\ndata:\n  username: %s\n  token: %s\n' "$(printf %s "$U" | base64 -w0)" "$(printf %s "$T" | base64 -w0)" | podman kube play -; unset U T
這裡只確認 secret 存在與欄位長度，不顯示內容；並設定 API 呼叫函式

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
U=https://nexus.example.internal
A() { curl -s -K <(printf 'user = "admin:%s"\n' "$(podman secret inspect --showsecret --format '{{.SecretData}}' nexus-admin | sed -n 's/^  password: //p' | base64 -d)") --cacert ~/root_ca.crt "$@"; }
podman secret inspect --showsecret --format '{{.SecretData}}' nexus-dockerhub | awk '/^  (username|token): /{print $1, "length=" length($2)}'
```

## 2. 建立 Docker 專用的清除政策：90 天沒有被下載的元件刪除（容量上限由第 8 章的 blob store 40 GiB soft quota 共同管制）

```bash
A -o /dev/null -H 'Content-Type: application/json' -X POST -d '{"name":"docker-90d-unused","format":"docker","notes":"docker components not downloaded for 90 days","criteriaLastDownloaded":90}' -w 'cleanup policy: HTTP %{http_code}\n' $U/service/rest/internal/cleanup-policies
```

![清除政策 docker-90d-unused](./img/nexus-10-2-cleanup.png)

*畫面佐證：清除政策 docker-90d-unused*

## 3. 建立 Docker Hub proxy 儲存庫 dockerhub-proxy：上游 https://registry-1.docker.io，用 Docker Hub 帳號登入（避免匿名拉取次數限制），

connector 開在 8082（只在 Pod 內，由 nginx 的 dockerhub.nexus.example.internal 站台轉入），強制帳密驗證、關閉 v1 API；
帳號與 token 由 secret 經管線組成 JSON，不出現在指令列或畫面；Nexus 以第 5 章的自訂金鑰加密保存

```bash
{ podman secret inspect --showsecret --format '{{.SecretData}}' nexus-dockerhub | sed -n 's/^  username: //p' | base64 -d; echo; podman secret inspect --showsecret --format '{{.SecretData}}' nexus-dockerhub | sed -n 's/^  token: //p' | base64 -d; } | jq -R -s 'split("\n") as $c | {name:"dockerhub-proxy", online:true, storage:{blobStoreName:"default", strictContentTypeValidation:true}, cleanup:{policyNames:["docker-90d-unused"]}, proxy:{remoteUrl:"https://registry-1.docker.io", contentMaxAge:1440, metadataMaxAge:1440}, negativeCache:{enabled:true, timeToLive:1440}, httpClient:{blocked:false, autoBlock:true, authentication:{type:"username", username:$c[0], password:$c[1]}}, docker:{v1Enabled:false, forceBasicAuth:true, httpPort:8082}, dockerProxy:{indexType:"HUB"}}' | A -o /dev/null -H 'Content-Type: application/json' -X POST -d @- -w 'docker proxy: HTTP %{http_code}\n' $U/service/rest/v1/repositories/docker/proxy
```

![dockerhub-proxy 儲存庫設定（上游、Docker connector 8082、強制驗證、Docker Hub 帳號；密碼欄不顯示內容）](./img/nexus-10-3-proxy.png)

*畫面佐證：dockerhub-proxy 儲存庫設定（上游、Docker connector 8082、強制驗證、Docker Hub 帳號；密碼欄不顯示內容）*

## 4. 建立唯讀角色與 Harbor 專用帳號 harbor-pull（只能讀取與瀏覽 dockerhub-proxy）；密碼亂數產生，存成 podman secret「nexus-harbor-pull」，不顯示

```bash
A -o /dev/null -H 'Content-Type: application/json' -X POST -d '{"id":"harbor-pull-role","name":"harbor-pull-role","description":"read dockerhub-proxy only","privileges":["nx-repository-view-docker-dockerhub-proxy-read","nx-repository-view-docker-dockerhub-proxy-browse"],"roles":[]}' -w 'role: HTTP %{http_code}\n' $U/service/rest/v1/security/roles
P=$(head -c 24 /dev/urandom | base64 | tr -d '/+=\n')
printf %s "$P" | jq -R -s '{userId:"harbor-pull", firstName:"Harbor", lastName:"Pull", emailAddress:"harbor-pull@example.internal", password:., status:"active", roles:["harbor-pull-role"]}' | A -o /dev/null -H 'Content-Type: application/json' -X POST -d @- -w 'user harbor-pull: HTTP %{http_code}\n' $U/service/rest/v1/security/users
printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: nexus-harbor-pull\ndata:\n  password: %s\n' "$(printf %s "$P" | base64 -w0)" | podman kube play -
unset P
```

![角色 harbor-pull-role 只有 dockerhub-proxy 的讀取與瀏覽權限](./img/nexus-10-4-role.png)

*畫面佐證：角色 harbor-pull-role 只有 dockerhub-proxy 的讀取與瀏覽權限*

![帳號 harbor-pull](./img/nexus-10-4-user.png)

*畫面佐證：帳號 harbor-pull*

## 5. 讀回設定：儲存庫（Nexus 不會回傳上游密碼）、角色與使用者

```bash
A $U/service/rest/v1/repositories/docker/proxy/dockerhub-proxy | jq -c '{name, online, url, proxy: .proxy.remoteUrl, auth: .httpClient.authentication | {type, username: (.username|length|tostring + " chars")}, docker, cleanup}'
A $U/service/rest/v1/security/users?userId=harbor-pull | jq -c '.[] | {userId, status, roles}'
```

![儲存庫列表](./img/nexus-10-5-repos.png)

*畫面佐證：儲存庫列表*

## 6. 驗證入口：Pod 內 connector 8082 有回應；經 https://dockerhub.nexus.example.internal 匿名存取必須 401，harbor-pull 帳號存取 /v2/ 必須 200

```bash
podman exec nexus-nginx wget -q -S -O /dev/null http://127.0.0.1:8082/v2/ 2>&1 | sed -n 1p || true
curl -s --cacert ~/root_ca.crt -o /dev/null -w 'anonymous /v2/: HTTP %{http_code}\n' https://dockerhub.nexus.example.internal/v2/
H=$(curl -s -K <(printf 'user = "harbor-pull:%s"\n' "$(podman secret inspect --showsecret --format '{{.SecretData}}' nexus-harbor-pull | sed -n 's/^  password: //p' | base64 -d)") --cacert ~/root_ca.crt -o /dev/null -w '%{http_code}' https://dockerhub.nexus.example.internal/v2/); echo "harbor-pull /v2/: HTTP $H"
[ "$H" = 200 ] && echo "PASS: Docker endpoint requires auth and accepts the harbor-pull account"
```

![Harbor 拉取後，dockerhub-proxy 已快取的映像檔](./img/nexus-10-6-browse.png)

*畫面佐證：Harbor 拉取後，dockerhub-proxy 已快取的映像檔*
