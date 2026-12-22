---
title: latest 更新時間的驗證過程
sidebar_position: 97
---

# latest 更新時間的驗證過程

這一頁記錄〈[關於 latest 與更新時間](../harbor/about-latest.md)〉的每個說法是怎麼測出來的，包含 Nexus 上的設定、量測方法、執行結果，以及沒有測到的部分。

證實的結論：

- 決定 tag 多久重新確認的，是 Nexus 的 **Maximum metadata age**，目前是 1440 分鐘，也就是 24 小時。
- 24 小時內重複拉取，Nexus 不會上網，`latest` 也一樣。
- 上游換版後，要等時間到了再拉一次，才拿得到新版。
- 按 Invalidate cache 後，下一次拉取就會重新問 Docker Hub。

下面的執行結果都直接取自錄影。`PASS` 開頭的行，是腳本自動核對後判定通過。

## Nexus 上的設定

位置在 Nexus 管理介面：Repository → Repositories → `dockerhub-proxy`，往下捲到 Proxy 區塊。建立時的完整步驟在[第 10 章](./10-docker-proxy.md)第 3 步。

![dockerhub-proxy 的 Proxy 區塊](./img/nexus-10-3-d-proxy.png)

*畫面：dockerhub-proxy 的 Proxy 區塊，取自第 10 章的建立過程*

和更新時間有關的設定：

- **Maximum metadata age：1440**（步驟15）。單位是分鐘。Nexus 對「`latest` 現在是哪一版」的答案，最多記住這麼久。
- **Maximum component age：1440**（步驟14）。名稱很像，但實測不影響 tag 多久重新確認，見驗證一。
- **Remote storage**：`https://registry-1.docker.io`（步驟11）。Nexus 上網問的就是這裡，也就是 Docker Hub。

2026-12-22 從正式環境讀回的設定值：

```json
{
  "name": "dockerhub-proxy",
  "type": "proxy",
  "remoteUrl": "https://registry-1.docker.io",
  "contentMaxAge": 1440,
  "metadataMaxAge": 1440,
  "negativeCache": {
    "enabled": true,
    "timeToLive": 1440
  },
  "routingRule": "dockerhub-allowlist"
}
```

- `metadataMaxAge`：就是 Maximum metadata age。
- `contentMaxAge`：就是 Maximum component age。
- `negativeCache`：查無結果時，要不要記住「沒有這個東西」，以及記住幾分鐘。
- `routingRule`：套用的白名單，見[第 12 章](./12-allowlist.md)。

## 驗證一：哪一個設定決定 tag 多久更新

**為什麼要測**：兩個設定都是 1440，從正式環境看不出是哪一個在作用。

**怎麼測**：另外開一個測試用 Nexus，版本和正式環境相同，再架一個假的 Docker Hub，由我們決定什麼時候換版。在 Nexus 建立兩個 proxy，只差在這兩個設定：

- `component-1min`：Maximum component age 是 1 分鐘，Maximum metadata age 是 1440 分鐘。
- `metadata-1min`：Maximum component age 是 1440 分鐘，Maximum metadata age 是 1 分鐘。

接著問兩個 proxy「`app:latest` 現在是哪一版」，問法和 Harbor 相同。上游從 v1 換成 v2，過 1 分鐘再問一次。

**執行結果**

```output
11:24:53 上游發布 app:latest 內容 v1
{"name":"metadata-1min","component":1440,"metadata":1,"notFound":1440}
{"name":"component-1min","component":1,"metadata":1440,"notFound":1440}
11:25:17 component 1 分鐘的回答 v1，metadata 1 分鐘的回答 v1
PASS: both proxies answer v1
11:25:18 上游發布 app:latest 內容 v2
11:25:18 component 1 分鐘的回答 v1，metadata 1 分鐘的回答 v1
PASS: within 1 minute both proxies still answer v1
11:25:19 上游發布 app:new 內容 v1
app:new 發布前 404 404，發布後 200 200
PASS: a newly published tag is available immediately
距離第一次詢問 66 秒
11:26:23 component 1 分鐘的回答 v1，metadata 1 分鐘的回答 v2
PASS: Maximum metadata age decides when a tag is checked again, Maximum component age does not
```

