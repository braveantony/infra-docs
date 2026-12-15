---
title: 建置 SOP
sidebar_position: 3
---

# 標準作業程序：建置 Step CA + Harbor + Nexus

**負責人**：平台管理員　|　**檢討週期**：每季，或任一元件升版時

## 目的

讓任何一位平台管理員都能在全新主機上，依相同順序建出一致的環境，並確認：

- 憑證會自動續簽；
- Harbor 處於離線狀態，但仍能掃描映像檔；
- 用戶端可以經由 Nexus 取得 Docker Hub 的映像檔。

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
| 備份還原演練 | 平台管理員 | 平台負責人 | | 資安負責人 |

## 流程

點一下圖可以全螢幕放大。

```mermaid
flowchart TD
  dns[DNS 記錄：ca / harbor / nexus / dockerhub.nexus] --> ca[Step CA 第 1–3 章]
  ca --> harbor[Harbor 第 1–8 章：安裝、離線、Trivy、自動續簽]
  ca --> nexus[Nexus 第 1–9 章：Pod、自動續簽、管理設定、raw 倉庫]
  token[操作者建立 Docker Hub token secret] --> nproxy
  nexus --> nproxy[Nexus 第 10 章：Docker Hub proxy、harbor-pull 帳號]
  harbor --> hproxy[Harbor 第 9 章：proxy cache 專案]
  nproxy --> hproxy
  hproxy --> robot[Harbor 第 10 章：client 用的唯讀 robot 帳號]
  robot --> client[Harbor 第 11 章：client 拉取 Docker Hub 映像檔]
  client --> verify[執行驗證腳本、對照檢查清單]
```

## 詳細步驟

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
- **怎麼做**：依 [Step CA 第 1–3 章](stepca/overview.md)執行。
- **產出**：
  - Root CA 指紋，後續每台主機都要用到；
  - `admin` provisioner 的密碼，以 podman secret 保存在 CA 主機。

### 步驟 3：建置 Harbor

- **誰**：平台管理員
- **前提**：步驟 2 完成；執行者可以用 SSH 金鑰登入 CA 主機，而且 sudo 不需要密碼。
- **怎麼做**：依 [Harbor 第 1–8 章](harbor/overview.md)執行。第 5 章會在安裝**前**先設好離線防火牆規則。
- **產出**：
  - Harbor 只開放 443；
  - Harbor 容器無法連外網；
  - Trivy 能用離線資料庫掃描；
  - 憑證會自動續簽。

### 步驟 4：建置 Nexus

- **誰**：平台管理員
- **怎麼做**：依 [Nexus 第 1–9 章](nexus/overview.md)執行。
- **產出**：
  - Nexus 以 Pod 形式運作；
  - admin 密碼與 secret 加密金鑰存成 podman secret；
  - 匿名存取已關閉；
  - 已建立 `raw-hosted` 倉庫，並設好清理排程。

### 步驟 5：建立 Docker Hub token

- **誰**：Docker Hub 帳號持有人
- **怎麼做**：
  1. 在 Docker Hub 建立權限為 *Public Repo Read-only* 的 Personal Access Token。
  2. 以 **nexus 帳號**登入 Nexus 主機，用 [Nexus 第 10 章](nexus/10-docker-proxy.md)第 1 步的 `read -rsp` 指令存成 podman secret。輸入時畫面不顯示，token 不會留在指令歷史。
- **產出**：nexus 帳號擁有 podman secret `nexus-dockerhub`。

### 步驟 6：設定 proxy cache

- **誰**：平台管理員
- **怎麼做**：
  1. 執行 Nexus 第 10 章。
  2. 再執行 [Harbor 第 9 章](harbor/09-proxy-cache.md)。
  3. 執行 [Harbor 第 10 章](harbor/10-client-robot.md)，建立只能拉取 dockerhub 專案的 robot 帳號，並把 Root CA 與帳號密碼交給 client。
  4. 在 client 執行 [Harbor 第 11 章](harbor/11-client-pull.md)：信任 Root CA、以 robot 帳號登入、拉取映像檔。
- **產出**：用戶端以 robot 帳號拉取 `harbor.example.internal/dockerhub/<映像檔>`，例如 `docker.io/library/alpine:3.21` 寫成 `harbor.example.internal/dockerhub/library/alpine:3.21`。

### 步驟 7：驗證

- **誰**：平台管理員
- **怎麼做**：
  1. 執行各元件 `verify/` 目錄下的腳本（見[驗證項目一覽](verification.md)）。
  2. 對照[檢查清單](checklists.md)逐項確認。
- **產出**：每個驗證腳本都以 `PASS` 結束。

## 例外與邊界情況

| 情況 | 處理方式 |
|---|---|
| 在錯誤的帳號建立 secret（例如 Docker Hub token 建在個人帳號，不在 nexus 帳號） | 以管線搬到正確帳號，內容不顯示；再刪除錯誤帳號的那一份 |
| 以 `sudo -iu`、`su -` 切換帳號後，`systemctl --user` 出現 `Failed to connect to bus` | 這兩種切換方式不會建立登入 session。帳號建立時已在 profile 設好 `XDG_RUNTIME_DIR`；也可以改用 `sudo systemctl --user -M <帳號>@ ...` |
| Harbor 第一次掃描時還沒有 Trivy 資料庫 | 掃描會失敗，訊息為 `--skip-db-update cannot be specified on the first run`。先完成 Harbor 第 6 章載入資料庫 |
| 用戶端從 Harbor 拉多平台映像檔後，Harbor 沒有馬上出現 tag | 正常現象。Harbor 會等 manifest list 中的其他平台，約 400 秒後才保留已快取的平台。podman 以 GET 拉取時，Harbor 不會加 tag；Docker 用戶端會先送 HEAD 查 tag，Harbor 收到後才加上 tag |
| 外網中斷（Nexus 連不上 Docker Hub） | Nexus 已快取的映像檔可照常拉取；尚未快取的會失敗。不需處理，外網恢復後自動回復 |
| Harbor 與 Nexus 之間斷線 | Harbor 每 5 分鐘做一次健康檢查，endpoint 被標為 unhealthy 後只提供有 tag 的本機快取；podman 拉取的快取沒有 tag，會失敗。請優先恢復這段連線 |
| Harbor `dockerhub` 專案超過配額 | 用戶端仍能拉取，但 Harbor 不再快取新映像檔，每次都經 Nexus 轉送。請清理舊映像檔，或調高配額 |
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
- 各元件的「維運與疑難排解」頁
