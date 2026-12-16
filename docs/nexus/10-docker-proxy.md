---
title: "第 10 章 建立 Docker Hub proxy 儲存庫"
sidebar_position: 10
---

# 第 10 章　建立 Docker Hub proxy 儲存庫

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本章以網頁操作。編號步驟對應截圖上的紅框「步驟N」；截圖來自驗證時以無頭瀏覽器實際照本章步驟點選建立的錄影存證（`ui-shots/nexus-10-gui.js`），最後一步的指令與錄影執行的指令檔相同（`nexus/steps/10-docker-proxy.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 以 admin 登入 Nexus 網頁並進入管理介面


事前準備 Docker Hub 帳號與 Personal Access Token（權限 Public Repo Read-only）；用瀏覽器開啟 `https://nexus.example.internal`。


本章以 Classic UI 操作：Nexus 3.99 登入後預設的新版介面（Nexus One UI）仍是預覽版，表單欄位不同。

1. Username 輸入 <u><strong>admin</strong></u>
2. Password 輸入 admin 密碼（第 7 章設定）
3. 按 Log in
4. 第一次登入會出現設定精靈（Let's Get You Set Up），按 Get Started；之後登入不會再出現，直接跳到步驟8
5. Accept reverse proxy headers 保持勾選（nginx 會帶 X-Forwarded-Host）
6. Configure Base URL Capability 保持不勾選
7. 按 Finish
8. 按右上角 Switch to Classic UI
9. 按 Use Classic UI
10. 按左側選單的齒輪圖示（Settings）

![以 admin 登入](./img/nexus-10-1-a-login.png)

*畫面：以 admin 登入*

![切換到 Classic UI](./img/nexus-10-1-d-classic.png)

*畫面：切換到 Classic UI*

![確認使用 Classic UI](./img/nexus-10-1-e-classic.png)

*畫面：確認使用 Classic UI*

![進入管理介面](./img/nexus-10-1-f-settings.png)

*畫面：進入管理介面*

## 2. 建立 Docker 專用的清除政策，刪除長期沒有被下載的 image


政策名稱 docker-90d-unused：90 天沒有被下載的元件刪除（容量上限由第 8 章 blob store 40 GiB soft quota 共同管制）。

1. 左側選單 Repository 底下點 Cleanup Policies
2. 按 Create Cleanup Policy
3. Name 輸入 <u><strong>docker&#45;90d&#45;unused</strong></u>
4. Format 選 <u><strong>docker</strong></u>
5. Description 輸入 <u><strong>docker components not downloaded for 90 days</strong></u>
6. 勾選 Component Usage
7. Component Usage 天數輸入 <u><strong>90</strong></u>
8. 按 Save

![進入清除政策](./img/nexus-10-2-a-nav.png)

*畫面：進入清除政策*

![清除政策 docker-90d-unused：90 天沒有被下載就刪除](./img/nexus-10-2-b-form.png)

*畫面：清除政策 docker-90d-unused：90 天沒有被下載就刪除*

## 3. 建立 Docker Hub proxy 儲存庫，讓 Harbor 經由 Nexus 拉取 Docker Hub image


儲存庫 dockerhub-proxy：上游 Docker Hub，用 Docker Hub 帳號登入（避免匿名拉取次數限制）；


connector 開在 8082（只在 Pod 內，由 nginx 的 dockerhub.nexus.example.internal 站台轉入），強制帳密驗證、關閉 v1 API。

1. 左側選單 Repository 底下點 Repositories
2. 按 Create repository
3. 選 <u><strong>docker &#40;proxy&#41;</strong></u>
4. Name 輸入 <u><strong>dockerhub&#45;proxy</strong></u>
5. Online 保持勾選
6. Repository Connectors 選 <u><strong>Other Connectors</strong></u>
7. 勾選 HTTP
8. HTTP 埠號輸入 <u><strong>8082</strong></u>
9. Allow Anonymous Docker Pulls 保持不勾選（強制帳密驗證）
10. Enable Docker V1 API 保持不勾選
11. Remote storage 輸入 <u><strong>https&#58;&#47;&#47;registry&#45;1&#46;docker&#46;io</strong></u>
12. Docker Index 選 <u><strong>Use Docker Hub</strong></u>
13. Auto blocking enabled 保持勾選
14. Maximum component age 輸入 <u><strong>1440</strong></u>
15. Maximum metadata age 保持 <u><strong>1440</strong></u>
16. Blob store 保持 <u><strong>default</strong></u>
17. Cleanup Policies 的 Available 清單點 docker-90d-unused
18. 按 > 移到 Applied
19. HTTP 區塊勾選 Authentication
20. Authentication type 保持 <u><strong>Username</strong></u>
21. Username 輸入 Docker Hub 帳號
22. Password 輸入 Docker Hub token（Nexus 以第 5 章的自訂金鑰加密保存，之後不會再顯示）
23. 按 Create repository

![進入儲存庫列表](./img/nexus-10-3-a-nav.png)

*畫面：進入儲存庫列表*

![選擇儲存庫類型](./img/nexus-10-3-b-recipe.png)

