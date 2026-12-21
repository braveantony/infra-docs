---
title: "Harbor 疑難排解"
source_sha256: 5047c2d2b9ff
sidebar_position: 100
---

# Harbor 疑難排解

建置與維運時實際遇過的問題。標題是看到的症狀或錯誤訊息，底下是原因與處理方式。日常的查看狀態、變更與備份見〈[Harbor 維運](./operations.md)〉。

## 拉取 Docker Hub image 出現 not found

錯誤訊息：`unknown: repository dockerhub/<image> not found` 或 `artifact dockerhub/<image>:<tag> not found`，但 Docker Hub 上確實有這個 image。

- **原因**：image 或 tag 不在 Nexus 白名單（Nexus 第 12 章）。Nexus 回 403，Harbor 轉成 not found。
- **處理**：先到 Docker Hub 確認這個 tag 存在。tag 不存在時，訊息是 `resource not found: ... tag <tag> not found`。存在的話，請 Nexus 管理員把 image 加入白名單（Nexus 第 12 章或附錄 F），加入後立即可以拉取。

## 掃描失敗：429 Too Many Requests

trivy-adapter 日誌出現 `429 Too Many Requests` 或 `Too many authentication attempts`。

- **原因**：Nexus 連續收到失敗的登入，會暫時拒絕請求。常見於 Nexus 第 11 章的匿名存取或 DockerToken realm 沒生效。
- **處理**：在 Nexus 重跑第 11 章，第 6 步 PASS 後再掃描。暫時拒絕約一分鐘內自動解除。

## 下載 Root CA 時 curl: (23)

錯誤訊息：`curl: (23) Failure writing output to destination`

- **原因**：`~/harbor-client` 目錄不存在。
- **處理**：先 `mkdir -p -m 700 ~/harbor-client`，第 11 章第 2 步已經加上。同一個 shell 要先做第 1 步設定 `$R`。

## 已關閉 http，80 仍然對外

- **原因**：Harbor `prepare` 產生的 `docker-compose.yml` 一律發布 80。
- **處理**：在 `docker-compose.override.yml` 以 `ports: !override` 重新定義，見第 5 章。

## firewalld 沒開 9090，外部仍連得到

- **原因**：Docker 以 NAT 發布埠，不經過 firewalld zone 的規則。
- **處理**：在 `DOCKER-USER` 鏈限制來源，見第 5 章。

## 離線掃描失敗：cannot be specified on the first run

錯誤訊息：`--skip-db-update cannot be specified on the first run`

- **原因**：`skip_update: true`，但 Trivy 資料目錄沒有資料庫。
- **處理**：依第 6 章載入資料庫，確認擁有者是 `10000:10000`。

## 產生 SBOM 回 422

錯誤訊息：`cannot unmarshal object into ... ScanType.scan_type`

- **原因**：body 寫成 `{"scan_type":{"scan_type":"sbom"}}`。
- **處理**：body 改為 `{"scan_type":"sbom"}`。

## 安裝後 nginx、jobservice 短暫重啟

- **原因**：啟動順序，nginx 啟動時 jobservice 還沒就緒。
- **處理**：不用處理，約 30 秒內全部轉為 healthy。

## 以 API 建立保留政策回 400

- **原因**：建立 proxy cache 專案時，Harbor 已自動產生一條 7 天的預設保留政策。
- **處理**：用專案的 `retention_id` 改以 PUT 更新，見附錄 A。網頁操作則是編輯既有規則，見第 9 章第 7 步。

## podman 拉取後 image 沒有 tag

幾分鐘後才出現 manifest list。

- **原因**：Harbor 只在收到 HEAD 請求時補 tag，Docker 會送，podman 不會。多平台的 manifest list 會等約 400 秒後才存。
- **處理**：不用處理，拉取不受影響。GC 不可開啟「刪除沒有 tag 的 image」，否則每週會清掉還在用的快取。

## 同名重建 proxy cache 專案後沒有 manifest list

- **原因**：Harbor 把上游的 manifest list 快取在 Redis 7 天，刪除專案不會清除。
- **處理**：拉取不受影響。要恢復原本行為，找出這些 key 後逐一用 `redis-cli del` 刪除，做法見 `harbor/verify/v11-remove-proxy-cache.sh` 第 3 步：

  ```bash
  docker exec redis redis-cli -n 0 --scan --pattern 'cache:manifestlist:dockerhub/*'
  ```

## Harbor 連不到 Nexus 時，已快取的 image 也拉不到

- **原因**：上游不可用時，Harbor 只用有 tag 的本機快取，podman 拉取的快取沒有 tag。
- **處理**：恢復 Harbor 到 Nexus 的連線。如果只是 Nexus 連不到 Docker Hub，不受影響，Nexus 會用快取回應。

## 外網恢復後仍回 not found

- **原因**：Nexus 在上游失敗時會自動暫停 proxy，約 40 秒起，連續失敗會加長。
- **處理**：不用處理，暫停結束後自動恢復。
