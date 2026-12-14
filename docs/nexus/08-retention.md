---
title: "第 8 章 保留政策：blob store 容量上限、90 天未下載清除、每週 compact"
sidebar_position: 8
---

# 第 8 章　保留政策：blob store 容量上限、90 天未下載清除、每週 compact

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/08-retention.sh`）。
:::

## 1. 設定環境變數與 API 呼叫函式（密碼取自 podman secret，不顯示）

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
U=https://nexus.example.internal
A() { curl -s -K <(printf 'user = "admin:%s"\n' "$(podman secret inspect --showsecret --format '{{.SecretData}}' nexus-admin | sed -n 's/^  password: //p' | base64 -d)") --cacert ~/root_ca.crt "$@"; }
```

## 2. 計算容量上限：資料所在檔案系統的可用空間 × 80% 是規格允許的最大值，決議的 40 GiB 必須小於等於它

```bash
AVAIL=$(df -B1 --output=avail /var/lib/nexus | tail -n 1 | tr -d ' ')
LIMIT=$((40 * 1024 * 1024 * 1024))
MAX=$((AVAIL * 80 / 100))
echo "可用空間 ${AVAIL} bytes ($((AVAIL / 1024 / 1024 / 1024)) GiB)；80% 上限 ${MAX} bytes ($((MAX / 1024 / 1024 / 1024)) GiB)；設定值 ${LIMIT} bytes (40 GiB)"
if [ "$LIMIT" -le "$MAX" ]; then echo "PASS: 40 GiB <= 80% of free disk"; else echo "FAIL: limit exceeds 80% of free disk"; exit 1; fi
```

## 3. 設定預設 blob store 的 soft quota 為 40 GiB（spaceUsedQuota，單位 bytes；Nexus API 文件寫 MB，實測為 bytes）

```bash
A -H 'Content-Type: application/json' -X PUT -d "{\"path\":\"default\",\"softQuota\":{\"type\":\"spaceUsedQuota\",\"limit\":$LIMIT}}" -w 'soft quota: HTTP %{http_code}\n' $U/service/rest/v1/blobstores/file/default
A $U/service/rest/v1/blobstores/default/quota-status
```

![blob store default 的 soft quota 為 40 GiB](./img/nexus-08-3-blobstore.png)

*畫面佐證：blob store default 的 soft quota 為 40 GiB*

## 4. 建立清除政策 raw-90d-unused：刪除超過 90 天沒有被下載的元件（此為 Nexus 內部管理 API，公開 API 尚未提供）

```bash
A -H 'Content-Type: application/json' -X POST -d '{"name":"raw-90d-unused","format":"raw","notes":"components not downloaded for 90 days","criteriaLastDownloaded":90}' -w '\ncleanup policy: HTTP %{http_code}\n' $U/service/rest/internal/cleanup-policies
```

![清除政策列表](./img/nexus-08-4-cleanup.png)

*畫面佐證：清除政策列表*

## 5. 建立每週日 03:00（UTC+8）執行的 compact blob store 排程，實際釋放被刪除元件佔用的磁碟空間

```bash
cat > ~/task.json <<JSON
{"type":"blobstore.compact","name":"Compact blob store default (weekly)","enabled":true,"notificationCondition":"FAILURE","frequency":{"schedule":"weekly","startDate":$(date -d 'next sunday 03:00' +%s)000,"timeZoneOffset":"+08:00","recurringDays":[1]},"properties":{"blobstoreName":"default","blobsOlderThan":"0"}}
JSON
A -H 'Content-Type: application/json' -X POST -d @$HOME/task.json -o /dev/null -w 'compact task: HTTP %{http_code}\n' $U/service/rest/v1/tasks
rm -f ~/task.json
```

![每週 compact blob store 排程](./img/nexus-08-5-tasks.png)

*畫面佐證：每週 compact blob store 排程*

## 6. 讀回確認：排程的類型、頻率與下次執行時間

```bash
A $U/service/rest/v1/tasks | jq -c '.items[] | select(.type == "blobstore.compact") | {name, schedule, nextRun, properties}'
```
