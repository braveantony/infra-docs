---
title: "第 10 章 建立 client 拉取用的 robot 帳號，提供 Root CA 下載，並把帳號密碼交給 client"
sidebar_position: 10
---

# 第 10 章　建立 client 拉取用的 robot 帳號，提供 Root CA 下載，並把帳號密碼交給 client

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/10-client-robot.sh`）。
:::

## 1. 準備 Harbor API 呼叫環境

```bash
api() { curl -sS -K <(sed 's/^/user = "admin:/; s/$/"/' /etc/harbor/secrets/admin-password) --cacert /etc/pki/ca-trust/source/anchors/internal-root-ca.crt -H 'Content-Type: application/json' "$@"; }
H=https://harbor.example.internal/api/v2.0
```

- `api()`：呼叫 Harbor API 的函式，admin 密碼從 `/etc/harbor/secrets/admin-password` 經 `-K <(sed ...)` 帶入，不出現在指令列與畫面
- `--cacert`：以內部 Root CA 驗證 Harbor 憑證
- `H`：Harbor API v2.0 的位址

## 2. 建立只能從 dockerhub 專案拉取映像檔的 robot 帳號，密碼只存成 root 可讀的檔案


client 不使用 admin 帳號：robot 帳號外洩時，影響只限於從這個專案拉取映像檔。重跑時先刪除舊帳號再建立，舊密碼隨之失效


```bash
PID=$(api "$H/projects?name=dockerhub" | jq '.[] | select(.name == "dockerhub") | .project_id'); echo "project dockerhub id=$PID"
OLD=$(api "$H/robots?q=Level%3Dproject,ProjectID%3D$PID" | jq '.[] | select(.name == "robot$dockerhub+client-pull") | .id'); [ -z "$OLD" ] || api -o /dev/null -X DELETE -w 'old robot deleted: HTTP %{http_code}\n' "$H/robots/$OLD"
api -X POST -d '{"name":"client-pull","description":"client 經 proxy cache 拉取 Docker Hub 映像檔（唯讀）","level":"project","duration":365,"permissions":[{"kind":"project","namespace":"dockerhub","access":[{"resource":"repository","action":"pull"}]}]}' "$H/robots" | jq -r .secret | (umask 077; cat > /etc/harbor/secrets/robot-client-pull)
echo "secret length=$(tr -d '\n' < /etc/harbor/secrets/robot-client-pull | wc -c)"; ls -l /etc/harbor/secrets/robot-client-pull
```

- `PID`：dockerhub 專案的 id；專案以網頁重建後 id 會改變，所以每次查詢
- `q=Level%3Dproject,ProjectID%3D$PID`：列出這個專案的 robot 帳號（專案層級的 robot 帳號只能這樣查到），再以 `select(.name == ...)` 取出同名者
- `"level":"project"`、`"namespace":"dockerhub"`：專案層級的 robot 帳號，只對 dockerhub 專案有效
- `{"resource":"repository","action":"pull"}`：唯一的權限是拉取映像檔，不能推送、刪除或管理專案
- `"duration":365`：帳號 365 天後到期，到期前重跑本章即可換發
- `jq -r .secret | (umask 077; cat > ...)`：建立時回傳的密碼只出現這一次，直接寫入 0600 檔案，不顯示在畫面
- `wc -c`、`ls -l`：只確認密碼長度與檔案權限

## 3. 確認 robot 帳號的名稱、權限與到期日

```bash
J=$(api "$H/robots?q=Level%3Dproject,ProjectID%3D$PID" | jq -c '.[] | select(.name == "robot$dockerhub+client-pull") | {name, level, disable, duration, expires_at: (.expires_at | todate), permissions}'); echo "$J"
jq -e '.level == "project" and (.disable | not) and .duration == 365 and .permissions == [{"kind":"project","namespace":"dockerhub","access":[{"resource":"repository","action":"pull"}]}]' <<<"${J:-null}" >/dev/null && echo "PASS: robot\$dockerhub+client-pull can only pull from project dockerhub"
```

- `robot$dockerhub+client-pull`：Harbor 給專案 robot 帳號的完整名稱，格式為 `robot$<專案>+<名稱>`，client 登入時用這個名稱
- `${J:-null}`：查不到帳號時以 null 交給 `jq -e`，條件不成立；jq 1.6 收到空輸入時 `-e` 仍回傳 0，會誤印 PASS
- `expires_at | todate`：把到期時間（Unix 秒數）轉成可讀的日期

## 4. 讓 client 能從 Harbor API 下載內部 Root CA，並顯示要交給 client 核對的指紋


Harbor 的 /api/v2.0/systeminfo/getcert 回傳 ca_download/ca.crt；用 Step CA 簽發的憑證時 Harbor 不會放這個檔案，要自己放


```bash
install -d -m 0755 /var/lib/harbor/ca_download
install -m 0644 /etc/pki/ca-trust/source/anchors/internal-root-ca.crt /var/lib/harbor/ca_download/ca.crt
curl -sS --cacert /etc/pki/ca-trust/source/anchors/internal-root-ca.crt https://harbor.example.internal/api/v2.0/systeminfo/getcert | cmp - /etc/pki/ca-trust/source/anchors/internal-root-ca.crt && echo "PASS: Harbor API serves the internal Root CA"
openssl x509 -in /var/lib/harbor/ca_download/ca.crt -noout -subject -enddate -fingerprint -sha256
```

- `/var/lib/harbor/ca_download/`：harbor.yml 的 `data_volume`（/var/lib/harbor）下的目錄，唯讀掛進 core 容器的 `/etc/core/ca/`
- `install -m 0644`：Root CA 是公開資料，任何人都可讀；放好後立即生效，不需重啟 Harbor
- `getcert`：不需登入即可下載；網頁上的「REGISTRY CERTIFICATE」下載按鈕也是這個檔案
- `cmp -`：確認 API 回傳的內容與 Root CA 檔案逐位元組相同
- `-fingerprint -sha256`：Root CA 指紋；以可信的管道（當面、內部 wiki、本手冊）交給 client，client 下載後逐字比對
- `-enddate`：Root CA 到期日；Root CA 換發後要重做本步驟

## 5. 把 robot 密碼交給 client（.3 的 ops），存成只有 client 帳號可讀的檔案

```bash
cat /etc/harbor/secrets/robot-client-pull | sudo -u ops ssh 10.0.0.3 'mkdir -p -m 700 ~/harbor-client && umask 077 && cat > ~/harbor-client/robot-client-pull'
sudo -u ops ssh -n 10.0.0.3 'ls -l ~/harbor-client; echo "secret length=$(tr -d "\n" < ~/harbor-client/robot-client-pull | wc -c)"'
```

- `sudo -u ops ssh`：以有 client SSH 金鑰的管理帳號連線；`| ssh ... 'cat > ...'`：密碼經 SSH 管線傳遞，不經過指令列、不留在其他主機
- `mkdir -m 700`、`umask 077`：目錄與密碼檔只有 client 帳號可讀
- 沒有 SSH 連線時，可改用其他安全管道交付；密碼不要經由聊天或郵件傳送
