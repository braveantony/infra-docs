---
title: 架構
sidebar_position: 2
---

# 架構

這頁說明三台主機怎麼分工、彼此怎麼連線，以及為什麼這樣設計。實際操作步驟在各元件的建置章節。

## 整體架構

```mermaid
flowchart LR
  subgraph LAN["內部網路"]
    client["Client"] --> harbor["Harbor"] --> nexus["Nexus Repository"]
    harbor -.-> ca["Step CA"]
    nexus -.-> ca
  end
  subgraph NET["網際網路"]
    hub[("Docker Hub")]
    ghcr[("GitHub Container Registry")]
  end
  nexus --> hub
  nexus --> ghcr
```

**名詞**

- **Client**：要使用 image 的機器，例如開發機或執行 container 的伺服器。
- **Harbor**：內部的 image 倉庫。Client 只向它拉 image。
- **Nexus Repository**：唯一可以連上網際網路的主機，替 Harbor 向外下載。
- **Step CA**：內部的憑證機構，簽發各服務的 HTTPS 憑證。
- **GitHub Container Registry**：Trivy 官方存放漏洞資料庫的地方。

**流程**

1. Client 向 Harbor 拉取 image。
2. Harbor 沒有的東西，一律向 Nexus 要，包括 Docker Hub 的 image 和 Trivy 漏洞資料庫。
3. Nexus 再向網際網路下載，並留一份副本。
4. Harbor 與 Nexus 的 HTTPS 憑證都由 Step CA 簽發，到期前自動向 Step CA 續簽（圖中的虛線）。

## 為什麼這樣設計

**Harbor 不能上網。** Harbor 存放所有人要用的 image，是最重要的一台。它的 container 被防火牆限制，只能連到 Nexus，就算被入侵也無法直接對外連線。

**由 Nexus 統一對外。** 向外下載的工作集中在 Nexus 一台，好處是：

- Docker Hub 帳號只存在 Nexus，Harbor 和 Client 都碰不到。
- Docker Hub 的拉取次數限制只由 Nexus 承擔。
- 在 Nexus 設白名單，就能決定哪些 image 可以進來。
- 外網中斷時，Nexus 已下載過的 image 仍然拉得到（已實測）。

**憑證效期短、自動續簽。** 憑證效期只有 30 天，私鑰外洩時能被利用的時間短。代價是一定要自動續簽，所以驗證時也測了憑證過期後再續簽的情況。

**每個服務都照同樣的安全原則執行：**

- 開機自動啟動。
- Step CA 與 Nexus 以 rootless Podman 執行，每個服務有專屬帳號，由 systemd 管理。Harbor 使用官方安裝程式，以 Docker 執行。
- container 不以 root 執行、根目錄唯讀、移除所有額外權限（capabilities）。
- 密碼、私鑰、token 不出現在畫面、指令歷史、設定檔內文或環境變數。
- 磁碟用量有上限，舊資料定期清理。

## 三條連線

三台主機之間有三條各自獨立的連線。下面每條一張圖。點一下圖可以全螢幕放大，再點一下或按 Esc 關閉。

### 經 Nexus 拉取 Docker Hub image

