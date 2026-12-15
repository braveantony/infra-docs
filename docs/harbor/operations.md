---
title: "Harbor 維運與疑難排解"
sidebar_position: 99
---

# Harbor 維運與疑難排解

Harbor 日常維運、驗證方式與常見問題。

## 附錄 B  Client 信任 Root CA

```text
Root CA 只要信任一次，之後 Harbor 憑證怎麼續簽都不需要再改 client。
第 11 章第 2 步以 rootless podman 為例；其他工具與作業系統的做法如下。
Root CA 檔案可從 Harbor 主機取得：/etc/pki/ca-trust/source/anchors/internal-root-ca.crt
也可從 Harbor API 下載（第 11 章第 2 步）：https://harbor.example.internal/api/v2.0/systeminfo/getcert，下載後一定要核對指紋
也可從 CA 下載後核對指紋（指紋以 CA 主機上顯示的為準）：
  curl -sk https://ca.example.internal:9000/roots.pem -o internal-root-ca.crt
  openssl x509 -in internal-root-ca.crt -noout -fingerprint -sha256

  Docker（Linux）
    sudo mkdir -p /etc/docker/certs.d/harbor.example.internal
    sudo cp internal-root-ca.crt /etc/docker/certs.d/harbor.example.internal/ca.crt

  Podman（rootless 使用者）
    mkdir -p ~/.config/containers/certs.d/harbor.example.internal
    cp internal-root-ca.crt ~/.config/containers/certs.d/harbor.example.internal/ca.crt

  RHEL / Rocky / Fedora 系統信任
    sudo cp internal-root-ca.crt /etc/pki/ca-trust/source/anchors/ && sudo update-ca-trust

  Ubuntu / Debian 系統信任
    sudo cp internal-root-ca.crt /usr/local/share/ca-certificates/internal-root-ca.crt
    sudo update-ca-certificates

  Linux 上的 Chrome / Chromium（使用者自己的 NSS 資料庫）
    certutil -d sql:$HOME/.pki/nssdb -A -t "C,," -n example-root -i internal-root-ca.crt

  Linux 上的 Firefox：設定 → 隱私權與安全性 → 憑證 → 檢視憑證 → 憑證機構 → 匯入，
    勾選「信任由此憑證機構來辨識網站」。

  Windows（以系統管理員身分開啟 PowerShell，Chrome 與 Edge 使用系統信任）
    Import-Certificate -FilePath .\internal-root-ca.crt -CertStoreLocation Cert:\LocalMachine\Root

  macOS（Safari 與 Chrome 使用系統鑰匙圈）
    sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain internal-root-ca.crt
```

## 附錄 C  維運

```text
  Harbor 狀態        systemctl status harbor.service
                     cd /opt/harbor && docker compose ps
  Harbor 日誌        /var/log/harbor/*.log
  目前憑證           openssl x509 -in /etc/harbor/pki/harbor.crt -noout -serial -dates
  續簽排程           systemctl list-timers cert-renewer@harbor.timer
  續簽紀錄           journalctl -u cert-renewer@harbor.service
                     journalctl -t harbor-cert-reload
  手動立即續簽       systemctl start cert-renewer@harbor.service
                     （效期剩不到 1/3 才會真的續簽；要強制續簽可執行
                      /usr/local/sbin/step ca renew --force /pki/harbor.crt /pki/harbor.key
                      && /usr/local/sbin/harbor-cert-reload）
  憑證過期才發現     不需人工處理：CA 已開啟 allowRenewalAfterExpiry，timer 會直接續簽
  修改 harbor.yml    cd /opt/harbor && docker compose down && ./prepare --with-trivy
                     && systemctl restart harbor.service
                     （prepare 會重寫 docker-compose.yml，override 檔不受影響）
  更新 Trivy 資料庫  離線環境不會自動更新，建議每週一次：在準備端重做第 6 章第 2-4 步，
                     將 tar.gz 與 .sha256 搬入離線端，重做第 6 章第 5-7 步
                     （不需重啟 trivy-adapter，下一次掃描即使用新資料庫）；
                     以 metadata.json 的 UpdatedAt 確認資料庫日期
  升級 Harbor 時     trivy-adapter 內建的 Trivy 版本可能改變，準備端下載資料庫所用的
                     aquasec/trivy 版本要跟著改（docker exec trivy-adapter trivy --version）
  Root CA 下載       Harbor API getcert 提供的是 /var/lib/harbor/ca_download/ca.crt 這份複本；
                     Root CA 換發後重做第 10 章第 5 步，並把新指紋交給 client
  client robot 帳號  robot$dockerhub+client-pull 只能從 dockerhub 專案拉取，365 天後到期；
                     到期前重跑第 10 章（刪除舊帳號、建立新帳號並把新密碼交給 client），
                     再於 client 重做第 11 章第 3 步登入。密碼疑似外洩時也照這樣換發。
                     要給其他 client 不同帳號時，把第 10 章的 "name" 換成別的名稱
  掃描與 SBOM        網頁：Projects → 專案 → 映像檔 → SCAN VULNERABILITY / GENERATE SBOM
                     API：POST .../artifacts/<tag>/scan
                          弱點掃描 body 免填；SBOM body 為 {"scan_type":"sbom"}
```

## 附錄 D  驗證腳本（harbor/verify/）

