---
title: 關於 latest 與更新時間
sidebar_position: 98
---

# 關於 latest 與更新時間

向 Harbor 拉取 `latest`，拿到的不一定是 Docker Hub 上最新的版本，**最多可能晚 24 小時**。這一頁說明為什麼會這樣，以及什麼時候該改用固定版本。

趕著要新版時，照 [Nexus 維運](../nexus/operations.md#立即取得-docker-hub-的新版)的步驟做，不用等 24 小時。

## 拉取時誰會去問誰

Harbor 自己不能上網，要透過 Nexus 才問得到 Docker Hub。Nexus 問過一次之後，會把答案記住 24 小時（Nexus 的設定 Maximum metadata age）：

```mermaid
flowchart LR
  client["Client<br/>podman pull"] --> harbor["Harbor<br/>專案類型：Proxy Cache"]
  subgraph N["Nexus"]
    ask{"上次問 Docker Hub<br/>是多久以前"}
    fresh["24 小時內<br/>用記住的答案"]
    old["超過 24 小時<br/>重新上網問"]
  end
  harbor --> ask
  ask --> fresh
  ask --> old --> hub[("Docker Hub")]
```

**名詞**

- **tag**：image 名稱後面的版本標籤，例如 `alpine:3.21` 的 `3.21`。`latest` 也是一個 tag。
- **Proxy Cache**：Harbor 專案的一種類型，代替使用者去外部拉取 image，並留一份副本。

**流程**

1. Client 執行 `podman pull`，向 Harbor 要 image。
2. Harbor 每次都會問 Nexus「這個 tag 現在是哪一版」，就算自己已有副本也一樣。
3. Nexus 看上次問 Docker Hub 是多久以前：
   - 24 小時內：直接用記住的答案，不上網。
   - 超過 24 小時，或從來沒問過：上網問 Docker Hub，再把新答案記住。
4. 版本沒變就用現有的副本，有新版才重新下載。

只有在有人拉取時，Nexus 才會去問。時間到了但沒有人拉取，Nexus 不會自己去找新版。

## 上游換版後，什麼時候拿得到

假設 Docker Hub 上的 `app:latest` 在中午換成 v2：

- **09:00** 有人拉取，Nexus 上網問，記住「現在是 v1」。
- **12:00** Docker Hub 換成 v2。Nexus 不知道這件事。
- **15:00** 再拉一次，Nexus 用記住的答案，拿到的還是 **v1**。
- **隔天 09:00 以後** 再拉一次，答案過期，Nexus 重新上網問，拿到 **v2**。

24 小時從 Nexus 上次問 Docker Hub 開始算，不是從換版開始算。所以很久沒人拉的 image，下一次拉取就會拿到最新版；常常有人拉的，才會遇到舊答案。

## latest 沒有特別待遇

很多人以為 `latest` 代表「一定是最新版」。其實它只是一個普通的 tag，由發布者決定指到哪一版。Harbor 和 Nexus 對 `latest` 和 `3.21` 的處理方式完全相同，都是 24 小時內用記住的答案。

## 本機已有 image 時，不會去問 Harbor

`podman run` 和 `docker run` 發現本機已經有這個 image，就直接拿來用，連 Harbor 都不會問。所以更新要分兩步：先 `podman pull`，再重新執行 container。

## 自己推送的 image 不受影響

放在 Harbor 一般專案裡的 image，是團隊自己推送的。Harbor 不會拿它和 Docker Hub 比對，就算 Docker Hub 上有同名的 image 也一樣。

## 為什麼不每次都上網問

讓 Nexus 每次都上網，就能永遠拿到最新版，但有兩個代價：

- **次數限制**：Docker Hub 限制拉取次數，所有人的次數都算在 Nexus 的帳號上。
- **速度**：實測上網問一次要 1 到 3 秒，用記住的答案只要 0.01 秒左右。

用固定版本時，晚 24 小時知道換版通常沒有影響，所以本手冊選擇 24 小時。

## 我們的建議

- **平常用固定版本**，例如 `alpine:3.21`。看名稱就知道是哪一版，要升級時自己改版本號，不會在不知情時換版。
- **一定要用 `latest` 時**，要能接受最多晚 24 小時，而且執行前先重新 `podman pull`。
- **趕著要新版時**，例如修補安全漏洞，照 [Nexus 維運](../nexus/operations.md#立即取得-docker-hub-的新版)的步驟，讓 Nexus 下次拉取時重新問 Docker Hub。

固定版本也可能被發布者重新發布，內容和之前不同。實際例子見〈[關於白名單與 digest](../nexus/about-allowlist-digest.md#可以把-digest-也鎖死嗎)〉。

## 怎麼證實的

這一頁的說法都實際測過：在正式環境錄下 Nexus 送往外網的封包，並在隔離的測試環境自己換版。做法、Nexus 上的設定、執行結果和沒有測到的部分，見〈[latest 更新時間的驗證過程](../nexus/verify-latest.md)〉。
