---
title: "第 9 章 Harbor 經由 Nexus 拉取 Docker Hub image"
sidebar_position: 9
---

# 第 9 章　Harbor 經由 Nexus 拉取 Docker Hub image

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本章以網頁操作。編號步驟對應截圖上的紅框「步驟N」；截圖來自驗證時以無頭瀏覽器實際照本章步驟點選建立的錄影存證（`ui-shots/harbor-09-gui.js`），最後一步的指令與錄影執行的指令檔相同（`harbor/steps/09-proxy-cache.sh`）。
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

- `docker exec harbor-core curl`：在 harbor-core container 內連線，使用 container 的信任清單（第 5 章 storage_service.ca_bundle 注入的內部 Root CA）
- `-o /dev/null -w '... HTTP %{http_code}\n'`：只印出 HTTP 狀態碼
- 未帶帳密應回 401：TLS 驗證成功、需要登入

## 3. 以 admin 登入 Harbor 網頁


用瀏覽器開啟 `https://harbor.example.internal`。

1. Username 輸入 <u><strong>admin</strong></u>
2. Password 輸入 admin 密碼（第 5 章產生，存在 /etc/harbor/secrets/admin-password）
3. 按 LOG IN

![以 admin 登入 Harbor](./img/harbor-09-3-a-login.png)

*畫面：以 admin 登入 Harbor*

## 4. 新增連到 Nexus Docker 入口的 Registry endpoint


Endpoint「nexus-dockerhub」：類型 Docker Registry，網址為 Nexus 的 Docker 入口，以 Nexus 第 10 章建立的唯讀帳號 harbor-pull 登入。

1. 左側選單 Administration 底下點 Registries
2. 按 NEW ENDPOINT
3. Provider 選 <u><strong>Docker Registry</strong></u>
4. Name 輸入 <u><strong>nexus&#45;dockerhub</strong></u>
5. Description 輸入 <u><strong>Docker Hub via Nexus &#40;10&#46;0&#46;0&#46;72&#41;</strong></u>
6. Endpoint URL 輸入 <u><strong>https&#58;&#47;&#47;dockerhub&#46;nexus&#46;example&#46;internal</strong></u>
7. Access ID 輸入 <u><strong>harbor&#45;pull</strong></u>
8. Access Secret 輸入 harbor-pull 的密碼（Nexus 第 10 章第 5 步設定，存在 Nexus 主機的 podman secret nexus-harbor-pull）
9. Verify Remote Cert 保持勾選（Harbor 已信任內部 Root CA）
10. 按 TEST CONNECTION，畫面出現 Connection tested successfully
11. 按 OK

![進入 Registries](./img/harbor-09-4-a-nav.png)

*畫面：進入 Registries*

![Registry endpoint nexus-dockerhub（Access Secret 欄只顯示圓點）](./img/harbor-09-4-b-form.png)

*畫面：Registry endpoint nexus-dockerhub（Access Secret 欄只顯示圓點）*

## 5. 建立經由 Nexus 快取 Docker Hub image 的 Proxy Cache 專案


專案「dockerhub」：私有，指向上一步的 endpoint；容量上限 30 GiB（.71 可用約 54 GiB；超過上限時新的 image 無法再快取）。

1. 左側選單點 Projects
2. 按 NEW PROJECT
3. Project Name 輸入 <u><strong>dockerhub</strong></u>
4. Access Level 的 Public 保持不勾選
5. Project quota limits 輸入 <u><strong>30</strong></u>
6. 容量單位選 <u><strong>GiB</strong></u>
7. 開啟 Proxy Cache
8. Endpoint 選 <u><strong>nexus&#45;dockerhub</strong></u>
9. 按 OK

![進入專案列表](./img/harbor-09-5-a-nav.png)

*畫面：進入專案列表*

![Proxy Cache 專案 dockerhub，容量上限 30 GiB](./img/harbor-09-5-b-form.png)

*畫面：Proxy Cache 專案 dockerhub，容量上限 30 GiB*

## 6. 讓快取的 image 自動以 Trivy 掃描


使用第 6 章載入的離線資料庫。

1. 專案列表點 dockerhub
2. 點 Configuration 分頁
3. 勾選 Automatically scan images on push
4. 按 SAVE

![開啟專案 dockerhub](./img/harbor-09-6-a-project.png)

*畫面：開啟專案 dockerhub*

![推入／快取時自動掃描](./img/harbor-09-6-b-config.png)