*畫面：選擇儲存庫類型*

![dockerhub-proxy：名稱與 Docker connector](./img/nexus-10-3-c-connector.png)

*畫面：dockerhub-proxy：名稱與 Docker connector*

![dockerhub-proxy：上游 Docker Hub](./img/nexus-10-3-d-proxy.png)

*畫面：dockerhub-proxy：上游 Docker Hub*

![dockerhub-proxy：儲存位置與清除政策](./img/nexus-10-3-e-storage.png)

*畫面：dockerhub-proxy：儲存位置與清除政策*

![dockerhub-proxy：以 Docker Hub 帳號登入上游（密碼欄只顯示圓點）](./img/nexus-10-3-f-auth.png)

*畫面：dockerhub-proxy：以 Docker Hub 帳號登入上游（密碼欄只顯示圓點）*

## 4. 建立只能讀取 Docker Hub proxy 的角色


角色 harbor-pull-role：只能讀取與瀏覽 dockerhub-proxy。

1. 左側選單 Security 底下點 Roles
2. 按 Create Role
3. Type 選 <u><strong>Nexus role</strong></u>
4. Role ID 輸入 <u><strong>harbor&#45;pull&#45;role</strong></u>
5. Role Name 輸入 <u><strong>harbor&#45;pull&#45;role</strong></u>
6. Role Description 輸入 <u><strong>read dockerhub&#45;proxy only</strong></u>
7. 按 Modify Applied Privileges
8. Filter 輸入 <u><strong>nx&#45;repository&#45;view&#45;docker&#45;dockerhub&#45;proxy</strong></u>（只列出這個儲存庫的使用權限）
9. 勾選 nx-repository-view-docker-dockerhub-proxy-read
10. 勾選 nx-repository-view-docker-dockerhub-proxy-browse
11. 按 Confirm
12. 按 Save

![進入角色列表](./img/nexus-10-4-a-nav.png)

*畫面：進入角色列表*

![角色 harbor-pull-role](./img/nexus-10-4-b-form.png)

*畫面：角色 harbor-pull-role*

![只給 dockerhub-proxy 的讀取與瀏覽權限](./img/nexus-10-4-c-privileges.png)

*畫面：只給 dockerhub-proxy 的讀取與瀏覽權限*

![儲存角色](./img/nexus-10-4-d-save.png)

*畫面：儲存角色*

## 5. 建立 Harbor 專用的唯讀帳號，並保存密碼供 Harbor 使用


帳號 harbor-pull（只有 harbor-pull-role），密碼存成 podman secret「nexus-harbor-pull」供 Harbor 第 9 章讀取。

1. 左側選單 Security 底下點 Users
2. 按 Create local user
3. ID 輸入 <u><strong>harbor&#45;pull</strong></u>
4. First name 輸入 <u><strong>Harbor</strong></u>
5. Last name 輸入 <u><strong>Pull</strong></u>
6. Email 輸入 <u><strong>harbor&#45;pull&#64;example&#46;internal</strong></u>
7. Password 輸入自訂的強密碼（建議 24 字元以上亂數）
8. Confirm password 再輸入一次
9. Status 選 <u><strong>Active</strong></u>
10. Roles 的 Available 清單點 harbor-pull-role
11. 按 > 移到 Granted
12. 按 Create local user
13. 在 10.0.0.72 以 nexus 帳號把同一組密碼存成 podman secret，輸入時不顯示（已存在時先 podman secret rm nexus-harbor-pull）：
```bash
read -rsp 'harbor-pull 密碼: ' P; echo
printf 'apiVersion: v1\nkind: Secret\nmetadata:\n  name: nexus-harbor-pull\ndata:\n  password: %s\n' "$(printf %s "$P" | base64 -w0)" | podman kube play -; unset P
```

![進入使用者列表](./img/nexus-10-5-a-nav.png)

*畫面：進入使用者列表*

![Harbor 專用帳號 harbor-pull（密碼欄只顯示圓點）](./img/nexus-10-5-b-form.png)

*畫面：Harbor 專用帳號 harbor-pull（密碼欄只顯示圓點）*

## 6. 驗證網頁操作的結果與 Docker 入口的存取控制

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
U=https://nexus.example.internal
A() {
  curl -s \
    -K <(printf 'user = "admin:%s"\n' "$(podman secret inspect --showsecret --format '{{.SecretData}}' nexus-admin | sed -n 's/^  password: //p' | base64 -d)") \
    --cacert ~/root_ca.crt "$@"
}
J=$(A $U/service/rest/internal/cleanup-policies/docker-90d-unused \
  | jq -c '{name, format, notes, criteriaLastDownloaded}')
echo "$J"
jq -e '.format == "docker" and .criteriaLastDownloaded == 90' <<<"${J:-null}" >/dev/null \
  && echo "PASS: cleanup policy docker-90d-unused (docker, 90 days unused)"
J=$(A $U/service/rest/v1/repositories/docker/proxy/dockerhub-proxy \
  | jq -c '{name, online, proxy: .proxy, auth: .httpClient.authentication | {type, username: (.username|length|tostring + " chars")}, autoBlock: .httpClient.autoBlock, docker, dockerProxy: .dockerProxy.indexType, storage, cleanup}')
