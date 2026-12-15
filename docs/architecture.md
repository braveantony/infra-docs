---
title: 架構
sidebar_position: 2
---

# 架構

## 需求

**功能需求**

- 內部服務都使用內部 CA 簽發的憑證，到期前自動續簽，續簽時不需要人工介入，也不中斷連線。
- Harbor 必須在**不能上網**的網路中運作，仍要能做弱點掃描（Trivy）並產生 SBOM；漏洞資料庫經 Nexus 自動更新。
- Harbor 的使用者要能取得 Docker Hub 的映像檔，但 Harbor 本身不能直接連外網。
- Nexus 提供檔案倉庫（raw），並作為 Docker Hub 的代理。

**非功能需求**

- 開機自動啟動。容器以非 root 執行、唯讀根檔案系統、移除所有 capabilities。
- 機敏資料（密碼、私鑰、token）不出現在畫面、指令歷史、設定檔內文或環境變數。
- 磁碟用量有上限，舊資料定期清理。
- 每一個建置步驟都可以重現，並留有執行紀錄。

**限制**

- Step CA 與 Nexus 以 rootless Podman 執行，每個服務使用專屬帳號，透過 Quadlet 由 systemd 管理。
- Harbor 使用官方 offline installer，以 Docker 執行。

## 元件與連線

三台主機之間有兩條獨立的連線：憑證續簽，以及經由 Nexus 上網。下面分成兩張圖說明。點一下圖可以全螢幕放大，再點一下或按 Esc 關閉。

### 憑證自動續簽

```mermaid
flowchart TB
  stepca["Step CA :9000<br/>10.0.0.3"]
  subgraph H["Harbor 主機 10.0.0.71"]
    direction TB
    timer["systemd timer<br/>每 5 分鐘檢查"] --> renew1["step ca renew"]
    renew1 --> hook["hook：複製憑證"]
    hook --> hnginx["nginx -s reload"]
  end
  subgraph N["Nexus Pod 10.0.0.72"]
    direction TB
    sidecar["step sidecar<br/>renew --daemon"] --> nnginx["nginx<br/>收到 SIGHUP 重新載入"]
  end
  renew1 -- "mTLS 續簽" --> stepca
  sidecar -- "mTLS 續簽" --> stepca
```

### 透過 Nexus 上網

```mermaid
flowchart TB
  client["用戶端"] --> harbor["Harbor（10.0.0.71）<br/>dockerhub 專案"]
  harbor -- "只放行到 Nexus 443<br/>映像檔與 Trivy 資料庫" --> nexus["Nexus（10.0.0.72）<br/>dockerhub-proxy"]
  harbor -. "其他對外連線一律丟棄" .-x internet(("網際網路"))
  nexus -- "Docker Hub 帳號與 token" --> hub[("Docker Hub")]
  nexus -- "公開資料" --> ghcr[("ghcr.io")]
```

| 主機 | 對外開放 | 可以主動連線到 |
|---|---|---|
| Step CA | 9000 | 無 |
| Harbor 主機 | 443；9090（metrics，只限內網） | Harbor 容器網路：只能連 Nexus 的 443。主機本身：Step CA（續簽憑證） |
| Nexus | 443（兩個站台：`nexus.` 與 `dockerhub.nexus.`） | Docker Hub、ghcr.io、Step CA |

## 信任鏈與憑證

```text
Example Internal CA Root CA（10 年，私鑰只在 CA 主機）
 └ Example Internal CA Intermediate CA（10 年）
    ├ harbor.example.internal                         720h（30 天）
    └ nexus.example.internal、dockerhub.nexus.example.internal   720h
```

- 用戶端以 **Root CA 指紋**取得 Root CA（`step ca bootstrap`），不是從網路上隨便下載一份來信任。
- 第一次簽發用一次性 token；之後都以**現有憑證做 mTLS 續簽**，不需要密碼。
- 憑證效期剩下約 1/3 時就會續簽，所以 CA 停機幾天也不會讓服務中斷。

兩台主機取得新憑證的方式不同：

| | Harbor | Nexus |
|---|---|---|
| 誰觸發續簽 | systemd timer，每 5 分鐘檢查一次 | Pod 內 step sidecar（`--daemon`） |
| 憑證怎麼生效 | hook 把憑證複製到 Harbor 的 nginx 掛載目錄，再執行 `nginx -s reload` | sidecar 對 nginx 送 SIGHUP（同一個 UID、共用行程空間） |
| 會不會中斷連線 | 不會（graceful reload） | 不會 |

:::warning Harbor 的一個常見誤解
`harbor.yml` 裡的憑證路徑是**主機路徑**，只有在 `prepare` 或 `install.sh` 時讀取一次，並複製到 `/var/lib/harbor/secret/cert/`。直接更新那個路徑的檔案，Harbor 不會使用新憑證，必須由 hook 複製過去並 reload nginx。詳見 [Harbor 第 8 章](harbor/08-auto-renew.md)。
:::

