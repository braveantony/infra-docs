---
title: "Harbor 維運與疑難排解"
source_sha256: 5047c2d2b9ff
sidebar_position: 99
---

# Harbor 維運與疑難排解

Client 信任 Root CA、日常維運、驗證腳本，以及建置時遇過的問題。

:::caution 範例值
本頁的主機名稱、IP、檔名都是範例值，請換成你環境的實際值。
:::

## 附錄 B　Client 信任 Root CA

Root CA 只要信任一次，之後 Harbor 憑證怎麼續簽，client 都不用再改。

### 取得 Root CA

任選一個來源，下載後一定要核對指紋：

| 來源 | 位置 |
|---|---|
| Harbor API | `https://harbor.example.internal/api/v2.0/systeminfo/getcert`，第 11 章第 2 步的做法 |
| Harbor 主機 | `/etc/pki/ca-trust/source/anchors/internal-root-ca.crt` |
| Step CA | `https://ca.example.internal:9000/roots.pem` |

```bash
curl -sk https://ca.example.internal:9000/roots.pem -o internal-root-ca.crt
openssl x509 -in internal-root-ca.crt -noout -fingerprint -sha256
```

指紋以 CA 主機上顯示的為準。

### 依工具或作業系統加入信任

**Docker**

```bash
sudo mkdir -p /etc/docker/certs.d/harbor.example.internal
sudo cp internal-root-ca.crt /etc/docker/certs.d/harbor.example.internal/ca.crt
```

**Podman，rootless 使用者**

```bash
mkdir -p ~/.config/containers/certs.d/harbor.example.internal
cp internal-root-ca.crt ~/.config/containers/certs.d/harbor.example.internal/ca.crt
```

**RHEL、Rocky、Fedora**

```bash
sudo cp internal-root-ca.crt /etc/pki/ca-trust/source/anchors/
sudo update-ca-trust
```

**Ubuntu、Debian**

```bash
sudo cp internal-root-ca.crt /usr/local/share/ca-certificates/internal-root-ca.crt
sudo update-ca-certificates
```

**Linux 上的 Chrome、Chromium**

```bash
certutil -d sql:$HOME/.pki/nssdb -A -t "C,," -n internal-root -i internal-root-ca.crt
```

**Linux 上的 Firefox**

設定 → 隱私權與安全性 → 憑證 → 檢視憑證 → 憑證機構 → 匯入，勾選「信任由此憑證機構來辨識網站」。

**Windows**：以系統管理員開啟 PowerShell。Chrome 與 Edge 使用系統信任。

```powershell
Import-Certificate -FilePath .\internal-root-ca.crt -CertStoreLocation Cert:\LocalMachine\Root
```

**macOS**：Safari 與 Chrome 使用系統鑰匙圈。

```bash
sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain internal-root-ca.crt
```

## 附錄 C　維運

以下指令都在 Harbor 主機以 root 執行。

### 查看狀態

| 要做什麼 | 指令 |
|---|---|
| Harbor 狀態 | `systemctl status harbor.service`，或 `cd /opt/harbor && docker compose ps` |
| Harbor 日誌 | `/var/log/harbor/*.log` |
| 目前憑證 | `openssl x509 -in /etc/harbor/pki/harbor.crt -noout -serial -dates` |
| 續簽排程 | `systemctl list-timers cert-renewer@harbor.timer` |
| 續簽紀錄 | `journalctl -u cert-renewer@harbor.service`、`journalctl -t harbor-cert-reload` |
| Trivy 資料庫日期 | `/var/lib/harbor/trivy-adapter/trivy/db/metadata.json` 的 `UpdatedAt` |

### 憑證續簽

平常不用處理。憑證效期剩不到 1/3 時，timer 會自動續簽；就算憑證已經過期，CA 也允許直接續簽。

要立即檢查一次：

```bash
systemctl start cert-renewer@harbor.service
```

效期還長時這個指令不會換證。要強制換證：

```bash
/usr/local/sbin/step ca renew --force /pki/harbor.crt /pki/harbor.key \
  && /usr/local/sbin/harbor-cert-reload
```

