---
title: "附錄 A 以 API 建立第 9 章的 Proxy Cache 設定（自動化重建用，結果與第 9 章網頁操作相同；執行後再跑第 9 章第 9 步驗證）"
sidebar_position: 12
---

# 附錄 A　以 API 建立第 9 章的 Proxy Cache 設定（自動化重建用，結果與第 9 章網頁操作相同；執行後再跑第 9 章第 9 步驗證）

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/90-proxy-cache-api.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 設定防火牆，只放行 Harbor 網路連到 Nexus

```bash
firewall-cmd --permanent --direct --add-rule ipv4 filter DOCKER-USER -1 -i harbor0 \
  -d 10.0.0.72 -p tcp --dport 443 -j ACCEPT
firewall-cmd --reload
iptables -S DOCKER-USER
```

- `-1`：優先序 -1，排在第 5 章離線規則（優先序 0，丟棄 harbor0 往外的新連線）之前
- `-i harbor0 -d 10.0.0.72 -p tcp --dport 443 -j ACCEPT`：只放行 Harbor 網路到 Nexus 的 https（10.0.0.72:443）
- `iptables -S DOCKER-USER`：列出 DOCKER-USER chain 的規則，確認順序

## 2. 確認 Harbor 能以 TLS 連上 Nexus 的 Docker 入口

```bash
docker exec harbor-core curl -sS -o /dev/null -w \
  'harbor-core -> dockerhub.nexus.example.internal/v2/: HTTP %{http_code}\n' \
  https://dockerhub.nexus.example.internal/v2/
```

- `docker exec harbor-core curl`：在 harbor-core 容器內連線，使用容器的信任清單（第 5 章 storage_service.ca_bundle 注入的內部 Root CA）
- `-o /dev/null -w '... HTTP %{http_code}\n'`：只印出 HTTP 狀態碼
- 未帶帳密應回 401：TLS 驗證成功、需要登入

## 3. 定義 Harbor API 呼叫函式

```bash
api() {
  curl -sS -K <(sed 's/^/user = "admin:/; s/$/"/' /etc/harbor/secrets/admin-password) \
    --cacert /etc/pki/ca-trust/source/anchors/internal-root-ca.crt \
    -H 'Content-Type: application/json' "$@"
}
H=https://harbor.example.internal/api/v2.0
```

- `curl -K <(sed ...)`：從 process substitution 讀入 `user = "admin:<密碼>"` 設定，密碼取自 /etc/harbor/secrets/admin-password，不出現在指令列或畫面
- 設定檔以 process substitution 傳入而不從 stdin 讀：stdin 留給 `-d @-` 傳 JSON
- `--cacert /etc/pki/ca-trust/source/anchors/internal-root-ca.crt`：以內部 Root CA 驗證 Harbor 憑證
- `-H 'Content-Type: application/json'`：請求內容為 JSON
- `"$@"`：其餘參數原樣傳給 curl
- `H=https://harbor.example.internal/api/v2.0`：Harbor API v2.0 的位址

## 4. 建立連到 Nexus Docker 入口的 Registry endpoint，已存在則更新帳密


Nexus 端更換 harbor-pull 密碼後重跑本章即可同步。


