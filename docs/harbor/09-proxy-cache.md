---
title: "第 9 章 Proxy Cache：Harbor 經由 Nexus 拉取 Docker Hub 映像檔（Harbor 仍然不能直接上網）"
sidebar_position: 9
---

# 第 9 章　Proxy Cache：Harbor 經由 Nexus 拉取 Docker Hub 映像檔（Harbor 仍然不能直接上網）

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/09-proxy-cache.sh`）。
:::

## 1. 防火牆：在離線規則（丟棄 harbor0 往外的新連線）之前，只放行 Harbor 網路到 Nexus 的 https（10.0.0.72:443）；優先序 -1 讓這條排在最前面

```bash
firewall-cmd --permanent --direct --add-rule ipv4 filter DOCKER-USER -1 -i harbor0 -d 10.0.0.72 -p tcp --dport 443 -j ACCEPT
firewall-cmd --reload
iptables -S DOCKER-USER
```

## 2. 確認 Harbor 容器已信任內部 Root CA（第 5 章 storage_service.ca_bundle）且連得到 Nexus 的 Docker 入口：未帶帳密應回 401（TLS 驗證成功、需要登入）

```bash
docker exec harbor-core curl -sS -o /dev/null -w 'harbor-core -> dockerhub.nexus.example.internal/v2/: HTTP %{http_code}\n' https://dockerhub.nexus.example.internal/v2/
```

## 3. 定義 Harbor API 呼叫函式（admin 密碼以 process substitution 傳入 curl 設定檔，不顯示；stdin 留給 -d @- 傳 JSON）

```bash
api() { curl -sS -K <(sed 's/^/user = "admin:/; s/$/"/' /etc/harbor/secrets/admin-password) --cacert /etc/pki/ca-trust/source/anchors/internal-root-ca.crt -H 'Content-Type: application/json' "$@"; }
H=https://harbor.example.internal/api/v2.0
```

## 4. 新增 Registry endpoint「nexus-dockerhub」（類型 Docker Registry，網址為 Nexus 的 Docker 入口）；已存在則只更新帳密（Nexus 端更換 harbor-pull 密碼後重跑本章即可同步）；密碼從 Nexus 主機的 podman secret 經管線讀入組成 JSON，不顯示

```bash
RID=$(api "$H/registries?q=name%3Dnexus-dockerhub" | jq '.[0].id // empty')
[ -n "$RID" ] || sudo -u ops ssh -n 10.0.0.72 "sudo su - nexus -c 'podman secret inspect --showsecret --format \"{{.SecretData}}\" nexus-harbor-pull'" | sed -n 's/^  password: //p' | base64 -d | jq -R -s '{name:"nexus-dockerhub", type:"docker-registry", url:"https://dockerhub.nexus.example.internal", insecure:false, description:"Docker Hub via Nexus (10.0.0.72)", credential:{type:"basic", access_key:"harbor-pull", access_secret:.}}' | api -o /dev/null -X POST -d @- -w 'create registry: HTTP %{http_code}\n' $H/registries
[ -z "$RID" ] || sudo -u ops ssh -n 10.0.0.72 "sudo su - nexus -c 'podman secret inspect --showsecret --format \"{{.SecretData}}\" nexus-harbor-pull'" | sed -n 's/^  password: //p' | base64 -d | jq -R -s '{credential_type:"basic", access_key:"harbor-pull", access_secret:.}' | api -o /dev/null -X PUT -d @- -w 'update registry credential: HTTP %{http_code}\n' $H/registries/$RID
RID=$(api "$H/registries?q=name%3Dnexus-dockerhub" | jq '.[0].id'); echo "registry id=$RID"
```

## 5. 測試連線（ping）：Harbor 以 harbor-pull 帳號登入 Nexus 成功才回 200

```bash
api -o /dev/null -X POST -d "{\"id\":$RID}" -w 'ping registry: HTTP %{http_code}\n' $H/registries/ping
api "$H/registries/$RID" | jq -c '{name, type, url, status, insecure, credential: {type: .credential.type, access_key: .credential.access_key}}'
```

![Registry endpoint nexus-dockerhub 狀態 Healthy](./img/harbor-09-5-registry.png)

*畫面佐證：Registry endpoint nexus-dockerhub 狀態 Healthy*

## 6. 建立 Proxy Cache 專案「dockerhub」（私有，指向上面的 endpoint，推入/快取時自動以 Trivy 掃描；已存在則略過），容量上限 30 GiB（.71 可用約 54 GiB；超過上限時新的映像檔無法再快取）

```bash
PID=$(api "$H/projects?name=dockerhub" | jq '.[] | select(.name=="dockerhub") | .project_id')
[ -n "$PID" ] || api -o /dev/null -X POST -d "{\"project_name\":\"dockerhub\",\"registry_id\":$RID,\"storage_limit\":32212254720,\"metadata\":{\"public\":\"false\",\"auto_scan\":\"true\"}}" -w 'create project: HTTP %{http_code}\n' $H/projects
PID=$(api "$H/projects?name=dockerhub" | jq '.[] | select(.name=="dockerhub") | .project_id'); echo "project id=$PID"
```

![dockerhub 專案為 Proxy Cache，容量上限 30 GiB](./img/harbor-09-6-project.png)

*畫面佐證：dockerhub 專案為 Proxy Cache，容量上限 30 GiB*

## 7. 保留政策：Harbor 建立 proxy cache 專案時會自動產生一條預設政策（7 天、每天 00:00），改為只保留 14 天內被拉取過的映像檔、每天 03:00 執行（其餘自動刪除）；


明確包含沒有 tag 的映像檔（podman 以 GET 拉取時 Harbor 不會補 tag，快取的映像檔可能沒有 tag，也要依拉取時間到期）


```bash
RET=$(api "$H/projects/$PID/metadatas/retention_id" | jq -r .retention_id); echo "retention id=$RET"
api -o /dev/null -X PUT -d "{\"id\":$RET,\"algorithm\":\"or\",\"rules\":[{\"disabled\":false,\"action\":\"retain\",\"template\":\"nDaysSinceLastPull\",\"params\":{\"nDaysSinceLastPull\":14},\"tag_selectors\":[{\"kind\":\"doublestar\",\"decoration\":\"matches\",\"pattern\":\"**\",\"extras\":\"{\\\"untagged\\\":true}\"}],\"scope_selectors\":{\"repository\":[{\"kind\":\"doublestar\",\"decoration\":\"repoMatches\",\"pattern\":\"**\"}]}}],\"trigger\":{\"kind\":\"Schedule\",\"settings\":{\"cron\":\"0 0 3 * * *\"}},\"scope\":{\"level\":\"project\",\"ref\":$PID}}" -w 'update retention: HTTP %{http_code}\n' $H/retentions/$RET
```

![保留政策：保留 14 天內拉取過的映像檔，每天 03:00 執行](./img/harbor-09-7-retention.png)

*畫面佐證：保留政策：保留 14 天內拉取過的映像檔，每天 03:00 執行*

## 8. 垃圾回收（GC）排程：保留政策只刪除映像檔的參照，磁碟空間要等 GC 才真正釋放；每週日 04:00 執行（在每天 03:00 的保留政策之後）；


不刪除沒有 tag 的映像檔（delete_untagged=false）：podman 拉取的快取沒有 tag，若開啟會每週把仍在使用的快取清光，沒有 tag 的過期快取交給上一步的保留政策處理（已有排程則更新）


```bash
GC='{"schedule":{"type":"Custom","cron":"0 0 4 * * 0"},"parameters":{"delete_untagged":false,"workers":1}}'
if [ "$(api $H/system/gc/schedule | jq -r '.schedule.type // "None"')" = None ]; then api -o /dev/null -X POST -d "$GC" -w 'create gc schedule: HTTP %{http_code}\n' $H/system/gc/schedule; else api -o /dev/null -X PUT -d "$GC" -w 'update gc schedule: HTTP %{http_code}\n' $H/system/gc/schedule; fi
```

![GC 排程與執行紀錄](./img/harbor-09-8-gc.png)

*畫面佐證：GC 排程與執行紀錄*

## 9. 讀回專案設定、保留政策、GC 排程與容量上限

```bash
api "$H/projects/$PID" | jq -c '{name, registry_id, metadata}'
api "$H/retentions/$RET" | jq -c '{rules: [.rules[] | {action, template, params, tag_selectors}], trigger: .trigger.settings.cron}'
api $H/system/gc/schedule | jq -c '{schedule: .schedule.cron, parameters: (.job_parameters | fromjson)}'
api "$H/quotas?reference=project&reference_id=$PID" | jq -c '.[] | {hard, used}'
```

![經 proxy cache 快取的映像檔](./img/harbor-09-9-repos.png)

*畫面佐證：經 proxy cache 快取的映像檔*