*畫面：推入／快取時自動掃描*

## 7. 設定保留政策，自動刪除一段時間沒有被拉取的快取 image


Harbor 建立 proxy cache 專案時會自動產生一條規則（保留 7 天內拉取過的 image）；改為保留 14 天內被拉取過的 image、每天 03:00 執行（其餘自動刪除）；


明確包含沒有 tag 的 image（podman 以 GET 拉取時 Harbor 不會補 tag，快取的 image 可能沒有 tag，也要依拉取時間到期）。

1. 專案列表點 dockerhub
2. 點 Policy 分頁
3. 規則左側按 ACTION
4. 按 Edit
5. For the repositories 保持 <u><strong>matching &#42;&#42;</strong></u>
6. By artifact count or number of days 選 <u><strong>retain the artifacts pulled within the last &#35; days</strong></u>
7. 天數輸入 <u><strong>14</strong></u>
8. Tags 保持 <u><strong>matching &#42;&#42;</strong></u>
9. 勾選 untagged artifacts
10. 按 SAVE
11. Schedule 旁按 EDIT
12. 排程選 <u><strong>Custom</strong></u>
13. Cron 輸入 <u><strong>0 0 3 &#42; &#42; &#42;</strong></u>
14. 按 SAVE
15. 確認視窗（提醒保留政策刪除的 image 無法復原）按 OK

![開啟專案 dockerhub](./img/harbor-09-7-a-project.png)

*畫面：開啟專案 dockerhub*

![保留政策分頁](./img/harbor-09-7-b-policy.png)

*畫面：保留政策分頁*

![編輯規則](./img/harbor-09-7-c-menu.png)

*畫面：編輯規則*

![保留 14 天內拉取過的 image（含沒有 tag 的）](./img/harbor-09-7-d-rule.png)

*畫面：保留 14 天內拉取過的 image（含沒有 tag 的）*

![編輯保留政策排程](./img/harbor-09-7-e-schedule.png)

*畫面：編輯保留政策排程*

![保留政策每天 03:00 執行](./img/harbor-09-7-f-schedule.png)

*畫面：保留政策每天 03:00 執行*

![確認保留政策排程](./img/harbor-09-7-g-confirm.png)

*畫面：確認保留政策排程*

## 8. 設定垃圾回收排程，釋放保留政策刪除後的磁碟空間


保留政策只刪除 image 的參照，磁碟空間要等 GC 才真正釋放；每週日 04:00 執行（在每天 03:00 的保留政策之後）。


不刪除沒有 tag 的 image：podman 拉取的快取沒有 tag，若開啟會每週把仍在使用的快取清光，沒有 tag 的過期快取交給上一步的保留政策處理。

1. 左側選單 Administration 底下點 Clean Up
2. Allow garbage collection on untagged artifacts 保持關閉
3. Schedule 旁按 EDIT
4. 排程選 <u><strong>Custom</strong></u>
5. Cron 輸入 <u><strong>0 0 4 &#42; &#42; 0</strong></u>
6. 按 SAVE

![GC 不刪除沒有 tag 的 image](./img/harbor-09-8-a-gc.png)

*畫面：GC 不刪除沒有 tag 的 image*

![GC 每週日 04:00](./img/harbor-09-8-b-gc.png)

*畫面：GC 每週日 04:00*

## 9. 驗證網頁操作的結果

