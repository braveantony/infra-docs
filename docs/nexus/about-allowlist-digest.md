---
title: 關於白名單與 digest
sidebar_position: 98
---

# 關於白名單與 digest

Docker Hub 白名單對 `redhat/ubi10` 只允許 10.3 這一個 tag，照 tag 拉取 `10.2`、`latest` 都會被擋；但只要先查出 10.2 的 digest，改用 digest 拉取，就拉得到。這一頁說明為什麼會這樣、為什麼本手冊接受這個限制，以及需要嚴格鎖定版本時該怎麼想。

白名單的設定步驟在[第 12 章](./12-allowlist.md)；上述行為的實際驗證在[第 13 章](./13-allowlist-client.md)驗證項目第 20、21、25、26 項。

## 一個 image 版本其實是好幾個檔案

我們平常說「拉取 `redhat/ubi10:10.3`」，好像它是一個檔案。實際上 Docker Hub 上的 10.3 是一棵樹（圖中的 digest 是 2026-12-16 的內容）：

```mermaid
flowchart LR
  subgraph DH["Docker Hub　redhat/ubi10"]
    tag["tag<br/>10.3"] --> idx["image index<br/>sha256:0edef6e6…"]
    idx --> amd["amd64 的 manifest<br/>sha256:0c3502bc…"]
    idx --> arm["arm64 的 manifest<br/>sha256:a8f673e2…"]
    idx --> other["s390x、ppc64le 的 manifest"]
    amd --> cfg["config blob<br/>sha256:0a3962d4…"]
    amd --> layer["layer blob<br/>sha256:c3a51ec1…"]
  end
```

**名詞**

- **digest**：用檔案內容算出的 sha256 雜湊值，當作檔案的名字。內容差一個位元，digest 就完全不同。
- **tag**：好記的別名，例如 `10.3`，指向某一份 image index 的 digest。發布者可以把 tag 改指到新的內容。
- **image index**：多平台清單，列出每種 CPU 平台各有一份 manifest。
- **manifest**：單一平台的清單，列出這個平台的 image 由哪些 blob 組成。
- **blob**：實際的資料檔；config blob 是設定，layer blob 是檔案系統內容。

**流程**

1. tag `10.3` 指向 image index。
2. image index 列出各平台 manifest 的 digest。
3. 每個 manifest 再列出 config 與 layer 的 digest。

關鍵在於：整棵樹裡只有最上面那一層有 tag，其餘每個檔案都只用 digest 稱呼。

## 白名單只看得到網址

client 拉取時，會沿著這棵樹由上往下，一個檔案送一個請求。Nexus 的 Routing Rule 夾在中間，判斷方式很單純：拿請求的網址路徑去比對規則，符合就放行，不符合就回 403。它不會打開檔案，也不會去查某個 digest 屬於哪個 tag。

```mermaid
sequenceDiagram
  participant C as Client（podman）
  participant H as Harbor
  participant N as Nexus（Routing Rule）
  C->>H: pull redhat/ubi10:10.3
  H->>N: ① manifests/10.3
  Note over N: 網址有 10.3，可以判斷 tag
  H->>N: ② manifests/sha256:0c3502bc…
  Note over N: 網址只剩 sha256，看不出 tag
  H->>N: ③④ blobs/sha256:…
  Note over N: 網址只剩 sha256，看不出 tag
  H-->>C: 10.3 的 image
```

**名詞**

- **Routing Rule**：Nexus 的白名單功能，用正規表示式比對請求網址。
- **403**：Nexus 拒絕請求的狀態碼，client 看到的是 `not found`。

**流程**

1. 第一個請求用 tag 要 image index，網址裡有 `10.3`，規則可以只放行 10.3。
2. 之後的請求改用 digest 要 manifest 與 blob，網址裡沒有任何 tag 的資訊。
3. 這些請求如果不放行，連 10.3 都拉不下來，所以規則必須放行「任何 sha256 格式的網址」。

於是 ubi10 的規則只能寫成：

```output
^/v2/redhat/ubi10/manifests/(10\.3|sha256:[0-9a-f]{64})$
^/v2/redhat/ubi10/blobs/sha256:[0-9a-f]{64}$
```

第一條的前半段 `10\.3` 管得住 tag，後半段 `sha256:…` 卻是對所有 digest 一視同仁。

## 為什麼 digest 能繞過

