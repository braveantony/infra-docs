---
title: "第 10 章 建立 client 拉取用的 robot 帳號，提供 Root CA 下載，並把帳號密碼交給 client"
sidebar_position: 10
---

# 第 10 章　建立 client 拉取用的 robot 帳號，提供 Root CA 下載，並把帳號密碼交給 client

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/10-client-robot.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 準備 Harbor API 呼叫環境

```bash
CA=/etc/pki/ca-trust/source/anchors/internal-root-ca.crt
H=https://harbor.example.internal/api/v2.0
SECRET=/etc/harbor/secrets/robot-client-pull
api() {
  curl -sS -K <(sed 's/^/user = "admin:/; s/$/"/' /etc/harbor/secrets/admin-password) \
    --cacert "$CA" -H 'Content-Type: application/json' "$@"
}
```

- `CA`：內部 Root CA，用來驗證 Harbor 憑證
- `H`：Harbor API v2.0 的位址
- `SECRET`：robot 帳號密碼要存放的檔案
- `-K <(sed ...)`：admin 密碼從檔案帶入 curl，不出現在指令列與畫面

## 2. 重跑時先刪除舊的 robot 帳號，舊密碼隨之失效

```bash
PID=$(api "$H/projects?name=dockerhub" | jq '.[] | select(.name == "dockerhub") | .project_id')
OLD=$(api "$H/robots?q=Level%3Dproject,ProjectID%3D$PID" \
  | jq '.[] | select(.name == "robot$dockerhub+client-pull") | .id')
[ -z "$OLD" ] || api -X DELETE -o /dev/null -w 'old robot: HTTP %{http_code}\n' "$H/robots/$OLD"
```

- `PID`：dockerhub 專案的 id；專案以網頁重建後 id 會改變，所以每次查詢
- `q=Level%3Dproject,ProjectID%3D$PID`：列出這個專案的 robot 帳號；專案層級的 robot 帳號只能這樣查到
- `[ -z "$OLD" ] ||`：第一次執行時沒有舊帳號，不刪除

## 3. 建立只能從 dockerhub 專案拉取映像檔的 robot 帳號，密碼存成只有 root 可讀的檔案


client 不使用 admin 帳號：robot 帳號外洩時，影響只限於從這個專案拉取映像檔


```bash
ROBOT='{
  "name": "client-pull",
  "description": "client 經 proxy cache 拉取 Docker Hub 映像檔（唯讀）",
  "level": "project",
  "duration": 365,
  "permissions": [{"kind": "project", "namespace": "dockerhub",
                   "access": [{"resource": "repository", "action": "pull"}]}]
}'
api -X POST -d "$ROBOT" "$H/robots" | jq -r .secret | (umask 077; cat > "$SECRET")
echo "secret length=$(tr -d '\n' < "$SECRET" | wc -c)"; ls -l "$SECRET"
```

- `"level": "project"`、`"namespace": "dockerhub"`：只對 dockerhub 專案有效
- `{"resource": "repository", "action": "pull"}`：唯一的權限是拉取，不能推送、刪除或管理專案
- `"duration": 365`：365 天後到期，到期前重跑本章即可換發
- `jq -r .secret`：密碼只在建立時回傳這一次，直接寫入 0600 檔案，不顯示
- `wc -c`、`ls -l`：只確認密碼長度與檔案權限

## 4. 確認 robot 帳號的權限與到期日

```bash
J=$(api "$H/robots?q=Level%3Dproject,ProjectID%3D$PID" \
  | jq -c '.[] | select(.name == "robot$dockerhub+client-pull")')
jq -c '{name, duration, expires: (.expires_at | todate), permissions}' <<<"$J"
WANT='[{"kind":"project","namespace":"dockerhub","access":[{"resource":"repository","action":"pull"}]}]'
jq -e --argjson w "$WANT" '.permissions == $w and .duration == 365 and (.disable | not)' \
  <<<"${J:-null}" >/dev/null && echo "PASS: robot account can only pull from project dockerhub"
```

- `robot$dockerhub+client-pull`：robot 帳號的完整名稱，格式為 `robot$<專案>+<名稱>`，client 以這個名稱登入
- `expires_at | todate`：把到期時間轉成可讀的日期
- `${J:-null}`：查不到帳號時讓檢查失敗；jq 1.6 收到空輸入時 `-e` 仍回傳 0

## 5. 讓 client 能從 Harbor API 下載內部 Root CA，並顯示要交給 client 核對的指紋

```bash
install -D -m 0644 "$CA" /var/lib/harbor/ca_download/ca.crt
curl -sS --cacert "$CA" "$H/systeminfo/getcert" | cmp - "$CA" \
  && echo "PASS: Harbor API serves the Root CA"
openssl x509 -in /var/lib/harbor/ca_download/ca.crt -noout -enddate -fingerprint -sha256
```

- `/var/lib/harbor/ca_download/ca.crt`：Harbor 的 `getcert` API 與網頁「REGISTRY CERTIFICATE」按鈕提供的檔案
- 用 Step CA 簽發的憑證時 Harbor 不會自動放這個檔，要自己放；放好立即生效，不需重啟
- `install -D -m 0644`：目錄不存在就建立；Root CA 是公開資料，任何人都可讀
- `cmp -`：確認 API 回傳的內容與 Root CA 檔案相同
- `-fingerprint -sha256`：交給 client 核對的指紋（寫在第 11 章第 2 步）
- `-enddate`：Root CA 到期日；Root CA 換發後要重做本步驟，並更新第 11 章的指紋

## 6. 把 robot 密碼交給 client，存成只有 client 帳號可讀的檔案

```bash
CLIENT=10.0.0.3
DEST='mkdir -p -m 700 ~/harbor-client && umask 077 && cat > ~/harbor-client/robot-client-pull'
cat "$SECRET" | sudo -u ops ssh "$CLIENT" "$DEST"
sudo -u ops ssh -n "$CLIENT" 'ls -l ~/harbor-client/robot-client-pull'
```

- `CLIENT`：要使用 Harbor 的 client 主機，換成你的 client；有多台就每台各做一次
- `cat ... | ssh ... "$DEST"`：密碼經 SSH 管線傳遞，不經過指令列、不留在其他主機
- `sudo -u ops`：以有 client SSH 金鑰的管理帳號連線
- `mkdir -m 700`、`umask 077`：目錄與密碼檔只有 client 帳號可讀
- 沒有 SSH 連線時，改用其他安全管道交付；密碼不要經由聊天或郵件傳送