```mermaid
flowchart LR
  client["Client"]
  subgraph H["Harbor"]
    harbor["專案<br/>類型：Proxy Cache"]
  end
  subgraph N["Nexus"]
    rule{"Routing Rule<br/>比對白名單"}
    deny["不在白名單<br/>拒絕"]
    pass["在白名單<br/>放行"]
    nexus["儲存庫<br/>類型：Proxy"]
  end
  hub[("Docker Hub")]
  client --> harbor --> rule
  rule --> deny
  rule --> pass --> nexus --> hub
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
4. 在白名單內：Nexus 有副本就直接回傳，沒有就用 Docker Hub 帳號向 Docker Hub 下載。Docker Hub 換版時，最多晚 24 小時才拿得到，見〈[關於 latest 與更新時間](harbor/about-latest.md)〉。
5. image 原路回傳。Nexus 與 Harbor 各留一份副本，Harbor 同時用 Trivy 掃描弱點。
6. 副本不會無限增加：Nexus 刪除 90 天沒人下載的，Harbor 刪除 14 天沒人拉取的。

白名單只比對網址，用 digest 拉取時有例外，見〈[關於白名單與 digest](nexus/about-allowlist-digest.md)〉。

:::caution Harbor 到 Nexus 斷線時
Harbor 只會從本機快取提供**有 tag** 的 image。podman 拉取時，Harbor 不會替快取的 image 加 tag，所以 Harbor 與 Nexus 之間斷線時，podman 用 tag 拉取會失敗。實務上，Nexus 與 Harbor 應放在同一個機房內。
:::

### Trivy 漏洞資料庫更新

```mermaid
flowchart LR
  subgraph H["Harbor"]
    trivy["Trivy"]
  end
  subgraph N["Nexus"]
    nexus["儲存庫<br/>類型：Proxy"]
  end
  ghcr[("GitHub Container Registry")]
  trivy --> nexus --> ghcr
```

**名詞**

- **Trivy**：Harbor 內建的弱點掃描工具，掃描時要對照漏洞資料庫。
- **漏洞資料庫**：已知漏洞的清單，Trivy 官方每天更新，放在 GitHub Container Registry。

**流程**

1. 安裝 Harbor 時，先手動放入一份離線的漏洞資料庫（Harbor 第 6 章），讓 Harbor 一裝好就能掃描。
2. 之後每次掃描前，Trivy 先檢查資料庫是否過期；沒過期就直接掃描。
3. 過期時，向 Nexus 下載新版（Harbor 第 12 章）。這個儲存庫不用帳號即可讀取，但只能讀它，不能讀 Nexus 的其他內容。
4. Nexus 沒有新版時，向 GitHub Container Registry 下載並留一份副本。

### 憑證自動續簽

```mermaid
flowchart TB
  subgraph H["Harbor 主機"]
    timer["systemd timer"] --> renew1["step ca renew"] --> reload1["nginx reload"]
  end
  subgraph N["Nexus 主機"]
    sidecar["step sidecar"] --> reload2["nginx reload"]
  end
  ca["Step CA"]
  renew1 --> ca
  sidecar --> ca
```

**名詞**

- **mTLS**：雙方都出示憑證的加密連線。續簽時用舊憑證證明身分，不需要密碼。
- **systemd timer**：Linux 內建的排程器，類似定時鬧鐘。
- **sidecar**：和主程式放在同一個 Pod、負責輔助工作的 container。
- **nginx reload**：讓 nginx 載入新憑證，連線不中斷。

**流程**

1. Harbor 主機的 systemd timer 每 5 分鐘檢查一次憑證；效期剩不到 1/3 時，執行 `step ca renew`，以 mTLS 向 Step CA 換新憑證。
2. 換證後把新憑證交給 Harbor 的 nginx，再執行 nginx reload。
3. Nexus 主機改用 step sidecar：它一直在背景執行，時間到就以 mTLS 向 Step CA 換證，再通知 nginx reload。

## 信任鏈與憑證

```text
Example Internal CA Root CA（10 年，私鑰只在 CA 主機）
 └ Example Internal CA Intermediate CA（10 年）
    ├ harbor.example.internal                                    30 天
    └ nexus.example.internal、dockerhub.nexus.example.internal   30 天
