---
title: "第 9 章 建立 raw-hosted 儲存庫並套用清除政策"
sidebar_position: 9
---

# 第 9 章　建立 raw-hosted 儲存庫並套用清除政策

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/09-repo.sh`）。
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

## 2. 建立存放一般檔案的 raw-hosted 儲存庫，並套用清除政策

```bash
A -H 'Content-Type: application/json' -X POST \
  -d '{"name":"raw-hosted","online":true,"storage":{"blobStoreName":"default","strictContentTypeValidation":false,"writePolicy":"ALLOW"},"cleanup":{"policyNames":["raw-90d-unused"]}}' \
  -w 'create repo: HTTP %{http_code}\n' $U/service/rest/v1/repositories/raw/hosted
```

- `"name":"raw-hosted","online":true`：儲存庫名稱，建立後立即上線
- `"blobStoreName":"default"`：使用預設 blob store（受第 8 章 40 GiB soft quota 管制）
- `"strictContentTypeValidation":false`：不檢查上傳檔案的內容類型
- `"writePolicy":"ALLOW"`：允許覆寫同名檔案
- `"cleanup":{"policyNames":["raw-90d-unused"]}`：套用 90 天未下載清除政策

![raw-hosted 儲存庫設定（套用 90 天清除政策）](./img/nexus-09-2-raw.png)

*畫面佐證：raw-hosted 儲存庫設定（套用 90 天清除政策）*

## 3. 讀回確認儲存庫設定與清除政策已套用

```bash
A $U/service/rest/v1/repositories/raw/hosted/raw-hosted | jq -c .
A $U/service/rest/internal/cleanup-policies \
  | jq -c '.[] | {name, criteriaLastDownloaded, repositories}'
```

- `jq -c .`：單行顯示完整的儲存庫設定
- `jq -c '.[] | {name, criteriaLastDownloaded, repositories}'`：每個清除政策只列名稱、天數與套用的儲存庫
