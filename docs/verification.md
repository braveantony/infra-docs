---
title: 驗證項目一覽
sidebar_position: 40
---

# 驗證項目一覽

這頁列出每個元件實際驗證過哪些行為、在哪台主機執行，以及最近一次通過的日期。每份驗證腳本都在實機上以 asciinema 錄影執行，失敗後重跑會另存新檔，失敗紀錄也保留。清單由驗證腳本的標題與錄影紀錄自動產生。

## Step CA

### 驗證

- CA 主機重開機後 Step CA 自動恢復，且能正常續簽
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v01-reboot.sh`
- sudo su - stepca 切換後不需 export，直接可用 systemctl --user 與 podman
  - 最近一次通過 2026-12-14，在 10.0.0.3 以 root 執行：`v02-login-env.sh`
- Pod 異常結束後服務自動重啟
  - 最近一次通過 2026-12-15，在 10.0.0.3 以 stepca 執行：`v03-pod-restart.sh`

## Harbor

### 驗證

- 對外埠與 metrics 來源限制（含故意失敗的對照組）
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v01-ports-firewall.sh`
- client 端 podman / docker / 瀏覽器存取 Harbor
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v02-clients.sh`
- 自動續簽（15 分鐘短效憑證，由 timer 在到期前自動換證）
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v03-renew-auto.sh`
- 憑證已過期後仍可自動續簽（allowRenewalAfterExpiry）
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v04-renew-expired.sh`
- 重開機後所有服務自動恢復
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v06-reboot.sh`
- Harbor 網路已離線（container 無法對外連線，外部仍可連進 Harbor）
  - 最近一次通過 2026-12-15，在 10.0.0.71 以 ops 執行：`v07-offline-network.sh`
- 驗證對照組：尚未載入漏洞資料庫時，離線掃描必須失敗
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v08b-scan-without-db.sh`
- 離線環境下 Trivy 弱點掃描與 SBOM 產生
  - 最近一次通過 2026-12-15，在 10.0.0.71 以 ops 執行：`v08c-scan-sbom.sh`
- 逐步執行完整換證流程（與 cert-renewer@harbor.service 相同的指令），並驗證 Harbor 用上新憑證
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 root 執行：`v09-renew-walkthrough.sh`
- client 透過 Harbor proxy cache 拉取 Docker Hub image（Harbor → Nexus → Docker Hub），Harbor 本身仍無法直接上網
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v10-proxy-cache.sh`
- 拉取 tag 時，Harbor 每次都問 Nexus，Nexus 記住的答案超過 1440 分鐘才上網問 Docker Hub
  - 最近一次通過 2026-12-22，在 10.0.0.71 以 ops 執行：`v12-latest-upstream-check.sh`
- 上游把 latest 換成新版後，要等 Nexus 記住的答案過期才拿得到新版；清除快取可以立即拿到
  - 最近一次通過 2026-12-22，在 10.0.0.71 以 ops 執行：`v13b-latest-lab-update.sh`

### 準備與收尾

- 驗證工具：在 client（.3）建立 headless Chromium image
  - 最近一次通過 2026-12-14，在 10.0.0.3 以 ops 執行：`v00-browser-image.sh`
- 驗證結束：換回正式的 30 天憑證
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v05-restore-30d.sh`
- 驗證準備：推送掃描用測試 image（alpine 舊版、含 log4j 2.14.1 的 Java image）
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v08a-test-images.sh`
- 刪除第 9 章建立的 Proxy Cache 設定（專案 dockerhub 與其快取、registry endpoint nexus-dockerhub、GC 排程），以便照網頁步驟從頭重建驗證
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 root 執行：`v11-remove-proxy-cache.sh`
- 驗證準備：建立隔離的測試環境（假的 Docker Hub、測試用 Nexus 與 Harbor），只開在本機 127.0.0.1
  - 最近一次通過 2026-12-22，在 10.0.0.71 以 ops 執行：`v13a-latest-lab-up.sh`
- 驗證結束：移除隔離的測試環境，確認正式的 Harbor 沒有受影響
  - 最近一次通過 2026-12-22，在 10.0.0.71 以 ops 執行：`v13c-latest-lab-down.sh`

## Nexus Repository

### 驗證

- 執行身分與安全強化（實際執行狀態，不是設定檔）
  - 最近一次通過 2026-12-14，在 10.0.0.72 以 nexus 執行：`v01-hardening.sh`