echo "$J"
jq -e '.online and .proxy.remoteUrl == "https://registry-1.docker.io" and .proxy.contentMaxAge == 1440 and .proxy.metadataMaxAge == 1440 and .auth.type == "username" and .autoBlock and .docker.httpPort == 8082 and .docker.forceBasicAuth and (.docker.v1Enabled | not) and .dockerProxy == "HUB" and .storage.blobStoreName == "default" and .cleanup.policyNames == ["docker-90d-unused"]' \
  <<<"${J:-null}" >/dev/null \
  && echo "PASS: dockerhub-proxy settings match chapter 10"
J=$(A $U/service/rest/v1/security/roles/harbor-pull-role \
  | jq -c '{id, description, privileges: (.privileges | sort), roles}')
echo "$J"
jq -e '.privileges == ["nx-repository-view-docker-dockerhub-proxy-browse", "nx-repository-view-docker-dockerhub-proxy-read"] and .roles == []' \
  <<<"${J:-null}" >/dev/null \
  && echo "PASS: harbor-pull-role grants only read and browse on dockerhub-proxy"
J=$(A "$U/service/rest/v1/security/users?userId=harbor-pull" \
  | jq -c '.[] | select(.userId == "harbor-pull") | {userId, status, roles}')
echo "$J"
jq -e '.status == "active" and .roles == ["harbor-pull-role"]' <<<"${J:-null}" >/dev/null \
  && echo "PASS: user harbor-pull is active with harbor-pull-role only"
podman secret inspect --showsecret --format '{{.SecretData}}' nexus-harbor-pull \
  | awk '/^  password: /{print "nexus-harbor-pull password length (base64)=" length($2)}'
podman exec nexus-nginx wget -q -S -O /dev/null http://127.0.0.1:8082/v2/ 2>&1 | sed -n 1p || true
AN=$(curl -s --cacert ~/root_ca.crt -o /dev/null \
  -w '%{http_code}' https://dockerhub.nexus.example.internal/v2/)
echo "anonymous /v2/: HTTP $AN"
H=$(curl -s \
  -K <(printf 'user = "harbor-pull:%s"\n' "$(podman secret inspect --showsecret --format '{{.SecretData}}' nexus-harbor-pull | sed -n 's/^  password: //p' | base64 -d)") \
  --cacert ~/root_ca.crt -o /dev/null \
  -w '%{http_code}' https://dockerhub.nexus.example.internal/v2/)
echo "harbor-pull /v2/: HTTP $H"
[ "$AN" = 401 ] \
  && [ "$H" = 200 ] \
  && echo "PASS: Docker endpoint requires auth and accepts the harbor-pull account"
```

- `export XDG_RUNTIME_DIR=/run/user/$(id -u)`：systemd user 環境變數，podman 與 systemctl --user 需要
- `A()`：API 呼叫函式；`curl -K <(...)` 從 process substitution 讀入 `user = "admin:<密碼>"` 設定，密碼取自 podman secret「nexus-admin」，不出現在指令列或畫面
- `jq -e`：條件不成立時回傳非 0，就不會印出 PASS；清除政策、儲存庫、角色與帳號四項讀回後，逐項比對前 5 步的網頁設定
- `cleanup-policies/docker-90d-unused`：清除政策的格式為 docker、天數為 90
- `repositories/docker/proxy/dockerhub-proxy`：讀回儲存庫設定（Nexus 不會回傳上游密碼，帳號只顯示長度），比對上游 `https://registry-1.docker.io`、`contentMaxAge`/`metadataMaxAge` 1440、帳密驗證、`autoBlock`、`httpPort` 8082、`forceBasicAuth`、v1 API 關閉、`indexType` HUB、blob store default 與清除政策
- `security/roles/harbor-pull-role`：權限只有 dockerhub-proxy 的 read 與 browse，沒有繼承其他角色
- `security/users?userId=harbor-pull`：帳號為 active，且只有 harbor-pull-role
- `awk '/^  password: /{...}'`：只印出 secret「nexus-harbor-pull」密碼的 base64 長度，確認 secret 存在而不顯示內容
- `podman exec nexus-nginx wget -q -S -O /dev/null http://127.0.0.1:8082/v2/`：從 Pod 內確認 connector 8082 有回應，只印第一行狀態
- `AN=$(curl ... https://dockerhub.nexus.example.internal/v2/)`：經 nginx 的 Docker 入口匿名存取，必須 401
- `H=$(curl -s -K <(printf 'user = "harbor-pull:%s"\n' ...))`：用 harbor-pull 帳密存取 /v2/，必須 200；密碼取自 secret，不出現在指令列

![Harbor 拉取後，dockerhub-proxy 已快取的 image（第 10 章其他步驟的畫面由 nexus-10-gui.js 實際點選時截取）](./img/nexus-10-6-browse.png)

*畫面：Harbor 拉取後，dockerhub-proxy 已快取的 image（第 10 章其他步驟的畫面由 nexus-10-gui.js 實際點選時截取）*
