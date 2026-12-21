---
title: 上線檢查清單
sidebar_position: 4
---

# 上線檢查清單

建置、升版或更換主機後，逐項對照這份清單。每一項都要用指令或驗證腳本確認，不能憑印象勾選。

- 每一項後面附上對應的章節，照該章最後的確認步驟檢查。
- 可以自動檢查的項目，驗證腳本列在[驗證項目一覽](verification.md)。
- 項目沒通過時，先看各元件的疑難排解頁。

## Step CA

### 建置前

- [ ] `ca.example.internal` 已解析到 CA 主機
- [ ] 已決定 CA 密碼與 provisioner 密碼的保管人
- [ ] 主機時間已與 NTP 同步，憑證效期依賴正確的時間

### 建置後

- [ ] `stepca.service` 正在執行，重開機後會自動啟動，見[第 3 章](stepca/03-service.md)
- [ ] `https://ca.example.internal:9000/health` 回傳 `ok`
- [ ] 已記下 Root CA 指紋，並交給 Harbor 與 Nexus 的建置者
- [ ] container 以非 root 執行、根檔案系統唯讀、沒有任何 capabilities
- [ ] 已完成一次備份，備份檔權限為 0600，見[備份](stepca/92-backup.md)

### 需要回復時

- CA 無法啟動，或 `/health` 失敗超過 1 小時：由備份還原。已簽出的憑證還有至少 10 天的緩衝。
- 其他狀況見 [Step CA 疑難排解](stepca/troubleshooting.md)。

## Harbor

### 建置前

- [ ] Step CA 已完成，並已取得 Root CA 指紋
- [ ] 執行者可以用 SSH 金鑰登入 CA 主機，sudo 不需要密碼
- [ ] 已在可上網的準備端，下載與 Harbor 內建 Trivy 同版本的資料庫，並核對 sha256，見[第 6 章](harbor/06-trivy-db.md)

### 建置中

- [ ] 防火牆的離線規則在執行 `install.sh` 之前就已生效，見[第 5 章](harbor/05-install-harbor.md)
- [ ] bridge 名稱為 `harbor0`，nginx 只對外開放 443 與 9090

### 建置後

- [ ] Harbor 的 container 連 Docker Hub 與其他主機都逾時，只有 Nexus 的 443 可以連
- [ ] 對照組：一般 container 可以上網，證明是防火牆規則擋住，不是網路本身斷線
- [ ] 9090 的 metrics 只有內網可以存取
- [ ] 手動續簽後，client 看到新的憑證序號，nginx 沒有重啟，見[第 8 章](harbor/08-auto-renew.md)
- [ ] client 可以拉取 `dockerhub/library/alpine`，Harbor 與 Nexus 都留有快取，見[第 11 章](harbor/11-client-pull.md)
- [ ] Nexus 連不上 Docker Hub 時，已快取的 image 仍可拉取
- [ ] 保留政策 14 天、GC 每週一次、專案配額 30 GiB，都已從 Harbor 讀回確認，見[第 9 章](harbor/09-proxy-cache.md)
- [ ] Trivy 設定為 `skip_update: false`、`offline_scan: true`，資料庫在效期內，見[第 12 章](harbor/12-trivy-auto-update.md)
- [ ] Trivy 可以掃描 image，並產生 SBOM

### 需要回復時

- client 驗證憑證失敗：檢查 `cert-renewer@harbor.timer` 與 hook 的日誌，必要時手動續簽一次。
- 掃描失敗：先確認 Nexus 的 Trivy 資料庫 proxy 可以連線，再看 [Harbor 疑難排解](harbor/troubleshooting.md)。

## Nexus Repository

### 建置前

- [ ] `nexus.example.internal` 與 `dockerhub.nexus.example.internal` 都已解析
- [ ] 操作者已用 `read -rsp` 把 Docker Hub token 存成 **nexus 帳號**的 podman secret

### 建置後

- [ ] 憑證的 SAN 包含兩個主機名稱與 IP
- [ ] 狀態 API 的所有檢查都是 healthy，包含「使用自訂的 secret 加密金鑰」
- [ ] 已停用匿名存取，admin 密碼只存在 podman secret 裡
- [ ] `https://dockerhub.nexus.example.internal/v2/` 匿名存取得到 401，用 `harbor-pull` 帳號得到 200，見[第 10 章](nexus/10-docker-proxy.md)
- [ ] `harbor-pull` 只有 dockerhub-proxy 的讀取與瀏覽權限，角色為 `harbor-pull-role`
- [ ] 匿名身分只能讀取 Trivy 資料庫，見[第 11 章](nexus/11-trivy-db-proxy.md)
- [ ] 白名單已套用到 dockerhub-proxy，見[第 12 章](nexus/12-allowlist.md)
- [ ] client 只拉得到白名單內的 image，白名單外的即使有快取也被擋，見[第 13 章](nexus/13-allowlist-client.md)
- [ ] 清理政策、compact 排程與 soft quota 都已建立，見[第 8 章](nexus/08-retention.md)
- [ ] 備份涵蓋所有 podman secret，並已完成一次異機還原演練，見[備份](nexus/92-backup.md)與[還原](nexus/93-restore.md)

### 需要回復時

- Nexus 啟動失敗，日誌顯示無法解密：確認 secret 加密金鑰的 secret 存在，擁有者為 UID 200。
- 磁碟用量超過 soft quota：手動執行 cleanup 與 compact，再評估是否提高配額。
- 其他狀況見 [Nexus 疑難排解](nexus/troubleshooting.md)。