既然規則放行所有 sha256 格式的網址，那麼一開始就不走 tag、直接用 10.2 的 digest 拉取，每一個請求在 Nexus 眼中都和拉 10.3 的第 ② 步長得一樣：

```mermaid
sequenceDiagram
  participant C as Client（podman）
  participant H as Harbor
  participant N as Nexus（Routing Rule）
  C->>H: pull redhat/ubi10:10.2
  H->>N: manifests/10.2
  Note over N: 不是 10.3 也不是 sha256，拒絕
  H-->>C: not found
  C->>H: pull redhat/ubi10@sha256:65201965…
  H->>N: manifests/sha256:65201965… 以及之後的請求
  Note over N: 全是 sha256 格式，全部放行
  H-->>C: 10.2 的 image
```

**名詞**

- **`@sha256:…`**：拉取時用 digest 指定內容，取代 tag。
- **Docker Hub 的公開 API**：不用登入就能查到公開 image 每個 tag 的 digest。

**流程**

1. 用 tag 要 10.2：網址 `manifests/10.2` 不符合規則，被擋。
2. 先從公開 API 查出 10.2 的 digest，再用 digest 拉取。
3. 所有請求都是 sha256 格式，全部符合規則；會被擋的 `manifests/10.2` 從頭到尾沒有出現。

Nexus 的請求紀錄證實了這一點（2026-12-16 台灣時間 10:03 用 tag，11:48 用 digest；存證 `nexus/evidence/20261216T131044Z/v14-digest-bypass-requests-a2.txt`）：

```output
HEAD /v2/redhat/ubi10/manifests/10.2 403
GET /v2/redhat/ubi10/manifests/sha256:65201965dbdf33aecf3796ba454684be29083708fadb6335507b86a56d2df06c 200
GET /v2/redhat/ubi10/manifests/sha256:81a6f722bcbc18e2c11ade1effddf8cf44042eb5bc4e21b981a88106ad471192 200
GET /v2/redhat/ubi10/blobs/sha256:d4b8663e3275812dd512b7f9536aca4a41d58567c6ea93a9ba86e362e0bc7532 200
GET /v2/redhat/ubi10/blobs/sha256:5bae8acd68bd202103786138072a2ea031f40eb5b0fa68a6926d302e1de82daa 200
```

## 可以把 digest 也鎖死嗎

可以，但代價不划算。把規則裡的 `sha256:[0-9a-f]{64}` 換成 10.3 那棵樹上每一個檔案的 digest，10.2 就進不來了。問題是 tag 會被重新指向：發布者重新發布同一個版本號時，整棵樹的 digest 全部改變。

這不是假設。Red Hat 在 2026-12-17 20:24（台灣時間）重新發布了 `ubi10:10.3`：

- 2026-12-16 的錄影裡，10.3 的 image index 是 `sha256:0edef6e6…`（存證 `ui-shots/evidence/20261216T063807Z/nexus-13-run-a2.txt`）。
- 2026-12-21 的錄影裡，同一個 tag 已經變成 `sha256:9eb2c13b…`（存證 `ui-shots/evidence/20261221T021347Z/nexus-13-run.txt`）。

如果 12 月 16 日就把 digest 寫死在白名單裡，從 17 日晚上起，照 tag 拉 10.3 會要到新的 digest，被白名單擋下，10.3 自己也拉不下來，必須有人發現並手動更新規則。白名單原本是為了降低管理負擔，這樣做反而把負擔加回來，而且故障會在發布者更新時突然出現。

## 本手冊的取捨

我們的看法是：**白名單管得住「哪些 image」，管不住「哪個版本」。**

- 以 image 為單位的規則（例如 alpine、busybox 整個允許）沒有這個問題，因為本來就不限制版本。
- 以 tag 為單位的規則（ubi10 只允許 10.3）擋得住照 tag 拉取的一般使用與誤用，擋不住刻意先查 digest 的人。它是一道防呆，不是安全邊界。
- 真的需要鎖定版本時，應該換一種機制，而不是加強這條規則：改用 Harbor 一般專案，由管理員把確定要用的 image 複製進去，client 只能拉到專案裡實際存在的內容。這時「能拉什麼」由專案內容決定，而不是由網址的格式決定。

這也是為什麼[第 13 章](./13-allowlist-client.md)把驗證項目第 26 項列為「已知限制」而不是失敗：它描述的是白名單這種機制本身的邊界。