**怎麼判斷**：過了 1 分鐘，只有 `metadata-1min` 回答 v2，所以有作用的是 Maximum metadata age。

同時測了另一個情況：`app:new` 還沒發布時先問一次，得到 404（查無此 tag）；發布後馬上再問，就查得到。所以上游剛發布的新 tag 不用等 24 小時。

## 驗證二：正式環境 24 小時內會不會上網

**怎麼測**：不改任何設定。在 Nexus 主機錄下所有送往外網的封包，再從 client 拉取 image，看 Nexus 有沒有連到 Docker Hub。

錄封包的指令：

```bash
sudo timeout 120 tcpdump -i any -nn -l -tt -A \
  'tcp dst port 443 and not dst net 10.0.0.0/8 and not dst net 127.0.0.0/8'
```

- `timeout 120`：錄 120 秒後自動停止。
- `-i any`：錄所有網路介面。
- `-nn`：IP 與連接埠都顯示數字，不換成名稱。
- `-l`：每錄到一行就立刻輸出。
- `-tt`：時間以秒數表示，方便和拉取的時間比對。
- `-A`：顯示封包內容。HTTPS 連線一開始會寫出要連的主機名稱，從這裡認出 Docker Hub。
- 引號內是條件：只錄連往 443 埠的封包，排除內部網路和本機。

Harbor 有沒有問 Nexus，則看 Nexus 收到的請求紀錄，每一筆都有花費的毫秒數：

```bash
podman exec nexus-nexus tail -n 300 /nexus-data/log/request.log
```

**測試順序**

1. 讓 Nexus 主動連一次 Docker Hub，確認量測工具抓得到。
2. 15 秒內不拉任何 image，當作對照。
3. 拉取三個「沒有可用答案」的 tag：`ubi10:10.3` 上次有人問是 1467 分鐘前，另外兩個從來沒問過。
4. 馬上把這三個再拉一次，並加上 `alpine:latest` 和 `busybox:latest`。

**執行結果：對照組與沒有可用答案的 tag**

開頭五個 tag 後面的數字，是上次有人問 Nexus 到現在幾分鐘，`never` 代表從來沒問過。

```output
  registry-1.docker.io  3 個封包
PASS: the packet capture sees connections to Docker Hub
redhat/ubi10:10.3 1467
library/alpine:3.17 never
library/busybox:1.34.1 never
library/alpine:latest 4
library/busybox:latest 1
PASS: 3 tags have no valid answer in Nexus, latest has one
連到 Docker Hub：0 台主機
PASS: no pull, no connection to Docker Hub
--- redhat/ubi10:10.3
  已拉取 redhat/ubi10:10.3
  10:50:22 Harbor 問 redhat/ubi10:10.3 Nexus 花了 3215 毫秒回答 200
  Nexus 連到 Docker Hub：3 台主機
  auth.docker.io  6 個封包
  production.cloudfront.docker.com  3 個封包
  registry-1.docker.io  15 個封包
--- library/alpine:3.17
  已拉取 library/alpine:3.17
  10:50:31 Harbor 問 library/alpine:3.17 Nexus 花了 2084 毫秒回答 200
  Nexus 連到 Docker Hub：3 台主機
  auth.docker.io  4 個封包
  production.cloudfront.docker.com  2 個封包
  registry-1.docker.io  12 個封包
--- library/busybox:1.34.1
  已拉取 library/busybox:1.34.1
  10:50:37 Harbor 問 library/busybox:1.34.1 Nexus 花了 2296 毫秒回答 200
  Nexus 連到 Docker Hub：3 台主機
  auth.docker.io  4 個封包
  production.cloudfront.docker.com  2 個封包
  registry-1.docker.io  12 個封包
PASS: no valid answer: Nexus went online for all 3 tags
```

**執行結果：24 小時內再拉一次**

