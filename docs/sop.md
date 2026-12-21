---
title: 建置 SOP
sidebar_position: 3
---

# 標準作業程序：建置 Step CA + Harbor + Nexus

**負責人**：平台管理員　|　**檢討週期**：每季，或任一元件升版時

## 目的

讓任何一位平台管理員都能在全新主機上，依相同順序建出一致的環境，並確認：

- 憑證會自動續簽；
- Harbor 處於離線狀態，但仍能掃描 image；
- 用戶端可以經由 Nexus 取得 Docker Hub 的 image，但只限管理員允許的 image。

## 範圍

**包含**：三台主機的作業系統層準備、服務安裝、憑證、開機自動啟動、保留與清理政策、備份還原、驗證。

**不包含**：

- DNS 伺服器本身；
- 主機作業系統安裝；
- Docker Hub 帳號申請；
- 用戶端的 Root CA 信任設定（請另依各平台做法匯入 Root CA）。

## RACI

角色是建議值，請依組織調整。

| 步驟 | 負責執行（R） | 最終負責（A） | 事先諮詢（C） | 事後告知（I） |
|---|---|---|---|---|
| 建立 DNS 記錄 | 網路管理員 | 平台負責人 | 平台管理員 | |
| 建置 Step CA、保管 CA 密碼 | 平台管理員 | 資安負責人 | | 平台負責人 |
| 建置 Harbor | 平台管理員 | 平台負責人 | 資安負責人（防火牆規則） | 開發團隊 |
| 建置 Nexus | 平台管理員 | 平台負責人 | | 開發團隊 |
| 建立 Docker Hub token | Docker Hub 帳號持有人 | 平台負責人 | 資安負責人 | 平台管理員 |
| 設定 proxy cache | 平台管理員 | 平台負責人 | 資安負責人（對外連線） | 開發團隊 |
| 更新 Trivy 資料庫 | 平台管理員 | 資安負責人 | | 開發團隊 |
| 維護 Docker Hub 白名單 | 平台管理員 | 資安負責人 | 開發團隊（需要的 image） | 開發團隊 |
| 備份還原演練 | 平台管理員 | 平台負責人 | | 資安負責人 |

## 流程

點一下圖可以全螢幕放大。

```mermaid
flowchart TD
  dns[步驟 1 DNS 記錄] --> ca[步驟 2 Step CA 第 1–3 章]
  ca --> harbor[步驟 3 Harbor 第 1–8 章]
  ca --> nexus[步驟 4 Nexus 第 1–9 章]
  nexus --> nproxy[步驟 5 Nexus 第 10 章]
  harbor --> hproxy[步驟 6 Harbor 第 9 章]
  nproxy --> hproxy
  hproxy --> client[步驟 7 Harbor 第 10–11 章]
  nproxy --> trivy[步驟 8 Nexus 第 11 章<br/>Harbor 第 12 章]
  nproxy --> allow[步驟 9 Nexus 第 12 章]
  client --> verify[步驟 10 驗證]
  trivy --> verify
  allow --> verify
```

## 詳細步驟

每個步驟列出要做的章節，名稱與左側目錄相同，依序點進去照做即可。

### 步驟 1：建立 DNS 記錄

- **誰**：網路管理員
- **何時**：開始建置前
- **怎麼做**：建立 A 記錄：
  - `ca.example.internal` → 10.0.0.3
  - `harbor.example.internal` → 10.0.0.71
  - `nexus.example.internal` 與 `dockerhub.nexus.example.internal` → 10.0.0.72
- **產出**：三台主機都能解析這四個名稱。

### 步驟 2：建置 Step CA

- **誰**：平台管理員
- **目錄**：Step CA

<!-- chapters:stepca:1-3 -->

- [第 1 章 建立 Step CA 專用執行帳號](stepca/01-account.md)
- [第 2 章 初始化 CA](stepca/02-init-ca.md)
- [第 3 章 啟動 Step CA 服務](stepca/03-service.md)

<!-- end chapters -->

- **產出**：Root CA 指紋（後續每台主機都要用到）；`admin` provisioner 的密碼以 podman secret 保存在 CA 主機。

### 步驟 3：建置 Harbor

- **誰**：平台管理員
- **前提**：步驟 2 完成；執行者可以用 SSH 金鑰登入 CA 主機，而且 sudo 不需要密碼。
- **目錄**：Harbor

<!-- chapters:harbor:1-8 -->

- [第 1 章 完全移除 Podman](harbor/01-remove-podman.md)
- [第 2 章 安裝 Docker CE](harbor/02-docker.md)
- [第 3 章 設定 step 用戶端並信任 Root CA](harbor/03-step-client.md)
- [第 4 章 向 Step CA 申請 Harbor 伺服器憑證](harbor/04-first-cert.md)
- [第 5 章 安裝 Harbor](harbor/05-install-harbor.md)
- [第 6 章 載入 Trivy 漏洞資料庫](harbor/06-trivy-db.md)
- [第 7 章 開機自動啟動](harbor/07-service.md)
- [第 8 章 憑證自動續簽](harbor/08-auto-renew.md)

