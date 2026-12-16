---
slug: /
title: 開始之前
sidebar_position: 1
---

# 內部平台建置與維運手冊

這份手冊說明如何從零建置三個互相依賴的內部服務，並讓它們長期自動運作：

| 服務 | 主機 | 用途 |
|---|---|---|
| **Step CA** | `ca.example.internal`（10.0.0.3） | 內部憑證機構，簽發並自動續簽所有服務的 TLS 憑證 |
| **Harbor** | `harbor.example.internal`（10.0.0.71） | image 倉庫，不能連外網；以離線資料庫做 Trivy 弱點掃描與 SBOM |
| **Nexus Repository** | `nexus.example.internal`（10.0.0.72） | 唯一可以上網的主機；存放檔案，並替 Harbor 代理 Docker Hub |

:::note 範例值
主機名稱、IP 與帳號都是範例值。照著做時，請換成你環境的值。
:::

## 這份手冊怎麼來的

每一章的指令，都是實機驗證時錄影執行的同一份指令檔，不是事後整理。每個指令檔在全新主機上從頭跑過，再用一組驗證腳本確認結果，例如憑證到期前會自動續簽、Harbor 確實無法直接上網、快取在上游中斷時仍可使用。完整清單見[驗證項目一覽](verification.md)。

## 閱讀順序

1. [架構](architecture.md)：三台主機的角色、信任鏈、資料流與設計取捨。
2. [建置 SOP](sop.md)：建置順序、誰負責什麼、例外狀況怎麼處理。
3. 依序建置：[Step CA](stepca/overview.md) → [Harbor](harbor/overview.md) → [Nexus](nexus/overview.md)。Harbor 的 proxy cache（第 9 章）要等 Nexus 第 10 章完成後再做。
4. 上線前後對照[檢查清單](checklists.md)。

## 最快看到成果

三個服務都建好後，用戶端只要把 image 名稱前面加上 Harbor 的 proxy cache 專案，就能經由 Nexus 從 Docker Hub 拉取 image，拉進來的 image 會自動做弱點掃描：

```bash
# 原本：docker.io/library/alpine:3.21
podman pull harbor.example.internal/dockerhub/library/alpine:3.21
```