```output
--- redhat/ubi10:10.3
  已拉取 redhat/ubi10:10.3
  10:50:45 Harbor 問 redhat/ubi10:10.3 Nexus 花了 11 毫秒回答 200
  Nexus 連到 Docker Hub：0 台主機
--- library/alpine:3.17
  已拉取 library/alpine:3.17
  10:50:48 Harbor 問 library/alpine:3.17 Nexus 花了 10 毫秒回答 200
  Nexus 連到 Docker Hub：0 台主機
--- library/busybox:1.34.1
  已拉取 library/busybox:1.34.1
  10:50:51 Harbor 問 library/busybox:1.34.1 Nexus 花了 10 毫秒回答 200
  Nexus 連到 Docker Hub：0 台主機
--- library/alpine:latest
  已拉取 library/alpine:latest
  10:50:53 Harbor 問 library/alpine:latest Nexus 花了 9 毫秒回答 200
  Nexus 連到 Docker Hub：0 台主機
--- library/busybox:latest
  已拉取 library/busybox:latest
  10:50:56 Harbor 問 library/busybox:latest Nexus 花了 10 毫秒回答 200
  Nexus 連到 Docker Hub：0 台主機
PASS: within 1440 minutes: Harbor asked every time, Nexus never went online, latest included
```

**怎麼判斷**：第一次拉取都連到 Docker Hub，花 2 到 3 秒。24 小時內再拉，Harbor 照樣每次問 Nexus，但 Nexus 約 10 毫秒就回答，連到 Docker Hub 的主機是 0 台。

## 驗證三：上游換版後什麼時候拿得到

**為什麼要另外測**：Docker Hub 什麼時候換版，我們無法控制。所以架一套完整的測試環境，自己決定什麼時候換版。

```mermaid
flowchart LR
  client["Client<br/>docker pull"]
  subgraph H["測試用 Harbor"]
    p1["專案 proxy1min<br/>類型：Proxy Cache"]
    p2["專案 proxy1440min<br/>類型：Proxy Cache"]
  end
  subgraph N["測試用 Nexus"]
    n1["儲存庫 hub-1min<br/>記住 1 分鐘"]
    n2["儲存庫 hub-1440min<br/>記住 1440 分鐘"]
  end
  hub[("假的<br/>Docker Hub")]
  client --> p1 --> n1 --> hub
  client --> p2 --> n2 --> hub
```

**名詞**

- **假的 Docker Hub**：用官方的 `registry:3` image 架設，只有一個 `app:latest`，內容是一個寫著版本的檔案。
- **hub-1min**：測試組。兩個時間設定都縮短成 1 分鐘，不用真的等 24 小時。
- **hub-1440min**：對照組。設定和正式環境一樣是 1440 分鐘。

**流程**

1. 上游發布 v1，從兩個專案各拉一次。
2. 上游換成 v2，馬上再各拉一次。
3. 等超過 1 分鐘，再各拉一次。
4. 在 `hub-1440min` 執行 Invalidate cache，再拉一次。
5. 推送自己的 image 到一般專案 `library`，名稱和上游一樣，再拉一次。

全部只開在測試主機本機，和正式環境分開，測完就移除。

**執行結果**

```output
10:56:34 已發布 127.0.0.1:15000/app:latest v1
10:56:36 從 Harbor 專案 proxy1min 拉取 latest，拿到：v1
10:56:39 從 Harbor 專案 proxy1440min 拉取 latest，拿到：v1
上游被問了 2 次
PASS: first pull asks upstream and gets v1
10:56:39 已發布 127.0.0.1:15000/app:latest v2
上游現在的 latest：v2
10:56:42 從 Harbor 專案 proxy1min 拉取 latest，拿到：v1
10:56:44 從 Harbor 專案 proxy1440min 拉取 latest，拿到：v1
Harbor 問 Nexus 2 次，Nexus 問上游 0 次，距離第一次拉取 10 秒
PASS: upstream already has v2, but within the time limit Harbor still serves v1
10:57:44 距離第一次拉取 70 秒，這段時間上游被問了 0 次
PASS: without a pull, Nexus never checks upstream by itself
docker run 拿到：v1，Harbor 問 Nexus 0 次
PASS: docker run reuses the local image without asking
10:57:49 從 Harbor 專案 proxy1min 拉取 latest，拿到：v2
10:57:52 從 Harbor 專案 proxy1440min 拉取 latest，拿到：v1
1 分鐘的專案問上游 2 次；1440 分鐘的專案問上游 0 次
PASS: expired project gets v2, the 1440-minute project still serves v1
invalidate cache: HTTP 204
10:57:54 從 Harbor 專案 proxy1440min 拉取 latest，拿到：v2
問上游 2 次
PASS: after Invalidate cache the next pull gets v2 immediately
10:57:58 從 Harbor 專案 library 拉取 latest，拿到：own
Harbor 問 Nexus 0 次，問上游 0 次
PASS: images in a normal project are never compared with upstream
```

