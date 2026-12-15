---
title: "第 8 章 保留政策：blob store 容量上限、90 天未下載清除、每週 compact"
sidebar_position: 8
---

# 第 8 章　保留政策：blob store 容量上限、90 天未下載清除、每週 compact

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/08-retention.sh`）。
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
```

- `export XDG_RUNTIME_DIR=/run/user/$(id -u)`：systemd user 環境變數，podman 與 systemctl --user 需要
- `U=https://nexus.example.internal`：Nexus 網址
- `A()`：API 呼叫函式；`curl -K <(...)` 從 process substitution 讀入 `user = "admin:<密碼>"` 設定，密碼取自 podman secret「nexus-admin」，不出現在指令列或畫面
- `--cacert ~/root_ca.crt`：以第 4 章取得的 Root CA 驗證 Nexus 的 HTTPS 憑證

## 2. 確認決議的容量上限沒有超過規格允許的最大值

```bash
AVAIL=$(df -B1 --output=avail /var/lib/nexus | tail -n 1 | tr -d ' ')
LIMIT=$((40 * 1024 * 1024 * 1024))
MAX=$((AVAIL * 80 / 100))
echo \
  "可用空間 ${AVAIL} bytes ($((AVAIL / 1024 / 1024 / 1024)) GiB)；80% 上限 ${MAX} bytes ($((MAX / 1024 / 1024 / 1024)) GiB)；設定值 ${LIMIT} bytes (40 GiB)"
if [ "$LIMIT" -le "$MAX" ]; then
  echo "PASS: 40 GiB <= 80% of free disk"
else
  echo "FAIL: limit exceeds 80% of free disk"
  exit 1
fi
```

- `df -B1 --output=avail /var/lib/nexus`：資料所在檔案系統的可用空間，單位 bytes
- `LIMIT`：決議的 40 GiB
- `MAX`：可用空間 × 80%，規格允許的最大值
- `[ "$LIMIT" -le "$MAX" ]`：40 GiB 必須小於等於 MAX，否則 `exit 1` 中止

## 3. 為預設 blob store 設定容量上限

```bash
A -H 'Content-Type: application/json' -X PUT \
  -d "{\"path\":\"default\",\"softQuota\":{\"type\":\"spaceUsedQuota\",\"limit\":$LIMIT}}" \
  -w 'soft quota: HTTP %{http_code}\n' $U/service/rest/v1/blobstores/file/default
A $U/service/rest/v1/blobstores/default/quota-status
```

- `"softQuota":{"type":"spaceUsedQuota",...}`：以已用空間計算的 soft quota
- `"limit":$LIMIT`：40 GiB，單位 bytes（Nexus API 文件寫 MB，實測為 bytes）
- `PUT .../blobstores/file/default`：更新 file 類型的 default blob store，`"path":"default"` 維持原本的儲存路徑
- `quota-status`：讀回 quota 狀態

![blob store default 的 soft quota 為 40 GiB](./img/nexus-08-3-blobstore.png)

*畫面佐證：blob store default 的 soft quota 為 40 GiB*

## 4. 建立清除政策，刪除長期沒有被下載的 raw 元件

```bash
A -H 'Content-Type: application/json' -X POST \
  -d '{"name":"raw-90d-unused","format":"raw","notes":"components not downloaded for 90 days","criteriaLastDownloaded":90}' \
  -w '\ncleanup policy: HTTP %{http_code}\n' $U/service/rest/internal/cleanup-policies
```

- `"name":"raw-90d-unused"`：政策名稱，第 9 章的儲存庫會套用
- `"format":"raw"`：只適用 raw 格式
- `"criteriaLastDownloaded":90`：超過 90 天沒有被下載的元件刪除
- `/service/rest/internal/cleanup-policies`：Nexus 內部管理 API，公開 API 尚未提供

![清除政策列表](./img/nexus-08-4-cleanup.png)

*畫面佐證：清除政策列表*

## 5. 排程每週 compact blob store，實際釋放被刪除元件佔用的磁碟空間

```bash
cat > ~/task.json <<JSON
{"type":"blobstore.compact","name":"Compact blob store default (weekly)","enabled":true,"notificationCondition":"FAILURE","frequency":{"schedule":"weekly","startDate":$(date -d 'next sunday 03:00' +%s)000,"timeZoneOffset":"+08:00","recurringDays":[1]},"properties":{"blobstoreName":"default","blobsOlderThan":"0"}}
JSON
A -H 'Content-Type: application/json' -X POST -d @$HOME/task.json -o /dev/null \
  -w 'compact task: HTTP %{http_code}\n' $U/service/rest/v1/tasks
rm -f ~/task.json

# 6. 讀回確認排程設定
A $U/service/rest/v1/tasks \
  | jq -c '.items[] | select(.type == "blobstore.compact") | {name, schedule, nextRun, properties}'
```

- `"type":"blobstore.compact"`、`"blobstoreName":"default"`：compact 預設 blob store
- `"schedule":"weekly"`、`"recurringDays":[1]`：每週日執行
- `"startDate":$(date -d 'next sunday 03:00' +%s)000`：從下個週日 03:00 開始，單位毫秒
- `"timeZoneOffset":"+08:00"`：時間以 UTC+8 計算
- `"notificationCondition":"FAILURE"`：失敗時才通知
- `"blobsOlderThan":"0"`：已標記刪除的 blob 不論多久都清除
- `<<JSON`（未加引號）：讓 heredoc 內的 `$(date ...)` 展開；`~/task.json` 送出後刪除
- `jq -c '.items[] | select(.type == "blobstore.compact") | {name, schedule, nextRun, properties}'`：只列出 compact 排程，顯示名稱、頻率、下次執行時間與屬性

![每週 compact blob store 排程](./img/nexus-08-5-tasks.png)

*畫面佐證：每週 compact blob store 排程*