<!-- end chapters -->

- **產出**：Harbor 只開放 443、container 無法連外網、Trivy 能用離線資料庫掃描、憑證會自動續簽。

### 步驟 4：建置 Nexus

- **誰**：平台管理員
- **目錄**：Nexus Repository

<!-- chapters:nexus:1-9 -->

- [第 1 章 建立 Nexus 專用執行帳號](nexus/01-account.md)
- [第 2 章 主機前置準備](nexus/02-host-prep.md)
- [第 3 章 從 Step CA 取得 Root CA 指紋與一次性 token](nexus/03-ca-token.md)
- [第 4 章 信任 Root CA 並向 Step CA 申請 Nexus 伺服器憑證](nexus/04-pki.md)
- [第 5 章 準備資料 volume 與設定檔](nexus/05-config.md)
- [第 6 章 啟動 Nexus 服務](nexus/06-service.md)
- [第 7 章 完成 Nexus 初始管理設定](nexus/07-admin.md)
- [第 8 章 設定保留政策](nexus/08-retention.md)
- [第 9 章 建立 raw 儲存庫](nexus/09-repo.md)

<!-- end chapters -->

- **產出**：Nexus 以 Pod 形式運作、匿名存取已關閉、已建立 `raw-hosted` 倉庫並設好清理排程。

### 步驟 5：設定 Nexus 的 Docker Hub proxy

- **誰**：Docker Hub 帳號持有人建立 token，平台管理員設定 Nexus
- **目錄**：Nexus Repository

<!-- chapters:nexus:10-10 -->

- [第 10 章 建立 Docker Hub proxy 儲存庫](nexus/10-docker-proxy.md)

<!-- end chapters -->

- **怎麼做**：先在 Docker Hub 建立權限為 *Public Repo Read-only* 的 Personal Access Token，再照上面這一章做；token 在第 1 步以 `read -rsp` 存成 podman secret，畫面不顯示。
- **產出**：Nexus 的 Docker Hub proxy 儲存庫，與給 Harbor 使用的唯讀帳號 `harbor-pull`。

### 步驟 6：設定 Harbor 的 proxy cache

- **誰**：平台管理員
- **前提**：步驟 3、步驟 5 完成。
- **目錄**：Harbor

<!-- chapters:harbor:9-9 -->

- [第 9 章 Harbor 經由 Nexus 拉取 Docker Hub image](harbor/09-proxy-cache.md)

<!-- end chapters -->

- **產出**：Harbor 的 `dockerhub` 專案經由 Nexus 拉取 Docker Hub image。

### 步驟 7：讓 client 拉取 image

- **誰**：平台管理員建立帳號，client 使用者在自己的主機照做
- **目錄**：Harbor

<!-- chapters:harbor:10-11 -->

- [第 10 章 建立 client 拉取用的帳號](harbor/10-client-robot.md)
- [第 11 章 Client 拉取 Docker Hub image](harbor/11-client-pull.md)

<!-- end chapters -->

- **產出**：client 以唯讀 robot 帳號拉取 `harbor.example.internal/dockerhub/<image>`，例如 `docker.io/library/alpine:3.21` 寫成 `harbor.example.internal/dockerhub/library/alpine:3.21`。

### 步驟 8：讓 Trivy 資料庫自動更新

- **誰**：平台管理員
- **前提**：步驟 3、步驟 5 完成。
- **目錄**：先做 Nexus Repository，再做 Harbor

<!-- chapters:nexus:11-11 -->

- [第 11 章 建立 Trivy 資料庫 proxy 儲存庫](nexus/11-trivy-db-proxy.md)

<!-- end chapters -->

<!-- chapters:harbor:12-12 -->

- [第 12 章 Trivy 資料庫自動更新](harbor/12-trivy-auto-update.md)

<!-- end chapters -->

- **產出**：Nexus 的 `ghcr-proxy` 只開放這一個儲存庫匿名讀取；Harbor 的 Trivy 在資料庫過期後，下一次掃描前自動經 Nexus 下載新版。

### 步驟 9：限制可拉取的 Docker Hub image

- **誰**：平台管理員；開發團隊提出需要的 image，資安負責人核准
- **前提**：步驟 5 完成。
- **目錄**：Nexus Repository

<!-- chapters:nexus:12-13 -->

- [第 12 章 限制可拉取的 Docker Hub image](nexus/12-allowlist.md)
- [第 13 章 在乾淨的 client 驗證 Docker Hub 白名單](nexus/13-allowlist-client.md)

<!-- end chapters -->

- **產出**：Nexus 的白名單 `dockerhub-allowlist` 套用到 Docker Hub proxy，client 經 Harbor 只拉得到白名單內的 image，其他會看到 `not found`。日後增減 image 見 [Nexus 維運](nexus/operations.md)。

