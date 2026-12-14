---
title: "第 9 章 建立 raw-hosted 儲存庫並套用清除政策"
sidebar_position: 9
---

# 第 9 章　建立 raw-hosted 儲存庫並套用清除政策

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/09-repo.sh`）。
:::

## 1. 設定環境變數與 API 呼叫函式

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
U=https://nexus.example.internal
A() { curl -s -K <(printf 'user = "admin:%s"\n' "$(podman secret inspect --showsecret --format '{{.SecretData}}' nexus-admin | sed -n 's/^  password: //p' | base64 -d)") --cacert ~/root_ca.crt "$@"; }
```

## 2. 建立 raw-hosted 儲存庫：使用預設 blob store、允許覆寫、套用 90 天未下載清除政策

```bash
A -H 'Content-Type: application/json' -X POST -d '{"name":"raw-hosted","online":true,"storage":{"blobStoreName":"default","strictContentTypeValidation":false,"writePolicy":"ALLOW"},"cleanup":{"policyNames":["raw-90d-unused"]}}' -w 'create repo: HTTP %{http_code}\n' $U/service/rest/v1/repositories/raw/hosted
```

![raw-hosted 儲存庫設定（套用 90 天清除政策）](./img/nexus-09-2-raw.png)

*畫面佐證：raw-hosted 儲存庫設定（套用 90 天清除政策）*

## 3. 讀回確認儲存庫設定與清除政策已套用

```bash
A $U/service/rest/v1/repositories/raw/hosted/raw-hosted | jq -c .
A $U/service/rest/internal/cleanup-policies | jq -c '.[] | {name, criteriaLastDownloaded, repositories}'
```
