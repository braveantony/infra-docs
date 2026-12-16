---
title: 架構
sidebar_position: 2
---

# 架構

## 需求

**功能需求**

- 內部服務都使用內部 CA 簽發的憑證，到期前自動續簽，續簽時不需要人工介入，也不中斷連線。
- Harbor 必須在**不能上網**的網路中運作，仍要能做弱點掃描（Trivy）並產生 SBOM；漏洞資料庫經 Nexus 自動更新。
- Harbor 的使用者要能取得 Docker Hub 的 image，但 Harbor 本身不能直接連外網。
- Nexus 提供檔案倉庫（raw），並作為 Docker Hub 的代理。

**非功能需求**

- 開機自動啟動。container 以非 root 執行、唯讀根檔案系統、移除所有 capabilities。
- 機敏資料（密碼、私鑰、token）不出現在畫面、指令歷史、設定檔內文或環境變數。
- 磁碟用量有上限，舊資料定期清理。
- 每一個建置步驟都可以重現，並留有執行紀錄。

**限制**

- Step CA 與 Nexus 以 rootless Podman 執行，每個服務使用專屬帳號，透過 Quadlet 由 systemd 管理。
- Harbor 使用官方 offline installer，以 Docker 執行。

## 元件與連線

三台主機之間有三條各自獨立的連線：憑證自動續簽、經 Nexus 拉取 Docker Hub image、Trivy 漏洞資料庫更新。下面每條一張圖，圖下方說明流程與名詞。點一下圖可以全螢幕放大，再點一下或按 Esc 關閉。

### 憑證自動續簽

```mermaid
flowchart TB
  subgraph H["Harbor 主機"]
    timer["systemd timer"] --> renew1["step ca renew"]
    renew1 --> reload1["nginx reload"]
  end
  subgraph N["Nexus 主機"]
    sidecar["step sidecar"] --> reload2["nginx reload"]
  end
  renew1 -- "mTLS" --> ca["Step CA"]
  sidecar -- "mTLS" --> ca
```

**名詞**

- **Step CA**：內部的憑證中心，負責簽發 HTTPS 憑證。
- **mTLS**：雙方都出示憑證的加密連線。續簽時用舊憑證證明身分，不需要密碼。
- **systemd timer**：Linux 內建的排程器，類似定時鬧鐘。
- **sidecar**：和主程式放在同一個 Pod、負責輔助工作的 container。
- **nginx reload**：讓 nginx 載入新憑證，連線不中斷。

**流程**

1. Harbor 主機的 systemd timer 每 5 分鐘檢查一次憑證；效期剩不到 1/3 時，執行 `step ca renew` 向 Step CA 換新憑證。
2. 換證後把新憑證交給 Harbor 的 nginx，再執行 nginx reload。
3. Nexus 主機改用 step sidecar：它一直在背景執行，時間到就向 Step CA 換證，再通知 nginx reload。

### Harbor 的對外連線限制

Harbor 所在的 container 網路被防火牆限制：只能連到 Nexus 的 443 埠，其他對外連線一律擋掉。下面兩條連線都經過這個例外。

### 經 Nexus 拉取 Docker Hub image

```mermaid
flowchart LR
  subgraph H["Harbor"]
    harbor["專案<br/>類型：Proxy Cache"]
  end
  subgraph N["Nexus"]
    rule{"Routing Rule"} -- "在白名單" --> nexus["儲存庫<br/>類型：Proxy"]
  end
  client["Client"] -- "pull" --> harbor
  harbor -- "pull" --> rule
  rule -- "不在白名單" --> deny["拒絕"]
  nexus -- "pull" --> hub[("Docker Hub")]
```

**名詞**

