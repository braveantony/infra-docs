---
title: "第 12 章 Trivy 資料庫自動更新"
sidebar_position: 12
---

# 第 12 章　Trivy 資料庫自動更新

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/12-trivy-auto-update.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 記錄目前的資料庫日期


事前準備：Nexus 已完成第 11 章（Trivy 資料庫 proxy 儲存庫）。


```bash
T=/var/lib/harbor/trivy-adapter/trivy
jq -c '{UpdatedAt, NextUpdate}' $T/db/metadata.json $T/java-db/metadata.json
```

- `T`：Trivy 資料庫目錄，第 6 章放入的離線資料庫
- `UpdatedAt`：資料庫產生時間
- `NextUpdate`：過了這個時間，Trivy 下次掃描前會下載新版

## 2. 讓 Trivy 改從 Nexus 下載資料庫

```bash
N=nexus.example.internal/ghcr-proxy/aquasecurity
sed -i \
  -e 's|^  skip_update: .*|  skip_update: false|' \
  -e 's|^  skip_java_db_update: .*|  skip_java_db_update: false|' \
  -e "s|^  db_repository: .*|  db_repository: $N/trivy-db|" \
  -e "s|^  java_db_repository: .*|  java_db_repository: $N/trivy-java-db|" \
  /opt/harbor/harbor.yml
grep -E '^  (skip_update|skip_java_db_update|db_repository|java_db_repository|offline_scan):' \
  /opt/harbor/harbor.yml
```

- `N`：Nexus 上 ghcr.io proxy 的路徑
- `skip_update`、`skip_java_db_update` 改為 false：資料庫過期時自動下載
- `db_repository`、`java_db_repository`：資料庫來源從 ghcr.io 改為 Nexus
- `offline_scan` 維持 true：掃描時不向外查詢其他資料

## 3. 套用設定並重新啟動 Harbor

```bash
cd /opt/harbor
docker compose down
./prepare --with-trivy
systemctl restart harbor.service
for i in $(seq 1 36); do
  grep -q -e Restarting -e starting <<<"$(docker compose ps --format '{{.Status}}')" || break
  sleep 5
done
docker compose ps --format 'table {{.Name}}\t{{.Status}}'
```

- `prepare`：依 harbor.yml 重新產生各 container 設定
- 迴圈每 5 秒檢查一次，最多等 3 分鐘，直到沒有 container 在啟動中

## 4. 確認 trivy-adapter 已讀到新設定

```bash
docker exec trivy-adapter env | grep -E '^SCANNER_TRIVY_(SKIP_UPDATE|SKIP_JAVA_DB_UPDATE|DB_REPOSITORY|JAVA_DB_REPOSITORY)='
```

## 5. 掃描一個 image，資料庫過期時會在掃描前自動更新

```bash
CA=/etc/pki/ca-trust/source/anchors/internal-root-ca.crt
A=https://harbor.example.internal/api/v2.0/projects/library/repositories/alpine/artifacts/3.12.0
api() {
  curl -sS -K <(sed 's/^/user = "admin:/; s/$/"/' /etc/harbor/secrets/admin-password) \
    --cacert "$CA" "$@"
}
api -X POST -o /dev/null -w 'scan: HTTP %{http_code}\n' "$A/scan"
for i in $(seq 1 60); do
  ST=$(api "$A?with_scan_overview=true" | jq -r '.scan_overview[].scan_status')
  case "$ST" in Success|Error) break;; esac
  sleep 5
done
echo "scan status: $ST"
```

- `A`：第 8 章驗證用的 image library/alpine:3.12.0
- 迴圈每 5 秒查一次掃描狀態，最多等 5 分鐘

## 6. 確認資料庫在效期內

```bash
jq -c '{UpdatedAt, NextUpdate}' $T/db/metadata.json $T/java-db/metadata.json
NOW=$(date -u +%FT%TZ)
[ "$ST" = Success ] \
  && jq -e --arg now "$NOW" '.NextUpdate > $now' $T/db/metadata.json >/dev/null \
  && echo "PASS: scan succeeded and Trivy DB is current"
```

- `.NextUpdate > $now`：資料庫還沒過期；若掃描前已過期，這裡會看到新的 UpdatedAt
- Java 資料庫每 3 天更新一次，同樣在過期後的下一次掃描自動下載