```

- 每台主機用 **Root CA 指紋**取得並信任 Root CA（`step ca bootstrap`），不是從網路上隨便下載一份。
- 第一次簽發用一次性 token；之後都用**現有憑證做 mTLS 續簽**，不需要密碼。
- 效期剩下約 1/3（約 10 天）時就會續簽，所以 CA 停機幾天也不會讓服務中斷。

兩台主機換證的方式不同：

- **Harbor**：systemd timer 觸發續簽。hook 把新憑證複製到 Harbor 的 nginx 掛載目錄，再執行 `nginx -s reload`。
- **Nexus**：Pod 內的 step sidecar（`--daemon`）自己續簽，再對 nginx 送 SIGHUP。兩者在同一個 Pod，共用行程空間。
- 兩者換證時都不會中斷連線。

:::warning Harbor 的一個常見誤解
`harbor.yml` 裡的憑證路徑是**主機路徑**，只有在 `prepare` 或 `install.sh` 時讀取一次，並複製到 `/var/lib/harbor/secret/cert/`。直接更新那個路徑的檔案，Harbor 不會使用新憑證，必須由 hook 複製過去並 reload nginx。詳見 [Harbor 第 8 章](harbor/08-auto-renew.md)。
:::

## 設計取捨

### Harbor 只封鎖 container，不封鎖主機

- **做法**：固定 Harbor 的 Docker 網路名稱為 `harbor0`，在防火牆的 `DOCKER-USER` 鏈丟棄 harbor0 往外的新連線，只放行 Nexus 的 443。
- **代價**：Harbor 主機本身仍可上網，方便準備離線資料。正式的實體隔離環境，需要另一台可上網的準備主機。

### Docker Hub 入口另設主機名稱

- **做法**：Nexus 的 Docker Hub 入口用 `dockerhub.nexus.example.internal`，不和 Nexus 網頁共用網址。
- **原因**：Docker 協定要求 `/v2/` 位於網址根目錄，不能用路徑區分。
- **代價**：憑證多一個名稱，DNS 多一筆記錄。

### Nexus 的 TLS 由同一個 Pod 內的 nginx 處理

- **做法**：nginx 負責 HTTPS，step sidecar 負責續簽，Nexus 本身不處理憑證。
- **代價**：多一個 container，換來不重啟就能換證。

### Harbor 的 GC 不刪除沒有 tag 的 image

- **原因**：podman 拉取時，Harbor 不會替快取的 image 加 tag。如果 GC 刪除沒有 tag 的 image，會每週把還在使用的快取清光。
- **做法**：沒有 tag 的過期快取，改由保留政策依拉取時間清除。

### Nexus 第一次啟動前就產生自訂加密金鑰

- **原因**：不設定時，Nexus 會用每套安裝都相同的公開預設金鑰，來加密存在資料庫裡的密碼，例如 Docker Hub 帳號的密碼。
- **代價**：這把金鑰必須和資料一起備份，否則還原後無法解密。

## 規格速查

### 各主機的對外開放與連出

| 主機 | 對外開放 | 可以主動連線到 |
|---|---|---|
| Step CA | 9000 | 無 |
| Harbor 主機 | 443；9090（metrics，只限內網） | Harbor container：只能連 Nexus 的 443。主機本身：Step CA（續簽憑證） |
| Nexus | 443（兩個站台：`nexus.` 與 `dockerhub.nexus.`） | Docker Hub、GitHub Container Registry、Step CA |

### 磁碟用量與清理

| 位置 | 清除參照 | 真正釋放磁碟 | 上限 |
|---|---|---|---|
| Harbor `dockerhub` 專案 | 保留政策：每天 03:00，刪除 14 天內沒被拉過的 image | GC：每週日 04:00 | 30 GiB。超過後 Client 仍拿得到 image（由 Harbor 轉送），但 Harbor 不再快取 |
| Nexus | 清除政策：刪除 90 天沒被下載的元件 | 每週 compact blob store | 40 GiB，超過只發警告 |
| Nexus 日誌 | 保留 30 天 | | 單一 container log 10 MiB |

## 規模成長時要重新檢視

- **單點故障**：每個服務都只有一台主機。CA 停機的影響最小，憑證還有約 10 天的緩衝；Harbor 或 Nexus 停機時，就無法拉取 image。
- **CA 根金鑰**：目前以 podman secret 存放在 CA 主機。規模或稽核要求提高時，應改成離線保存或使用 HSM。
- **image 審核**：目前 Client 可以隨拉隨用白名單內的 image。正式環境若需要人工審核，建議另設一般專案，只同步通過審核的 image。