- **專案**：Harbor 存放 image 的單位。預設是一般專案，放使用者自己推送的 image。
- **Proxy Cache**：Harbor 專案的另一種類型，建立專案時要特別開啟。這種專案不放自己推送的 image，而是代替使用者去外部 registry 拉取，並留一份副本。
- **儲存庫**：Nexus 存放檔案的單位，建立時要選類型：Hosted（放自己上傳的檔案）、Proxy、Group（合併多個儲存庫）。
- **Proxy**：Nexus 儲存庫的類型之一，作用和 Proxy Cache 相同：代替別人去外部下載，並留一份副本。
- **Routing Rule**：Nexus 官方功能，用規則決定哪些下載要求可以通過。這裡設成白名單，只有管理員列出的 image 可以下載。
- **registry**：存放 container image 的伺服器，例如 Docker Hub。

**流程**

1. Client 向 Harbor 拉取 image，例如 `harbor.example.internal/dockerhub/library/alpine:3.21`。
2. Harbor 每次都先向 Nexus 確認這個 image，就算自己已有副本也一樣。
3. Nexus 用 Routing Rule 比對白名單。不在白名單就拒絕，Client 會看到 `not found`；Harbor 已有的副本也不會提供。
4. 在白名單內：Nexus 有副本就直接回傳，沒有就用 Docker Hub 帳號向 Docker Hub 下載。
5. image 原路回傳。Nexus 與 Harbor 各留一份副本，下次不必再向外下載。

### Trivy 漏洞資料庫更新

```mermaid
flowchart LR
  subgraph H["Harbor"]
    trivy["Trivy"]
  end
  subgraph N["Nexus"]
    nexus["儲存庫<br/>類型：Proxy"]
  end
  trivy -- "下載漏洞資料庫" --> nexus
  nexus -- "下載" --> ghcr[("GitHub Container Registry")]
```

**名詞**

- **Trivy**：Harbor 內建的弱點掃描工具，掃描時要對照漏洞資料庫。
- **漏洞資料庫**：已知漏洞的清單，Trivy 官方每天更新，放在 GitHub Container Registry。

**流程**

1. Harbor 每次掃描前，Trivy 先檢查漏洞資料庫是否過期；沒過期就直接掃描。
2. 過期時，向 Nexus 下載新版。這個 Proxy 類型的儲存庫開放不用帳號即可讀取，只能讀它，不能讀 Nexus 的其他內容。
3. Nexus 沒有新版時，向 GitHub Container Registry 下載並留一份副本。

### 各主機的對外開放與連出

| 主機 | 對外開放 | 可以主動連線到 |
|---|---|---|
| Step CA | 9000 | 無 |
| Harbor 主機 | 443；9090（metrics，只限內網） | Harbor container 網路：只能連 Nexus 的 443。主機本身：Step CA（續簽憑證） |
| Nexus | 443（兩個站台：`nexus.` 與 `dockerhub.nexus.`） | Docker Hub、GitHub Container Registry、Step CA |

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

## 資料流：Harbor 經由 Nexus 拉取 Docker Hub image

點一下圖可以全螢幕放大。

```mermaid
sequenceDiagram
  participant C as Client
  participant H as Harbor（Proxy Cache 專案）
  participant N as Nexus（Proxy 儲存庫）
  participant D as Docker Hub
  C->>H: pull image
  H->>N: 確認 image（每次都問）
  alt 不在白名單
    N-->>H: 拒絕
    H-->>C: not found
  else 在白名單
    opt Nexus 沒有副本
      N->>D: pull
      D-->>N: 回傳，Nexus 留副本
    end
    N-->>H: 回傳
    H-->>C: 回傳，Harbor 留副本並掃描弱點
  end
```

**流程**

1. Client 向 Harbor 拉取 image。
2. Harbor 每次都先向 Nexus 確認，Nexus 用白名單判斷。
3. 不在白名單：Nexus 拒絕，Client 看到 `not found`。
4. 在白名單：Nexus 沒有副本時向 Docker Hub 下載。image 原路回傳，Nexus 與 Harbor 各留一份副本，Harbor 已有副本就直接用。Harbor 同時用 Trivy 掃描弱點。
5. 副本不會無限增加：Nexus 刪除 90 天沒人下載的，Harbor 刪除 14 天沒人拉取的。

**兩層快取的好處**：

