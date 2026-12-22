---
slug: /
title: 平台總覽
sidebar_position: 1
---

# 內部平台建置與維運手冊

公司裡的機器需要從 Docker Hub 拉 container image，但我們不希望每台機器都直接連外網，也不希望任何 image 都能被拉進來。這套平台解決的就是這件事：

- **大家只向內部的 Harbor 拉 image。** Harbor 自己不能上網，由 Nexus 代替它向 Docker Hub 下載。
- **只拉得到管理員允許的 image。** Nexus 用白名單擋掉其他 image。
- **拉進來的 image 會自動做弱點掃描。**
- **HTTPS 憑證不用人工更換。** 內部的憑證機構 Step CA 會在憑證到期前自動續簽。

對使用者來說，差別只在 image 名稱前面多了 Harbor 的位址：

```bash
# 原本：docker.io/library/alpine:3.21
podman pull harbor.example.internal/dockerhub/library/alpine:3.21
```

## 你想做什麼

- **第一次建置整套平台**：從[建置 SOP](sop.md)開始，它會告訴你先做哪個服務、每一步做完的樣子。
- **先了解整體怎麼運作**：看[架構](architecture.md)，有連線圖和設計取捨。
- **在自己的機器上拉 image**：看 Harbor [第 11 章](harbor/11-client-pull.md)。
- **想多允許一個 Docker Hub image**：看 [Nexus 維運](nexus/operations.md)的「Docker Hub 白名單」。
- **日常維運**：[Step CA](stepca/operations.md)、[Harbor](harbor/operations.md)、[Nexus](nexus/operations.md)。
- **出問題了**：依症狀查 [Step CA](stepca/troubleshooting.md)、[Harbor](harbor/troubleshooting.md)、[Nexus](nexus/troubleshooting.md) 的疑難排解。
- **想知道拉 `latest` 會不會拿到最新版**：看〈[關於 latest 與更新時間](harbor/about-latest.md)〉。
- **想知道為什麼白名單擋不住某些拉取**：看〈[關於白名單與 digest](nexus/about-allowlist-digest.md)〉。

## 三個服務

- **[Step CA](stepca/overview.md)**：內部的憑證機構，替其他兩個服務簽發 HTTPS 憑證。
- **[Harbor](harbor/overview.md)**：內部的 image 倉庫，大家都向它拉 image。
- **[Nexus Repository](nexus/overview.md)**：唯一能上網的主機，替 Harbor 向 Docker Hub 下載，並負責白名單。

本手冊的主機名稱與 IP 都是範例值，照著做時請換成你環境的值。每一章的指令都在實機上執行並錄影驗證過，見[驗證項目一覽](verification.md)。