### 修改 harbor.yml

```bash
cd /opt/harbor && docker compose down && ./prepare --with-trivy \
  && systemctl restart harbor.service
```

`prepare` 會重寫 `docker-compose.yml`，`docker-compose.override.yml` 不受影響。

### Trivy 資料庫

- 完成第 12 章後會自動更新：資料庫過期後，下一次掃描前經 Nexus 下載新版。
- Nexus 無法使用時改回手動：重做第 6 章，並把 `harbor.yml` 的 `skip_update`、`skip_java_db_update` 改回 `true`。
- 升級 Harbor 時，trivy-adapter 內建的 Trivy 版本可能改變。手動更新用的 `aquasec/trivy` 版本要跟著改，版本用 `docker exec trivy-adapter trivy --version` 查。

### Root CA 換發

Harbor API 提供的 Root CA 是 `/var/lib/harbor/ca_download/ca.crt` 這份複本。Root CA 換發後，重做第 10 章第 5 步，並把新指紋交給 client。

### client 的 robot 帳號

- `robot$dockerhub+client-pull` 只能從 `dockerhub` 專案拉取，365 天後到期。
- 可拉取的 image 由 Nexus 白名單決定，見 Nexus 第 12 章。
- 到期前或密碼疑似外洩時，重跑第 10 章換發新密碼，client 再重做第 11 章第 3 步登入。
- 要給其他 client 不同帳號，把第 10 章的 `"name"` 換成別的名稱。

### 掃描與 SBOM

- **網頁**：Projects → 專案 → image → SCAN VULNERABILITY 或 GENERATE SBOM。
- **API**：`POST .../artifacts/<tag>/scan`。弱點掃描不用帶 body；SBOM 的 body 是 `{"scan_type":"sbom"}`。

## 附錄 D　驗證腳本

| 腳本 | 驗證內容 |
|---|---|
| `v00-browser-image.sh` | 在 client 建立 headless Chromium 檢查用的 image |
| `v01-ports-firewall.sh` | 80 不通，443 與 9090 可連；允許網段改錯時 9090 被擋 |
| `v02-clients.sh` | client 用 podman login、push、pull；瀏覽器信任 CA 後沒有憑證錯誤，沒信任時一定出錯 |
| `v03-renew-auto.sh` | 15 分鐘短效憑證到期前自動換證，client 看到序號改變 |
| `v04-renew-expired.sh` | 憑證過期後，續簽服務仍能換證並恢復連線 |
| `v05-restore-30d.sh` | 換回 30 天正式憑證 |
| `v06-reboot.sh` | 重開機後 Harbor、Step CA、續簽 timer 自動恢復 |
| `v07-offline-network.sh` | Harbor container 無法直接上網；其他 container 可以 |
| `v08a-test-images.sh` | 推送 alpine:3.12.0 與 log4j 測試 image |
| `v08b-scan-without-db.sh` | 沒有資料庫時離線掃描一定失敗 |
| `v08c-scan-sbom.sh` | 離線掃描找到 OS 漏洞與 CVE-2021-44228，並產生 SBOM |
| `v09-renew-walkthrough.sh` | 逐步換證，每一步比對憑證序號，nginx 不重啟 |
| `v10-proxy-cache.sh` | client 經 Harbor 拉取 Docker Hub image，Harbor 與 Nexus 都有快取；斷網、配額、保留政策、GC 都符合預期 |

## 附錄 E　疑難排解

### 拉取 Docker Hub image 出現 not found

錯誤訊息：`unknown: repository dockerhub/<image> not found` 或 `artifact dockerhub/<image>:<tag> not found`，但 Docker Hub 上確實有這個 image。

- **原因**：image 或 tag 不在 Nexus 白名單（Nexus 第 12 章）。Nexus 回 403，Harbor 轉成 not found。
- **處理**：先到 Docker Hub 確認這個 tag 存在。tag 不存在時，訊息是 `resource not found: ... tag <tag> not found`。存在的話，請 Nexus 管理員把 image 加入白名單（Nexus 第 12 章或附錄 F），加入後立即可以拉取。