### 步驟 10：驗證

- **誰**：平台管理員
- **怎麼做**：
  1. 執行各元件 `verify/` 目錄下的腳本（見[驗證項目一覽](verification.md)）。
  2. 對照[檢查清單](checklists.md)逐項確認。
- **產出**：每個驗證腳本都以 `PASS` 結束。

## 建置完成之後

日常維運、修改設定、備份還原都在各元件目錄的「附錄」與「維運」頁；出問題時查各元件的「疑難排解」頁：

<!-- chapters:stepca:appendix -->

- **Step CA**：
  - [附錄 A 修改 ca.json 並重啟](stepca/90-config-change-restart.md)
  - [附錄 B 修改 ca.json 不重啟](stepca/91-config-change-sighup.md)
  - [附錄 C 備份](stepca/92-backup.md)
  - [Step CA 維運](stepca/operations.md)

<!-- end chapters -->

<!-- chapters:harbor:appendix -->

- **Harbor**：
  - [附錄 A 以 API 建立 Proxy Cache 設定](harbor/90-proxy-cache-api.md)
  - [Harbor 維運](harbor/operations.md)

<!-- end chapters -->

<!-- chapters:nexus:appendix -->

- **Nexus Repository**：
  - [附錄 A 修改 nginx 站台設定](nexus/90-config-change-nginx.md)
  - [附錄 B 修改 Nexus 主設定](nexus/91-config-change-restart.md)
  - [附錄 C 備份](nexus/92-backup.md)
  - [附錄 D 從備份還原](nexus/93-restore.md)
  - [附錄 E 以 API 建立 Docker Hub proxy 設定](nexus/94-docker-proxy-api.md)
  - [附錄 F 以 API 設定 Docker Hub 白名單](nexus/95-allowlist-api.md)
  - [Nexus Repository 維運](nexus/operations.md)

<!-- end chapters -->

## 例外與邊界情況

| 情況 | 處理方式 |
|---|---|
| 在錯誤的帳號建立 secret（例如 Docker Hub token 建在個人帳號，不在 nexus 帳號） | 以管線搬到正確帳號，內容不顯示；再刪除錯誤帳號的那一份 |
| 以 `sudo -iu`、`su -` 切換帳號後，`systemctl --user` 出現 `Failed to connect to bus` | 這兩種切換方式不會建立登入 session。帳號建立時已在 profile 設好 `XDG_RUNTIME_DIR`；也可以改用 `sudo systemctl --user -M <帳號>@ ...` |
| Harbor 第一次掃描時還沒有 Trivy 資料庫 | 掃描會失敗，訊息為 `--skip-db-update cannot be specified on the first run`。先完成 Harbor 第 6 章載入資料庫 |
| 用戶端從 Harbor 拉多平台 image 後，Harbor 沒有馬上出現 tag | 正常現象。Harbor 會等 manifest list 中的其他平台，約 400 秒後才保留已快取的平台。podman 以 GET 拉取時，Harbor 不會加 tag；Docker 用戶端會先送 HEAD 查 tag，Harbor 收到後才加上 tag |
| 外網中斷（Nexus 連不上 Docker Hub） | Nexus 已快取的 image 可照常拉取；尚未快取的會失敗。不需處理，外網恢復後自動回復 |
| Harbor 與 Nexus 之間斷線 | Harbor 每 5 分鐘做一次健康檢查，endpoint 被標為 unhealthy 後只提供有 tag 的本機快取；podman 拉取的快取沒有 tag，會失敗。請優先恢復這段連線 |
| Harbor `dockerhub` 專案超過配額 | 用戶端仍能拉取，但 Harbor 不再快取新 image，每次都經 Nexus 轉送。請清理舊 image，或調高配額 |
| 憑證已經過期（例如主機關機超過 30 天） | CA 允許過期後續簽，timer 或 sidecar 會自動補簽。驗證腳本涵蓋這個情境 |
| 要更換 Nexus 的 secret 加密金鑰 | 不要直接替換 secret，否則既有加密資料會無法解開。請新增金鑰並呼叫 re-encrypt API |

## 指標

| 指標 | 目標 | 量測方式 |
|---|---|---|
| 憑證剩餘效期 | 永遠大於 10 天 | `step certificate inspect`，或 Harbor/Nexus 的驗證腳本 |
| Trivy 資料庫的更新時間 | 7 天內 | Harbor 掃描報告中的資料庫時間 |
| Harbor `dockerhub` 專案用量 | 小於配額 80% | Harbor API `/quotas` |
| Nexus blob store 用量 | 小於 40 GiB | Nexus 的 soft quota 警告 |
| 備份還原演練 | 每季一次並通過 | Nexus 附錄 C/D 與還原演練腳本 |

## 相關文件

- [架構](architecture.md)
- [檢查清單](checklists.md)
- 各元件的「維運」頁與「疑難排解」頁
