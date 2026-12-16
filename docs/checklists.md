---
title: 檢查清單
sidebar_position: 4
---

# 上線檢查清單

每次建置、升版或更換主機時都要對照一次。勾選的依據要用指令或驗證腳本確認，不能憑印象。

## Step CA

### 建置前
- [ ] `ca.example.internal` 已解析到 CA 主機
- [ ] 已決定 CA 密碼與 provisioner 密碼的保管人
- [ ] 主機時間已與 NTP 同步（憑證效期依賴正確時間）

### 建置後
- [ ] `stepca.service` 為 `active (running)`，重開機後仍會自動啟動
- [ ] `https://ca.example.internal:9000/health` 回傳 `ok`
- [ ] 已記下 Root CA 指紋，並發給 Harbor 與 Nexus 的建置者
- [ ] container 為非 root、唯讀根檔案系統、沒有任何 capabilities
- [ ] 已完成備份（附錄 C），而且備份檔權限為 0600

### 回復時機
- CA 無法啟動，或 `/health` 失敗超過 1 小時：由備份還原。已簽出的憑證還有至少 10 天的緩衝。

## Harbor

### 建置前
- [ ] Step CA 已完成，且已取得 Root CA 指紋
- [ ] 執行者可以用 SSH 金鑰登入 CA 主機，而且 sudo 不需要密碼
- [ ] 已在可上網的準備端下載與 Harbor 內建 Trivy **同版本**的資料庫，並校驗 sha256

### 建置
- [ ] 防火牆的離線規則在 `install.sh` **之前**就已生效
- [ ] bridge 名稱為 `harbor0`，nginx 只發佈 443 與 9090
- [ ] Trivy 設為 `skip_update`、`skip_java_db_update`、`offline_scan`

### 建置後
- [ ] Harbor container 連 Docker Hub 與其他主機都逾時（curl exit 28），只有 Nexus 的 443 可以連
- [ ] 對照組：一般 container 可以上網，證明是規則擋住，不是網路本身斷線
- [ ] Trivy 可以掃描並產生 SBOM（SPDX）
- [ ] 手動續簽後，用戶端看到新的憑證序號，nginx 沒有重啟
- [ ] 9090 metrics 只有內網可以存取
- [ ] proxy cache：用戶端可以拉取 `dockerhub/library/alpine`；Harbor 與 Nexus 都有快取；Nexus 連不上 Docker Hub 時，已快取的仍可拉取
- [ ] 保留政策（14 天）、GC 排程（每週）與專案配額（30 GiB）都已讀回確認

### 回復時機
- 用戶端 TLS 驗證失敗：檢查 `cert-renewer@harbor.timer` 與 hook 的日誌，必要時手動執行一次續簽。
- 掃描全部失敗：重新載入上一份 Trivy 資料庫。

## Nexus

### 建置前
- [ ] `nexus.example.internal` 與 `dockerhub.nexus.example.internal` 都已解析
- [ ] Docker Hub token 已由操作者以 `read -rsp` 存入 **nexus 帳號**的 podman secret

### 建置後
- [ ] 憑證 SAN 包含兩個主機名稱與 IP
- [ ] 狀態 API 的所有檢查都是 healthy，包含「使用自訂的 secret 加密金鑰」
- [ ] 已停用匿名存取；admin 密碼只存在 podman secret 中
- [ ] `https://dockerhub.nexus.example.internal/v2/` 匿名存取得到 401，用 `harbor-pull` 帳號得到 200
- [ ] `harbor-pull` 只有 dockerhub-proxy 的讀取與瀏覽權限（角色 `harbor-pull-role`）
- [ ] 清理政策、compact 排程與 soft quota 都已建立
- [ ] 備份涵蓋所有 podman secret；已完成一次異機還原演練

### 回復時機
- Nexus 啟動失敗，而且日誌顯示無法解密：確認 secret 加密金鑰的 secret 存在，並且擁有者為 UID 200。
- 磁碟用量超過 soft quota：手動執行 cleanup 與 compact，再評估是否要提高配額。
