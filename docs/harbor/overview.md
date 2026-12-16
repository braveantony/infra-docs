---
title: "Harbor 總覽"
source_sha256: 807b55c09607
sidebar_position: 0
---

# Harbor 總覽

Harbor 是內部的 image 倉庫，在不能上網的網路中運作，並能離線掃描弱點。用戶端可以透過 Harbor 取得 Docker Hub 的 image。

:::caution 範例值
本頁的主機名稱、IP 都是範例值，請換成你環境的實際值。
:::

## 架構

```mermaid
flowchart LR
  client["Client"] -- "HTTPS" --> nginx
  subgraph H["Harbor 主機"]
    nginx["nginx"] --> harbor["Harbor"]
    trivy["Trivy"]
    timer["systemd timer"]
  end
  harbor -- "Proxy Cache" --> nexus["Nexus"]
  trivy -- "漏洞資料庫" --> nexus
  timer -- "續簽憑證" --> ca["Step CA"]
```

**名詞**

- **nginx**：Harbor 內建的網頁伺服器，負責 HTTPS。
- **Proxy Cache**：Harbor 官方功能，代替使用者去外部 registry 拉取 image 並留一份副本。
- **Trivy**：Harbor 內建的弱點掃描工具。

**流程**

1. Client 經 HTTPS 連到 Harbor，由 nginx 接收後交給 Harbor。
2. 拉取 Docker Hub image 時，Harbor 以 Proxy Cache 向 Nexus 取得。
3. Trivy 掃描 image；漏洞資料庫過期時，向 Nexus 下載新版。
4. systemd timer 定期向 Step CA 續簽 Harbor 的憑證。
5. Harbor 的 container 只能連到 Nexus，其他對外連線都被防火牆擋掉。

| 項目 | 內容 |
|---|---|
| 主機 | 10.0.0.71，RHEL 9.9，SELinux Enforcing |
| 網址 | `https://harbor.example.internal`，只開 443 |
| 版本 | Harbor v2.15.5 offline installer，Trivy 0.76.2 |
| container 引擎 | Docker CE 與 docker compose plugin |
| 開機啟動 | `harbor.service` |
| 憑證 | Step CA 簽發，效期 30 天，剩約 10 天時自動續簽 |
| 續簽工具 | step-cli container，以系統帳號 `step-renewer` 執行 |
| 換證 | nginx 重新載入，不中斷連線 |
| 弱點掃描 | Trivy，資料庫經 Nexus 自動更新，見第 12 章 |
| Docker Hub | 專案 `dockerhub` 經 Nexus 取得，見第 9 章 |
| Metrics | `http://harbor.example.internal:9090/metrics`，只限內網 |

## 網路限制

Harbor container 網路固定使用 bridge `harbor0`。

- 外部連進 Harbor 的 443 與 9090 不受影響。
- Harbor container 往外的新連線一律丟棄，只放行 Nexus 的 443。
- 主機本身仍可上網，用來下載 Trivy 資料庫。

:::warning Docker 發布的埠不受 firewalld zone 管制
實測確認：Docker 發布的埠就算沒在 firewalld 開放，外部仍然連得到。所以第 5 章這樣處理：

- 以 `docker-compose.override.yml` 取消 80 埠。
- 在 `DOCKER-USER` 鏈限制 9090 的來源，並丟棄 Harbor 往外的連線。
- 以 firewalld direct rule 永久保存。
:::

## 檔案位置

| 位置 | 用途 |
|---|---|
| `/opt/harbor` | 安裝程式、`harbor.yml`、`docker-compose.yml` |
| `/opt/harbor/docker-compose.override.yml` | 對外埠與 bridge 名稱 |
| `/var/lib/harbor` | Harbor 資料 |
| `/var/lib/harbor/trivy-adapter/trivy` | Trivy 資料庫 |
| `/var/log/harbor` | Harbor 日誌 |
| `/etc/harbor/pki` | 伺服器憑證與私鑰 |
| `/etc/harbor/secrets` | admin 與資料庫密碼，只有 root 可讀 |
| `/etc/step` | step-cli 設定與 Root CA |
| `/usr/local/sbin/step` | step-cli container 包裝指令 |
| `/usr/local/sbin/harbor-cert-reload` | 換證後的 hook |
| `/etc/systemd/system/harbor.service` | 開機自動啟動 |
| `/etc/systemd/system/cert-renewer@.*` | 自動續簽的 service 與 timer |

## 開始前要準備

1. DNS：`harbor.example.internal` 指向 Harbor 主機，`ca.example.internal` 指向 CA 主機。
2. Step CA 已建置完成。第 9 章另需 Nexus 完成第 10 章，第 12 章另需 Nexus 完成第 11 章。
3. 執行者能以 SSH 金鑰登入 CA 主機，且在 CA 主機上 sudo 不需密碼。
4. 各章以 root 執行，每一章在同一個 shell 依序執行。
5. 第 5 章的防火牆規則寫死網卡名稱 `ens18`，請先以 `ip -br addr` 確認。

:::danger 第 1 章會清除 Podman 資料
第 1 章會刪除 root 與 ops 的所有 Podman container、image 與 volume。
:::