- 從 10.0.0.71 與 10.0.0.3 以 HTTPS 存取，以及 8081 不對外
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v02-network.sh`
- admin 登入、匿名被拒、保留設定讀回
  - 最近一次通過 2026-12-14，在 10.0.0.72 以 nexus 執行：`v03-api.sh`
- raw-hosted 上傳與下載（從 10.0.0.71 經 HTTPS）
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v04-raw.sh`
- 驗證自動續簽 (1/5)：向 CA 取得一次性 token（供簽發 12 分鐘短效期憑證）
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v05a-renew-token.sh`
- 驗證自動續簽 (2/5)：換成 12 分鐘效期的憑證，nginx 載入新憑證，重啟續簽 sidecar
  - 最近一次通過 2026-12-14，在 10.0.0.72 以 nexus 執行：`v05b-renew-issue.sh`
- 驗證自動續簽 (3/5)：從 client 觀察憑證序號在到期前自動更換，nginx 未重啟，連線不中斷
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v05c-renew-observe.sh`
- 驗證自動續簽 (4/5)：取得一次性 token（供還原成 720h 正式憑證）
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v05d-restore-token.sh`
- 驗證自動續簽 (5/5)：還原成 720h 正式憑證
  - 最近一次通過 2026-12-14，在 10.0.0.72 以 nexus 執行：`v05e-restore.sh`
- Nexus 主機重開機後服務自動恢復（不需登入）
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v06-reboot.sh`
- 還原演練 1/6：備份前的基準（上傳 before-backup.bin、記錄憑證序號與設定）
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v07a-drill-baseline.sh`
- 還原演練 2/6：把備份搬離 Nexus 主機（存到 .71 只有 root 可讀的目錄），並產生校驗檔
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 root 執行：`v07b-offhost-copy.sh`
- 還原演練 3/6：備份之後才上傳的檔案（還原後必須不存在，證明資料來自備份時間點）
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v07c-after-backup-change.sh`
- 還原演練 4/6：確認災難狀態（帳號、volume、secret、服務全部不存在，HTTPS 無法連線）
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v07d-disaster.sh`
- 還原演練 5/6：把離線保存的備份放回重建後的 Nexus 主機（nexus 帳號的 ~/backup）
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 root 執行：`v07e-copy-back.sh`
- 還原演練 6/6：驗證還原結果
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 ops 執行：`v07f-restore-verify.sh`
- 備份檔權限全部為 0600，驗證後以 shred 刪除這份測試備份
  - 最近一次通過 2026-12-14，在 10.0.0.72 以 nexus 執行：`v08-backup-perms.sh`
- sudo su - nexus 切換後不需 export，直接可用 systemctl --user 與 podman
  - 最近一次通過 2026-12-14，在 10.0.0.72 以 root 執行：`v09-login-env.sh`
- Pod 異常結束後服務自動重啟
  - 最近一次通過 2026-12-15，在 10.0.0.72 以 nexus 執行：`v12-pod-restart.sh`
- 套用白名單後，Client 經 Harbor 只拉得到白名單內的 image
  - 最近一次通過 2026-12-16，在 10.0.0.71 以 ops 執行：`v13b-allowlist-client.sh`
- 第 13 章驗證項目第 26 項的佐證：Docker Hub 上 ubi10 的組成，與 Nexus 實際收到的請求
  - 最近一次通過 2026-12-16，在 10.0.0.71 以 ops 執行：`v14-digest-bypass-requests.sh`
- 正式 Nexus 上決定多久上網問一次 Docker Hub 的設定值
  - 最近一次通過 2026-12-22，在 10.0.0.72 以 nexus 執行：`v15-max-age-production.sh`
- 決定 tag 多久重新確認的是 Maximum metadata age，不是 Maximum component age
  - 最近一次通過 2026-12-22，在 10.0.0.71 以 ops 執行：`v16-tag-age-setting.sh`
- 照文件網站的步驟，在測試環境看到上游換版後何時拿得到新版
  - 最近一次通過 2026-12-22，在 10.0.0.71 以 root 執行：`v17-latest-diy-lab.sh`
- 在正式環境的 client 連續拉取同一個 tag 兩次
  - 最近一次通過 2026-12-22，在 10.0.0.3 以 ops 執行：`v18a-latest-client-pull.sh`
- 正式環境第一次拉取時 Nexus 花時間上網問，第二次直接回答
  - 最近一次通過 2026-12-22，在 10.0.0.72 以 nexus 執行：`v18b-latest-request-log.sh`
- 把文件網站頁面上的指令原樣貼到互動式終端機，結果和頁面相同
  - 最近一次通過 2026-12-22，在 10.0.0.71 以 ops 執行：`v19-latest-page-paste.sh`

### 準備與收尾

- 從零重跑前：把操作者建立的 Docker Hub token secret 暫存到 .71（只有 root 可讀，內容不顯示）
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 root 執行：`v00a-stash-dockerhub-secret.sh`
- 從零重跑：帳號建立後放回 Docker Hub token secret，並以 shred 刪除 .71 的暫存檔
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 root 執行：`v00b-restore-dockerhub-secret.sh`
- 還原演練收尾：以 shred 刪除 .71 上的離線備份（內含 TLS 私鑰與 admin 密碼）
  - 最近一次通過 2026-12-14，在 10.0.0.71 以 root 執行：`v07g-drill-cleanup.sh`
- 刪除第 10 章建立的 Docker Hub proxy 設定（儲存庫、harbor-pull 帳號與角色、清除政策、nexus-harbor-pull secret），以便照網頁步驟從頭重建驗證
  - 最近一次通過 2026-12-14，在 10.0.0.72 以 nexus 執行：`v11-remove-docker-proxy.sh`
- 驗證前置：套用白名單前，Client 經 Harbor 拉取 nginx，讓 Harbor 留有快取
  - 最近一次通過 2026-12-16，在 10.0.0.71 以 ops 執行：`v13a-allowlist-before.sh`

### 修補紀錄

- 修補：第一次還原演練（20261214T073222Z）使用修正前的附錄 D，補上 volume 根目錄擁有者與家目錄 Root CA
  - 最近一次通過 2026-12-14，在 10.0.0.72 以 nexus 執行：`v07z-repair-drill1.sh`
- 修正：把操作者誤建在 ops 的 Docker Hub token secret 搬到 nexus 帳號（內容經管線傳遞、不顯示），並刪除 ops 的副本
  - 最近一次通過 2026-12-14，在 10.0.0.72 以 ops 執行：`v10-move-dockerhub-secret.sh`