- Docker Hub 帳號只存在 Nexus，Harbor 和用戶端都碰不到。
- Docker Hub 的拉取次數限制只由 Nexus 承擔。
- 外網中斷（Nexus 連不上 Docker Hub）時，Nexus 已快取的 image 仍可經 Harbor 拉取。這一點已經實測。

:::caution Harbor 到 Nexus 斷線時
Harbor 只會從本機快取提供**有 tag** 的 image。podman 以 GET 拉取時，Harbor 不會替快取的 image 加 tag，所以 Harbor 與 Nexus 之間斷線時，podman 用戶端用 tag 拉取會失敗。實務上，Nexus 與 Harbor 應放在同一個機房內。
:::

## 磁碟用量與清理

| 層 | 刪除參照 | 真正釋放磁碟 | 上限 |
|---|---|---|---|
| Harbor `dockerhub` 專案 | 保留政策：每天 03:00，14 天內沒被拉過的 image 刪除 | GC：每週日 04:00 | 專案配額 30 GiB：超過後用戶端仍拿得到 image（由 Harbor 轉送），但 Harbor 不再快取 |
| Nexus | 清除政策：90 天沒被下載的元件刪除 | 每週 compact blob store | blob store soft quota 40 GiB（只發警告） |
| Nexus 日誌 | 保留 30 天 | | 單一 container log 10 MiB |

## 主要決策與取捨

| 決策 | 選擇 | 取捨 |
|---|---|---|
| Harbor 怎麼離線 | 固定 bridge 名稱為 `harbor0`，在 `DOCKER-USER` 丟棄 harbor0 往外的新連線 | 只封鎖 Harbor container，主機本身仍可上網，方便準備 Trivy 資料庫；正式的實體隔離環境需要另一台可上網的準備主機 |
| Trivy 漏洞資料庫 | 準備端以同版本 Trivy 下載，打包後做 sha256 校驗再載入；harbor.yml 設 `skip_update`、`offline_scan` | 資料庫要定期手動更新（見 [Harbor 維運](harbor/operations.md)），沒更新時新漏洞掃不出來 |
| 憑證效期 | 30 天，剩 1/3 時續簽 | 效期短，私鑰外洩時的影響期間也短；代價是更依賴自動續簽，所以驗證涵蓋過期後續簽與還原情境 |
| Nexus 的 TLS | 同一個 Pod 內，nginx 終止 TLS，並由 step sidecar 續簽 | 多一個 container，換來不重啟就換證，Nexus 本身不處理 TLS |
| Docker Hub 入口 | 另設主機名稱 `dockerhub.nexus.example.internal` | Docker 協定要求 `/v2/` 位於網址根目錄，所以不能用路徑區分；代價是憑證多一個 SAN、DNS 多一筆記錄 |
| Harbor 的 GC | 不刪除沒有 tag 的 image | podman 拉取時 Harbor 不會替快取的 image 加 tag；如果 GC 刪除沒有 tag 的 image，會每週把還在使用的快取清光。沒有 tag 的過期快取改由保留政策依拉取時間清除 |
| Nexus 的 secret 加密金鑰 | 第一次啟動前就產生自訂金鑰 | 不設定時，Nexus 會用每套安裝都相同的公開預設金鑰。這把金鑰必須一起備份，否則還原後無法解密 |

## 規模成長時要重新檢視

- **單點故障**：每個服務都只有一台主機。CA 停機的影響最小（憑證還有 10 天以上的緩衝）；Harbor 或 Nexus 停機時，無法拉取 image。
- **CA 根金鑰**：目前以 podman secret 存放在 CA 主機。如果規模或稽核要求提高，應改成離線保存或使用 HSM。
- **Trivy 資料庫更新**：目前是手動更新。如果要每天更新，可以讓 Nexus 代理 GHCR 上的 Trivy DB，Harbor 改從 Nexus 取得。
- **image 審核**：目前用戶端可以隨拉隨用。正式環境若需要審核，建議另設一般專案，只同步通過審核的 image。
