---
title: 驗證項目一覽
sidebar_position: 40
---

# 驗證項目一覽

每一份驗證腳本都在實機上以 asciinema 錄影執行，輸出轉成純文字保存；失敗後重跑會另存新檔，不覆蓋前次紀錄。下表由驗證腳本的標題自動產生。

| 元件 | 腳本 | 驗證內容 | 主機 | 身分 |
|---|---|---|---|---|
| Step CA | v01-reboot.sh | 驗證：CA 主機重開機後 Step CA 自動恢復，且能正常續簽 | local | ops |
| Step CA | v02-login-env.sh | 驗證：sudo su - stepca 切換後不需 export，直接可用 systemctl --user 與 podman | 10.0.0.3 | root |
| Step CA | v03-pod-restart.sh | 驗證：Pod 異常結束後服務自動重啟 | 10.0.0.3 | stepca |
| Harbor | v00-browser-image.sh | 驗證工具：在 client（.3）建立 headless Chromium image | 10.0.0.3 | ops |
| Harbor | v01-ports-firewall.sh | 驗證：對外埠與 metrics 來源限制（含故意失敗的對照組） | local | ops |
| Harbor | v02-clients.sh | 驗證：client 端 podman / docker / 瀏覽器存取 Harbor | local | ops |
| Harbor | v03-renew-auto.sh | 驗證：自動續簽（15 分鐘短效憑證，由 timer 在到期前自動換證） | local | ops |
| Harbor | v04-renew-expired.sh | 驗證：憑證已過期後仍可自動續簽（allowRenewalAfterExpiry） | local | ops |
| Harbor | v05-restore-30d.sh | 驗證結束：換回正式的 30 天憑證 | local | ops |
| Harbor | v06-reboot.sh | 驗證：重開機後所有服務自動恢復 | local | ops |
| Harbor | v07-offline-network.sh | 驗證：Harbor 網路已離線（container 無法對外連線，外部仍可連進 Harbor） | local | ops |
| Harbor | v08a-test-images.sh | 驗證準備：推送掃描用測試 image（alpine 舊版、含 log4j 2.14.1 的 Java image） | local | ops |
| Harbor | v08b-scan-without-db.sh | 驗證對照組：尚未載入漏洞資料庫時，離線掃描必須失敗 | local | ops |
| Harbor | v08c-scan-sbom.sh | 驗證：離線環境下 Trivy 弱點掃描與 SBOM 產生 | local | ops |
| Harbor | v09-renew-walkthrough.sh | 驗證：逐步執行完整換證流程（與 cert-renewer@harbor.service 相同的指令），並驗證 Harbor 用上新憑證 | local | root |
| Harbor | v10-proxy-cache.sh | 驗證：client 透過 Harbor proxy cache 拉取 Docker Hub image（Harbor → Nexus → Docker Hub），Harbor 本身仍無法直接上網 | local | ops |
| Harbor | v11-remove-proxy-cache.sh | 刪除第 9 章建立的 Proxy Cache 設定（專案 dockerhub 與其快取、registry endpoint nexus-dockerhub、GC 排程），以便照網頁步驟從頭重建驗證 | local | root |
| Nexus Repository | v00a-stash-dockerhub-secret.sh | 從零重跑前：把操作者建立的 Docker Hub token secret 暫存到 .71（只有 root 可讀，內容不顯示） | local | root |
| Nexus Repository | v00b-restore-dockerhub-secret.sh | 從零重跑：帳號建立後放回 Docker Hub token secret，並以 shred 刪除 .71 的暫存檔 | local | root |
| Nexus Repository | v01-hardening.sh | 驗證：執行身分與安全強化（實際執行狀態，不是設定檔） | 10.0.0.72 | nexus |
| Nexus Repository | v02-network.sh | 驗證：從 10.0.0.71 與 10.0.0.3 以 HTTPS 存取，以及 8081 不對外 | local | ops |
| Nexus Repository | v03-api.sh | 驗證：admin 登入、匿名被拒、保留設定讀回 | 10.0.0.72 | nexus |
| Nexus Repository | v04-raw.sh | 驗證：raw-hosted 上傳與下載（從 10.0.0.71 經 HTTPS） | local | ops |
| Nexus Repository | v05a-renew-token.sh | 驗證自動續簽 (1/5)：向 CA 取得一次性 token（供簽發 12 分鐘短效期憑證） | local | ops |
| Nexus Repository | v05b-renew-issue.sh | 驗證自動續簽 (2/5)：換成 12 分鐘效期的憑證，nginx 載入新憑證，重啟續簽 sidecar | 10.0.0.72 | nexus |
| Nexus Repository | v05c-renew-observe.sh | 驗證自動續簽 (3/5)：從 client 觀察憑證序號在到期前自動更換，nginx 未重啟，連線不中斷 | local | ops |
| Nexus Repository | v05d-restore-token.sh | 驗證自動續簽 (4/5)：取得一次性 token（供還原成 720h 正式憑證） | local | ops |
| Nexus Repository | v05e-restore.sh | 驗證自動續簽 (5/5)：還原成 720h 正式憑證 | 10.0.0.72 | nexus |
| Nexus Repository | v06-reboot.sh | 驗證：Nexus 主機重開機後服務自動恢復（不需登入） | local | ops |
| Nexus Repository | v07a-drill-baseline.sh | 還原演練 1/6：備份前的基準（上傳 before-backup.bin、記錄憑證序號與設定） | local | ops |
| Nexus Repository | v07b-offhost-copy.sh | 還原演練 2/6：把備份搬離 Nexus 主機（存到 .71 只有 root 可讀的目錄），並產生校驗檔 | local | root |
| Nexus Repository | v07c-after-backup-change.sh | 還原演練 3/6：備份之後才上傳的檔案（還原後必須不存在，證明資料來自備份時間點） | local | ops |
| Nexus Repository | v07d-disaster.sh | 還原演練 4/6：確認災難狀態（帳號、volume、secret、服務全部不存在，HTTPS 無法連線） | local | ops |
| Nexus Repository | v07e-copy-back.sh | 還原演練 5/6：把離線保存的備份放回重建後的 Nexus 主機（nexus 帳號的 ~/backup） | local | root |
| Nexus Repository | v07f-restore-verify.sh | 還原演練 6/6：驗證還原結果 | local | ops |
| Nexus Repository | v07g-drill-cleanup.sh | 還原演練收尾：以 shred 刪除 .71 上的離線備份（內含 TLS 私鑰與 admin 密碼） | local | root |
| Nexus Repository | v07z-repair-drill1.sh | 修補：第一次還原演練（20261214T073222Z）使用修正前的附錄 D，補上 volume 根目錄擁有者與家目錄 Root CA | 10.0.0.72 | nexus |
| Nexus Repository | v08-backup-perms.sh | 驗證：備份檔權限全部為 0600，驗證後以 shred 刪除這份測試備份 | 10.0.0.72 | nexus |
| Nexus Repository | v09-login-env.sh | 驗證：sudo su - nexus 切換後不需 export，直接可用 systemctl --user 與 podman | 10.0.0.72 | root |
| Nexus Repository | v10-move-dockerhub-secret.sh | 修正：把操作者誤建在 ops 的 Docker Hub token secret 搬到 nexus 帳號（內容經管線傳遞、不顯示），並刪除 ops 的副本 | 10.0.0.72 | ops |
| Nexus Repository | v11-remove-docker-proxy.sh | 刪除第 10 章建立的 Docker Hub proxy 設定（儲存庫、harbor-pull 帳號與角色、清除政策、nexus-harbor-pull secret），以便照網頁步驟從頭重建驗證 | 10.0.0.72 | nexus |
| Nexus Repository | v12-pod-restart.sh | 驗證：Pod 異常結束後服務自動重啟 | 10.0.0.72 | nexus |
| Nexus Repository | v13a-allowlist-before.sh | 驗證前置：套用白名單前，Client 經 Harbor 拉取 nginx，讓 Harbor 留有快取 | local | ops |
| Nexus Repository | v13b-allowlist-client.sh | 驗證：套用白名單後，Client 經 Harbor 只拉得到白名單內的 image | local | ops |
| Nexus Repository | v14-digest-bypass-requests.sh | 第 13 章驗證項目第 26 項的佐證：Docker Hub 上 ubi10 的組成，與 Nexus 實際收到的請求 | local | ops |