### 掃描失敗：429 Too Many Requests

trivy-adapter 日誌出現 `429 Too Many Requests` 或 `Too many authentication attempts`。

- **原因**：Nexus 連續收到失敗的登入，會暫時拒絕請求。常見於 Nexus 第 11 章的匿名存取或 DockerToken realm 沒生效。
- **處理**：在 Nexus 重跑第 11 章，第 6 步 PASS 後再掃描。暫時拒絕約一分鐘內自動解除。

### 下載 Root CA 時 curl: (23)

錯誤訊息：`curl: (23) Failure writing output to destination`

- **原因**：`~/harbor-client` 目錄不存在。
- **處理**：先 `mkdir -p -m 700 ~/harbor-client`，第 11 章第 2 步已經加上。同一個 shell 要先做第 1 步設定 `$R`。

### 已關閉 http，80 仍然對外

- **原因**：Harbor `prepare` 產生的 `docker-compose.yml` 一律發布 80。
- **處理**：在 `docker-compose.override.yml` 以 `ports: !override` 重新定義，見第 5 章。

### firewalld 沒開 9090，外部仍連得到

- **原因**：Docker 以 NAT 發布埠，不經過 firewalld zone 的規則。
- **處理**：在 `DOCKER-USER` 鏈限制來源，見第 5 章。

### 離線掃描失敗：cannot be specified on the first run

錯誤訊息：`--skip-db-update cannot be specified on the first run`

- **原因**：`skip_update: true`，但 Trivy 資料目錄沒有資料庫。
- **處理**：依第 6 章載入資料庫，確認擁有者是 `10000:10000`。

### 產生 SBOM 回 422

錯誤訊息：`cannot unmarshal object into ... ScanType.scan_type`

- **原因**：body 寫成 `{"scan_type":{"scan_type":"sbom"}}`。
- **處理**：body 改為 `{"scan_type":"sbom"}`。

### 安裝後 nginx、jobservice 短暫重啟

- **原因**：啟動順序，nginx 啟動時 jobservice 還沒就緒。
- **處理**：不用處理，約 30 秒內全部轉為 healthy。

### 以 API 建立保留政策回 400

- **原因**：建立 proxy cache 專案時，Harbor 已自動產生一條 7 天的預設保留政策。
- **處理**：用專案的 `retention_id` 改以 PUT 更新，見附錄 A。網頁操作則是編輯既有規則，見第 9 章第 7 步。

### podman 拉取後 image 沒有 tag

幾分鐘後才出現 manifest list。

- **原因**：Harbor 只在收到 HEAD 請求時補 tag，Docker 會送，podman 不會。多平台的 manifest list 會等約 400 秒後才存。
- **處理**：不用處理，拉取不受影響。GC 不可開啟「刪除沒有 tag 的 image」，否則每週會清掉還在用的快取。

### 同名重建 proxy cache 專案後沒有 manifest list

- **原因**：Harbor 把上游的 manifest list 快取在 Redis 7 天，刪除專案不會清除。
- **處理**：拉取不受影響。要恢復原本行為，找出這些 key 後逐一用 `redis-cli del` 刪除，做法見 `harbor/verify/v11-remove-proxy-cache.sh` 第 3 步：

  ```bash
  docker exec redis redis-cli -n 0 --scan --pattern 'cache:manifestlist:dockerhub/*'
  ```

### Harbor 連不到 Nexus 時，已快取的 image 也拉不到

- **原因**：上游不可用時，Harbor 只用有 tag 的本機快取，podman 拉取的快取沒有 tag。
- **處理**：恢復 Harbor 到 Nexus 的連線。如果只是 Nexus 連不到 Docker Hub，不受影響，Nexus 會用快取回應。

### 外網恢復後仍回 not found

- **原因**：Nexus 在上游失敗時會自動暫停 proxy，約 40 秒起，連續失敗會加長。
- **處理**：不用處理，暫停結束後自動恢復。