```bash
api() {
  curl -sS -K <(sed 's/^/user = "admin:/; s/$/"/' /etc/harbor/secrets/admin-password) \
    --cacert /etc/pki/ca-trust/source/anchors/internal-root-ca.crt \
    -H 'Content-Type: application/json' "$@"
}
H=https://harbor.example.internal/api/v2.0
J=$(api "$H/registries?q=name%3Dnexus-dockerhub" \
  | jq -c \
    '.[0] | {id, name, type, url, insecure, status, credential: {type: .credential.type, access_key: .credential.access_key}}')
echo "$J"
RID=$(jq .id <<<"$J")
jq -e \
  '.type == "docker-registry" and .url == "https://dockerhub.nexus.example.internal" and (.insecure | not) and .credential.access_key == "harbor-pull"' \
  <<<"${J:-null}" >/dev/null \
  && echo \
    "PASS: registry endpoint nexus-dockerhub points to Nexus with harbor-pull and verifies the certificate"
P=$(api -o /dev/null -X POST -d "{\"id\":$RID}" -w '%{http_code}' $H/registries/ping)
echo "ping registry: HTTP $P"
[ "$P" = 200 ] && echo "PASS: Harbor logs in to Nexus as harbor-pull"
J=$(api "$H/projects?name=dockerhub" \
  | jq -c '.[] | select(.name == "dockerhub") | {project_id, name, registry_id, metadata}')
echo "$J"
PID=$(jq .project_id <<<"$J")
jq -e --argjson r "$RID" \
  '.registry_id == $r and .metadata.public == "false" and .metadata.auto_scan == "true"' \
  <<<"${J:-null}" >/dev/null \
  && echo "PASS: project dockerhub is a private proxy cache of nexus-dockerhub with auto scan"
J=$(api "$H/quotas?reference=project&reference_id=$PID" | jq -c '.[0] | {hard, used}'); echo "$J"
jq -e '.hard.storage == 32212254720' <<<"${J:-null}" >/dev/null \
  && echo "PASS: project quota is 30 GiB"
RET=$(api "$H/projects/$PID/metadatas/retention_id" | jq -r .retention_id)
J=$(api "$H/retentions/$RET" \
  | jq -c \
    '{rules: [.rules[] | select(.disabled | not) | {action, template, params, repo: .scope_selectors.repository[0] | {decoration, pattern}, tags: .tag_selectors[0] | {decoration, pattern, extras}}], cron: .trigger.settings.cron}')
echo "$J"
jq -e \
  '(.rules | length) == 1 and .rules[0].action == "retain" and .rules[0].template == "nDaysSinceLastPull" and .rules[0].params.nDaysSinceLastPull == 14 and .rules[0].repo == {decoration: "repoMatches", pattern: "**"} and .rules[0].tags.decoration == "matches" and .rules[0].tags.pattern == "**" and (.rules[0].tags.extras | fromjson | .untagged) and .cron == "0 0 3 * * *"' \
  <<<"${J:-null}" >/dev/null \
  && echo "PASS: retention keeps images pulled within 14 days (untagged included), daily at 03:00"
J=$(api $H/system/gc/schedule \
  | jq -c '{cron: .schedule.cron, parameters: (.job_parameters | fromjson)}')
echo "$J"
jq -e '.cron == "0 0 4 * * 0" and .parameters.delete_untagged == false' <<<"${J:-null}" >/dev/null \
  && echo "PASS: GC runs Sundays at 04:00 and keeps untagged artifacts"
```

- `api()`：Harbor API 呼叫函式；`curl -K <(sed ...)` 從 process substitution 讀入 `user = "admin:<密碼>"` 設定，密碼取自 /etc/harbor/secrets/admin-password，不出現在指令列或畫面
- `--cacert /etc/pki/ca-trust/source/anchors/internal-root-ca.crt`：以內部 Root CA 驗證 Harbor 憑證
- `H=https://harbor.example.internal/api/v2.0`：Harbor API v2.0 的位址
- `jq -e`：條件不成立時回傳非 0，就不會印出 PASS；以 API 讀回 endpoint、專案、容量上限、保留政策與 GC 排程，逐項比對第 4–8 步的網頁設定
- `registries?q=name%3Dnexus-dockerhub`：endpoint 類型為 docker-registry、網址為 `https://dockerhub.nexus.example.internal`、`insecure` 為 false（驗證憑證）、帳號為 harbor-pull；只取出帳號，不顯示密碼
- `registries/ping`：Harbor 以 harbor-pull 登入 Nexus 成功才回 200
- `projects?name=dockerhub`：專案的 `registry_id` 指向 nexus-dockerhub，`public` 為 false、`auto_scan` 為 true
- `quotas?reference=project&reference_id=$PID`：`hard.storage` 為 32212254720 bytes（30 GiB）
- `projects/$PID/metadatas/retention_id` 與 `retentions/$RET`：只有一條啟用中的規則，`retain` 搭配 `nDaysSinceLastPull` 14 天、儲存庫與 tag 都是 `**`、tag 選擇器的 `extras` 含 `untagged`、排程 `0 0 3 * * *`
- `system/gc/schedule`：排程 `0 0 4 * * 0`（週日 04:00），`delete_untagged` 為 false
- Harbor 的 cron 有 6 個欄位，第一欄是秒

![經 proxy cache 快取的 image](./img/harbor-09-9-repos.png)

*畫面：經 proxy cache 快取的 image*