```bash
RID=$(api "$H/registries?q=name%3Dnexus-dockerhub" | jq '.[0].id // empty')
[ -n "$RID" ] \
  || sudo -u ops ssh -n 10.0.0.72 \
    "sudo su - nexus -c 'podman secret inspect --showsecret --format \"{{.SecretData}}\" nexus-harbor-pull'" \
  | sed -n 's/^  password: //p' \
  | base64 -d \
  | jq -R -s \
    '{name:"nexus-dockerhub", type:"docker-registry", url:"https://dockerhub.nexus.example.internal", insecure:false, description:"Docker Hub via Nexus (10.0.0.72)", credential:{type:"basic", access_key:"harbor-pull", access_secret:.}}' \
  | api -o /dev/null -X POST -d @- -w 'create registry: HTTP %{http_code}\n' $H/registries
[ -z "$RID" ] \
  || sudo -u ops ssh -n 10.0.0.72 \
    "sudo su - nexus -c 'podman secret inspect --showsecret --format \"{{.SecretData}}\" nexus-harbor-pull'" \
  | sed -n 's/^  password: //p' \
  | base64 -d \
  | jq -R -s '{credential_type:"basic", access_key:"harbor-pull", access_secret:.}' \
  | api -o /dev/null -X PUT -d @- -w 'update registry credential: HTTP %{http_code}\n' \
    $H/registries/$RID
RID=$(api "$H/registries?q=name%3Dnexus-dockerhub" | jq '.[0].id'); echo "registry id=$RID"
```

- `jq '.[0].id // empty'`：取出 endpoint「nexus-dockerhub」的 id，不存在時為空字串
- `[ -n "$RID" ] ||`：不存在才建立；`[ -z "$RID" ] ||`：已存在才更新
- `sudo -u ops ssh -n 10.0.0.72 "sudo su - nexus -c 'podman secret inspect --showsecret ...'"`：從 Nexus 主機的 podman secret「nexus-harbor-pull」讀出密碼
- `sed -n 's/^  password: //p' | base64 -d`：取出 secret 中的 password 欄位並解碼
- `jq -R -s '{...access_secret:.}'`：把 stdin 整份當成字串放進 JSON 的 `access_secret`，密碼經管線傳遞，不顯示
- `type:"docker-registry"`：類型 Docker Registry
- `url:"https://dockerhub.nexus.example.internal"`：Nexus 的 Docker 入口
- `insecure:false`：驗證遠端憑證
- `credential:{type:"basic", access_key:"harbor-pull", ...}`：以帳密登入，帳號 harbor-pull
- `api -X POST -d @- ... $H/registries`：從 stdin 讀 JSON 建立 endpoint
- `api -X PUT -d @- ... $H/registries/$RID`：只更新帳密欄位（`credential_type`、`access_key`、`access_secret`）
- `-o /dev/null -w '... HTTP %{http_code}\n'`：只印出 HTTP 狀態碼
- 最後一行重新查詢 id 並顯示

## 5. 測試 Harbor 能否登入 Nexus

```bash
api -o /dev/null -X POST -d "{\"id\":$RID}" -w 'ping registry: HTTP %{http_code}\n' \
  $H/registries/ping
api "$H/registries/$RID" \
  | jq -c \
    '{name, type, url, status, insecure, credential: {type: .credential.type, access_key: .credential.access_key}}'
```

- `registries/ping` 與 `{"id":$RID}`：Harbor 以 harbor-pull 帳號登入 Nexus，成功才回 200
- `jq -c '{...}'`：顯示 endpoint 設定，帳密只取帳號，不顯示密碼

## 6. 建立經由 Nexus 快取 Docker Hub 映像檔的 Proxy Cache 專案

```bash
PID=$(api "$H/projects?name=dockerhub" | jq '.[] | select(.name=="dockerhub") | .project_id')
[ -n "$PID" ] \
  || api -o /dev/null -X POST -d \
    "{\"project_name\":\"dockerhub\",\"registry_id\":$RID,\"storage_limit\":32212254720,\"metadata\":{\"public\":\"false\",\"auto_scan\":\"true\"}}" \
    -w 'create project: HTTP %{http_code}\n' $H/projects
PID=$(api "$H/projects?name=dockerhub" | jq '.[] | select(.name=="dockerhub") | .project_id')
echo "project id=$PID"
```

- `jq '.[] | select(.name=="dockerhub") | .project_id'`：名稱查詢是模糊比對，只取名稱完全相同的專案 id
- `[ -n "$PID" ] ||`：專案已存在則略過
- `project_name`：專案「dockerhub」
- `registry_id`：指向上一步的 endpoint，成為 Proxy Cache 專案
- `storage_limit`：32212254720 bytes = 30 GiB（.71 可用約 54 GiB；超過上限時新的映像檔無法再快取）
- `public`：`"false"`，私有專案
- `auto_scan`：`"true"`，推入/快取時自動以 Trivy 掃描