**怎麼判斷**

- 換版後 1 分鐘內，兩個專案都拿到舊的 v1，Nexus 問上游 0 次。
- 等待的 1 分鐘內沒有人拉取，上游也被問 0 次，代表 Nexus 不會自己去找新版。
- 超過 1 分鐘，1 分鐘的專案拿到 v2；1440 分鐘的專案還是 v1。兩者只差在時間設定。
- Invalidate cache 之後，1440 分鐘的專案不用等，馬上拿到 v2。
- 一般專案拿到的是自己推送的內容（`own`），完全沒有問上游。

## 驗證四：在正式環境按 Invalidate cache

**怎麼測**：照[維運頁的步驟](./operations.md#立即取得-docker-hub-的新版)在網頁上實際點選，比較按之前和按之後拉取 `alpine:latest`，Nexus 有沒有上網。量測方法和驗證二相同。

**執行結果**

```output
  已拉取 alpine:latest
  11:14:53 Harbor 問 library/alpine:latest Nexus 花了 11 毫秒回答 200
  Nexus 沒有連 Docker Hub
PASS: before Invalidate cache, Nexus answers from memory
done: 步驟3：按 Invalidate cache
PASS: Invalidate cache clicked in the web UI
  已拉取 alpine:latest
  11:15:41 Harbor 問 library/alpine:latest Nexus 花了 1179 毫秒回答 200
  auth.docker.io  2 個封包
  registry-1.docker.io  5 個封包
PASS: after Invalidate cache, Nexus asks Docker Hub again
  podman run 已執行 alpine 3.25.1
  Harbor 沒有問 Nexus
  Nexus 沒有連 Docker Hub
PASS: podman run reuses the local image without asking Harbor
```

**怎麼判斷**：按之前 11 毫秒就回答，沒有上網。按之後花了 1179 毫秒，重新連到 Docker Hub。最後執行 `podman run` 時，Harbor 沒有問 Nexus。Harbor 只要收到拉取就會問 Nexus，所以這代表 `podman run` 直接用了本機的 image。

## 沒有驗證到的部分

- **沒有在正式環境實際等到 Docker Hub 換版**。「最多晚 24 小時」是合併兩件事得到的：正式環境超過 1440 分鐘才上網，以及測試環境時間一到就拿到新版。
- **正式環境只測了兩種時間點**：幾分鐘內重複拉取，以及超過 1440 分鐘。中間的時間點，例如第 23 小時，沒有逐一測。
- **測試環境用 1 分鐘代替 1440 分鐘**。程式版本相同，只有時間設定不同。

## 失敗過的嘗試

驗證二做了三次才成功，前兩次都是量測方法有錯，不是 Nexus 的行為不同：

- **第一次**：用 Nexus 的 `outbound-request.log` 計算上網次數，但它沒有記下每一個對外請求，看起來像是從來沒上網。改成直接錄封包。
- **第二次**：錄封包時少了 `-nn`，連接埠 443 被顯示成 `https`，程式認不得，永遠數到 0。
- **第三次**：加上 `-nn`，並先確認量測工具抓得到連線，才開始測。

## 存證檔案

錄影和文字紀錄保存在內部的存證 repo，失敗的紀錄也保留：

- 讀回正式設定：`nexus/evidence/20261222T032452Z/v15-max-age-production.txt`
- 驗證一：`nexus/evidence/20261222T032452Z/v16-tag-age-setting.txt`
- 驗證二：`harbor/evidence/20261222T024501Z/v12-latest-upstream-check-a3.txt`
- 驗證三：`harbor/evidence/20261222T024501Z/v13b-latest-lab-update.txt`
- 驗證四：`ui-shots/evidence/20261222T031450Z/nexus-refresh-gui.txt`