## 資料流：Harbor 經由 Nexus 拉取 Docker Hub 映像檔

點一下圖可以全螢幕放大。

```mermaid
sequenceDiagram
  participant C as 用戶端
  participant H as Harbor（dockerhub 專案）
  participant N as Nexus（dockerhub-proxy）
  participant D as Docker Hub
  C->>H: pull harbor.example.internal/dockerhub/library/alpine:3.21
  alt Harbor 已快取
    H-->>C: 直接回傳
  else 尚未快取
    H->>N: 以唯讀帳號 harbor-pull 取得
    alt Nexus 已快取
      N-->>H: 回傳
    else
      N->>D: 以 Docker Hub 帳號與 token 取得
      D-->>N: 回傳並快取（90 天未使用才清除）
      N-->>H: 回傳
    end
    H-->>C: 回傳並快取（14 天未拉取才清除），自動以 Trivy 掃描
  end
```

**兩層快取的好處**：

- Docker Hub 帳號只存在 Nexus，Harbor 和用戶端都碰不到。
- Docker Hub 的拉取次數限制只由 Nexus 承擔。
- 外網中斷（Nexus 連不上 Docker Hub）時，Nexus 已快取的映像檔仍可經 Harbor 拉取。這一點已經實測。

:::caution Harbor 到 Nexus 斷線時
Harbor 只會從本機快取提供**有 tag** 的映像檔。podman 以 GET 拉取時，Harbor 不會替快取的映像檔加 tag，所以 Harbor 與 Nexus 之間斷線時，podman 用戶端用 tag 拉取會失敗。實務上，Nexus 與 Harbor 應放在同一個機房內。
:::

## 磁碟用量與清理

| 層 | 刪除參照 | 真正釋放磁碟 | 上限 |
|---|---|---|---|
| Harbor `dockerhub` 專案 | 保留政策：每天 03:00，14 天內沒被拉過的映像檔刪除 | GC：每週日 04:00 | 專案配額 30 GiB：超過後用戶端仍拿得到映像檔（由 Harbor 轉送），但 Harbor 不再快取 |
| Nexus | 清除政策：90 天沒被下載的元件刪除 | 每週 compact blob store | blob store soft quota 40 GiB（只發警告） |
| Nexus 日誌 | 保留 30 天 | | 單一容器 log 10 MiB |

## 主要決策與取捨

| 決策 | 選擇 | 取捨 |
|---|---|---|
| Harbor 怎麼離線 | 固定 bridge 名稱為 `harbor0`，在 `DOCKER-USER` 丟棄 harbor0 往外的新連線 | 只封鎖 Harbor 容器，主機本身仍可上網，方便準備 Trivy 資料庫；正式的實體隔離環境需要另一台可上網的準備主機 |
| Trivy 漏洞資料庫 | 準備端以同版本 Trivy 下載，打包後做 sha256 校驗再載入；harbor.yml 設 `skip_update`、`offline_scan` | 資料庫要定期手動更新（見 [Harbor 維運](harbor/operations.md)），沒更新時新漏洞掃不出來 |
| 憑證效期 | 30 天，剩 1/3 時續簽 | 效期短，私鑰外洩時的影響期間也短；代價是更依賴自動續簽，所以驗證涵蓋過期後續簽與還原情境 |
| Nexus 的 TLS | 同一個 Pod 內，nginx 終止 TLS，並由 step sidecar 續簽 | 多一個容器，換來不重啟就換證，Nexus 本身不處理 TLS |
| Docker Hub 入口 | 另設主機名稱 `dockerhub.nexus.example.internal` | Docker 協定要求 `/v2/` 位於網址根目錄，所以不能用路徑區分；代價是憑證多一個 SAN、DNS 多一筆記錄 |
| Harbor 的 GC | 不刪除沒有 tag 的映像檔 | podman 拉取時 Harbor 不會替快取的映像檔加 tag；如果 GC 刪除沒有 tag 的映像檔，會每週把還在使用的快取清光。沒有 tag 的過期快取改由保留政策依拉取時間清除 |
| Nexus 的 secret 加密金鑰 | 第一次啟動前就產生自訂金鑰 | 不設定時，Nexus 會用每套安裝都相同的公開預設金鑰。這把金鑰必須一起備份，否則還原後無法解密 |

## 規模成長時要重新檢視

- **單點故障**：每個服務都只有一台主機。CA 停機的影響最小（憑證還有 10 天以上的緩衝）；Harbor 或 Nexus 停機時，無法拉取映像檔。
- **CA 根金鑰**：目前以 podman secret 存放在 CA 主機。如果規模或稽核要求提高，應改成離線保存或使用 HSM。
- **Trivy 資料庫更新**：目前是手動更新。如果要每天更新，可以讓 Nexus 代理 GHCR 上的 Trivy DB，Harbor 改從 Nexus 取得。
- **映像檔審核**：目前用戶端可以隨拉隨用。正式環境若需要審核，建議另設一般專案，只同步通過審核的映像檔。