## 7. 設定保留政策，自動刪除一段時間沒有被拉取的快取映像檔


Harbor 建立 proxy cache 專案時會自動產生一條預設政策（7 天、每天 00:00），本步驟把它整份改寫。


```bash
RET=$(api "$H/projects/$PID/metadatas/retention_id" | jq -r .retention_id); echo "retention id=$RET"
api -o /dev/null -X PUT -d \
  "{\"id\":$RET,\"algorithm\":\"or\",\"rules\":[{\"disabled\":false,\"action\":\"retain\",\"template\":\"nDaysSinceLastPull\",\"params\":{\"nDaysSinceLastPull\":14},\"tag_selectors\":[{\"kind\":\"doublestar\",\"decoration\":\"matches\",\"pattern\":\"**\",\"extras\":\"{\\\"untagged\\\":true}\"}],\"scope_selectors\":{\"repository\":[{\"kind\":\"doublestar\",\"decoration\":\"repoMatches\",\"pattern\":\"**\"}]}}],\"trigger\":{\"kind\":\"Schedule\",\"settings\":{\"cron\":\"0 0 3 * * *\"}},\"scope\":{\"level\":\"project\",\"ref\":$PID}}" \
  -w 'update retention: HTTP %{http_code}\n' $H/retentions/$RET
```

- `projects/$PID/metadatas/retention_id`：取得專案自動產生的保留政策 id
- `PUT $H/retentions/$RET`：以整份 JSON 取代該政策
- `"action":"retain"`、`"template":"nDaysSinceLastPull"`、`"nDaysSinceLastPull":14`：只保留 14 天內被拉取過的映像檔，其餘自動刪除
- `scope_selectors.repository` 的 `"repoMatches"` `"**"`：套用到所有儲存庫
- `tag_selectors` 的 `"matches"` `"**"`：套用到所有 tag
- `"extras":"{\"untagged\":true}"`：明確包含沒有 tag 的映像檔（podman 以 GET 拉取時 Harbor 不會補 tag，快取的映像檔可能沒有 tag，也要依拉取時間到期）
- `"trigger":{"kind":"Schedule","settings":{"cron":"0 0 3 * * *"}}`：每天 03:00 執行；Harbor 的 cron 有 6 個欄位，第一欄是秒
- `"scope":{"level":"project","ref":$PID}`：政策屬於這個專案

## 8. 設定垃圾回收（GC）排程，釋放保留政策刪除後的磁碟空間


保留政策只刪除映像檔的參照，磁碟空間要等 GC 才真正釋放。


```bash
GC='{"schedule":{"type":"Custom","cron":"0 0 4 * * 0"},"parameters":{"delete_untagged":false,"workers":1}}'
if [ "$(api $H/system/gc/schedule | jq -r '.schedule.type // "None"')" = None ]; then
  api -o /dev/null -X POST -d "$GC" -w 'create gc schedule: HTTP %{http_code}\n' \
    $H/system/gc/schedule
else
  api -o /dev/null -X PUT -d "$GC" -w 'update gc schedule: HTTP %{http_code}\n' \
    $H/system/gc/schedule
fi
```

- `"type":"Custom","cron":"0 0 4 * * 0"`：每週日 04:00 執行，在每天 03:00 的保留政策之後
- `"delete_untagged":false`：不刪除沒有 tag 的映像檔；podman 拉取的快取沒有 tag，若開啟會每週把仍在使用的快取清光，沒有 tag 的過期快取交給上一步的保留政策處理
- `"workers":1`：GC 使用 1 個 worker
- `.schedule.type // "None"`：目前沒有排程時為 None，用 POST 建立；已有排程則用 PUT 更新