```text
  v00-browser-image.sh   在 client（.3）建立 headless Chromium 檢查映像檔
  v01-ports-firewall.sh  80 不通、443 與 9090 可連；故意改錯允許網段時 9090 必須被擋
  v02-clients.sh         client podman login/push/pull、Harbor 主機 docker pull、
                         瀏覽器（已信任 CA）開啟 Harbor 無憑證錯誤；對照組（未信任 CA）
                         必須出現 ERR_CERT_AUTHORITY_INVALID
  v03-renew-auto.sh      15 分鐘短效憑證，timer 在到期前自動換證，client 觀察到序號改變
  v04-renew-expired.sh   憑證已過期（client 連線失敗）後，續簽服務仍能換證並恢復連線
  v05-restore-30d.sh     換回 30 天正式憑證
  v06-reboot.sh          重開機後 Harbor、Step CA、續簽 timer 自動恢復
  v07-offline-network.sh Harbor 容器連 ghcr.io 必須逾時；對照組：harbor0 以外的容器可連
  v08a-test-images.sh    推送 alpine:3.12.0 與只含 log4j-core-2.14.1.jar 的測試映像檔
  v08b-scan-without-db.sh 對照組：尚未載入資料庫時，離線掃描必須失敗
  v08c-scan-sbom.sh      離線弱點掃描（alpine 有 OS 漏洞、log4j 有 CVE-2021-44228）與
                         SPDX SBOM（列出 log4j-core 2.14.1）
  v09-renew-walkthrough.sh 逐步執行換證流程，每一步比對主機檔案、nginx 容器檔案、
                         client 實際拿到的憑證序號，並驗證 nginx 未重啟、client 可用
  v10-proxy-cache.sh     Proxy cache：Harbor 容器仍無法直接上網、只能連 Nexus 443；client 經
                         Harbor 拉取 Docker Hub 映像檔，Harbor 與 Nexus 都有快取且 config digest
                         與 client 一致；自動以 Trivy 掃描；Nexus 連不上 Docker Hub 時已快取的
                         仍可拉取、未快取的失敗；超過專案配額時 client 仍拿得到但 Harbor 不再快取；
                         保留政策試跑與 GC 都成功
```

## 附錄 E  疑難排解（建置時實際遇到的問題）

```text
  症狀  在乾淨的 client 照第 11 章第 2 步下載 Root CA，curl: (23) Failure writing output to destination
  原因  ~/harbor-client 目錄不存在（舊版手冊假設第 10 章第 6 步交付密碼時已建立）
  處理  先 mkdir -p -m 700 ~/harbor-client（第 11 章第 2 步已加上）；同一個 shell 要先做第 1 步設定 $R

  症狀  harbor.yml 已註解 http，80 仍然對外
  原因  Harbor prepare 產生的 docker-compose.yml 一律發布 80:8080（導向 https）
  處理  docker-compose.override.yml 以 ports: !override 重新定義（第 5 章）

  症狀  firewalld 沒開放 9090，外部仍能連 9090
  原因  Docker 以 NAT 發布埠，不經過 firewalld zone 的 INPUT 規則
  處理  在 DOCKER-USER 鏈限制來源（第 5 章）

  症狀  離線掃描失敗：--skip-db-update cannot be specified on the first run
  原因  skip_update: true 但 /var/lib/harbor/trivy-adapter/trivy 沒有資料庫
  處理  依第 6 章載入資料庫，確認擁有者為 10000:10000

  症狀  以 API 產生 SBOM 回 422 cannot unmarshal object into ... ScanType.scan_type
  原因  body 寫成 {"scan_type":{"scan_type":"sbom"}}
  處理  body 改為 {"scan_type":"sbom"}

  症狀  安裝完成後 nginx、jobservice 短暫顯示 Restarting
  原因  啟動順序，nginx 啟動時 jobservice 尚未就緒
  處理  不需處理，約 30 秒內全部轉為 healthy

  症狀  Harbor 附錄 A 以 API 建立保留政策回 400
  原因  建立 proxy cache 專案時，Harbor 已自動產生一條預設保留政策（7 天）
  處理  以專案的 retention_id 改用 PUT 更新該政策（附錄 A）；網頁操作則是編輯既有規則（第 9 章第 7 步）

  症狀  podman 經 proxy cache 拉取後，Harbor 的映像檔沒有 tag，且幾分鐘後才出現 manifest list
  原因  Harbor 只在收到 HEAD 請求時補 tag（Docker client 會送，podman 不會）；多平台的
        manifest list 會等其他平台約 400 秒後，只保留已快取的平台另存一份
  處理  不需處理，拉取不受影響；GC 不可開啟「刪除沒有 tag 的映像檔」，否則每週會清掉
        仍在使用的快取（第 9 章），沒有 tag 的過期快取由保留政策依拉取時間刪除

  症狀  刪除 proxy cache 專案後以同名重建，拉取正常，但 Harbor 只存了單一平台的 manifest，
        等多久都沒有 manifest list
  原因  Harbor 把上游的 manifest list 快取在 Redis（cache:manifestlist:<專案>/<repo>:<digest>，
        保留 7 天），刪除專案不會清除；同名專案重建後直接用舊快取回應，不再存成 artifact
  處理  拉取不受影響。要恢復原本行為就清除這些 key：
          docker exec redis redis-cli -n 0 --scan --pattern 'cache:manifestlist:dockerhub/*'
        逐一以 redis-cli del 刪除（harbor/verify/v11-remove-proxy-cache.sh 第 3 步）

  症狀  Harbor 與 Nexus 之間斷線時，podman 以 tag 拉取已快取的映像檔仍失敗
  原因  上游不可用時 Harbor 只用有 tag 的本機快取，podman 拉取的快取沒有 tag
  處理  恢復 Harbor → Nexus 連線；外網中斷（Nexus 連不上 Docker Hub）則不受影響，
        Nexus 以快取回應

  症狀  外網恢復後，先前失敗的映像檔短時間內仍回 not found
  原因  Nexus 在上游失敗時自動暫停 proxy（AUTO_BLOCKED，約 40 秒起，連續失敗會加長）
  處理  不需處理，暫停結束後自動恢復；Nexus log 會出現 Repository status ... changed to READY
```
