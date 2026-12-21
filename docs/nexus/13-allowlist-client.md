---
title: "第 13 章 在乾淨的 client 驗證 Docker Hub 白名單"
sidebar_position: 13
---

# 第 13 章　在乾淨的 client 驗證 Docker Hub 白名單

:::tip 驗證結果
結論

- 白名單內的 image 一律拉得到，不論 Harbor、Nexus 有沒有快取
- 白名單外的 image 一律被擋，即使 Harbor 或 Nexus 已經有快取
- 白名單的增減立即生效，不用重啟 Nexus 或 Harbor
- ⚠️ 唯一的漏洞：知道其他版本的 digest，就能繞過「只允許單一 tag」的限制（第 26 項）

以下的「第 N 項」是下方「驗證項目」的編號。

白名單內：不論快取狀態都拉得到

- ✅ Harbor 與 Nexus 都有快取：拉得到（第 4 項）
- ✅ Harbor 與 Nexus 都沒有快取：拉得到（第 6 項）
- ✅ 只有 Harbor 有快取：拉得到（第 8 項）
- ✅ 只有 Nexus 有快取：拉得到（第 10 項）

白名單外：不論快取狀態都被擋，回 not found

- ⛔ Harbor 與 Nexus 都有快取：not found（第 15 項）
- ⛔ Harbor 與 Nexus 都沒有快取：not found（第 11 項）
- ⛔ 只有 Harbor 有快取：not found（第 17 項）
- ⛔ 只有 Nexus 有快取：not found（第 19 項）

其他情境

- ⛔ 沒有登入 Harbor 就拉取 alpine:3.21：Harbor 回 unauthorized（第 1 項）
  - dockerhub 是不公開的 Proxy Cache 專案，必須先用 robot 帳號登入才能拉取
- ✅ 把 nginx、httpd 加進白名單後，馬上拉取 nginx:1.27-alpine 與 httpd:2.4-alpine：都拉得到（第 13 項）
  - 白名單改完立即生效，不用重啟 Nexus 或 Harbor
- ✅ 拉取 redhat/ubi10:10.3：拉得到，也能執行（第 20 項）
  - 白名單對 redhat/ubi10 只允許 10.3 這一個 tag
- ⛔ 拉取同一個 image 的其他 tag redhat/ubi10:latest：not found（第 21 項）
  - latest 不是允許的 tag，所以被擋
- ⛔ 拉取從未加入白名單的 redhat/ubi9:9.9：not found（第 22 項）
- ✅ 拉取 dockerhub/alpine:3.21，路徑少寫 library/：拉得到（第 23 項）
  - Docker Hub 的官方 image 放在 library/ 底下，平常可以省略不寫；白名單兩種寫法都允許
- ⛔ 拉取 alpine 一個不存在的 tag 0.0-nonexistent：not found（第 24 項）
  - alpine 在白名單內，失敗是因為 Docker Hub 上沒有這個 tag
  - 錯誤訊息是 resource not found: ... tag 0.0-nonexistent not found，和被白名單擋下的 repository ... not found 不同
- ✅ 先向 Docker Hub 查出 ubi10:10.3 的 digest，再用 digest 拉取：拉得到（第 25 項）
  - digest 是 image 內容的 sha256 編號；用 digest 拉取，拿到的內容一定和查詢時相同
- ⚠️ 用同樣方法查出 ubi10:10.2 的 digest 再拉取：也拉得到，這是已知限制（第 26 項）
  - 拉取多平台 image 時，client 會再用 digest 取得各平台的內容，所以白名單必須允許所有 digest
  - 白名單只看網址，分不出某個 digest 屬於哪個 tag，所以知道 digest 就能拉到 10.3 以外的版本
  - 照 tag 拉取 10.2 仍然會被擋；需要嚴格限制版本時，改用 Harbor 一般專案，由管理員複製允許的 image
:::

:::info 執行位置
本章混合網頁操作與指令，每一步開頭的「執行位置」標出在哪台主機、用哪個帳號或在瀏覽器操作。網頁步驟的編號對應截圖上的紅框「步驟N」；整章依序實際執行並錄影存證（`ui-shots/nexus-13-run.sh`），指令與本頁相同。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

:::note 執行結果
每個指令步驟下方的「執行結果」是錄影存證 `ui-shots/evidence/20261221T021347Z/nexus-13-run.txt` 的原文，只列輸出、不重複指令；網頁步驟的結果看截圖。
:::

## 前置作業

### 1. 建立全新的帳號 pulltest，當作乾淨的 client


📍 **執行位置**：client（10.0.0.4），有 sudo 權限的管理帳號


```bash
sudo useradd -m -s /bin/bash pulltest
sudo loginctl enable-linger pulltest
sudo install -d -m 700 -o pulltest -g pulltest /home/pulltest/.ssh
sudo install -m 600 -o pulltest -g pulltest ~/.ssh/authorized_keys /home/pulltest/.ssh/
```

- 新帳號沒有信任過 Root CA、沒有登入過 Harbor、沒有任何 image，等同一台全新的 client
- `enable-linger`：讓 pulltest 有自己的 systemd user session，rootless podman 才能正常運作
- `authorized_keys`：複製管理帳號的 SSH 公鑰，讓管理員可以在第 3 步把 robot 密碼送到 pulltest
- 之後標示「帳號 pulltest」的步驟，都以 pulltest 登入 client 後執行

**執行結果**：指令沒有輸出，全部成功結束。

### 2. 從 Harbor 下載 Root CA，核對指紋後設為信任


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
FP=83:55:0A:D9:82:32:21:5A:7E:60:21:29:3B:6B:C2:C8:EF:5C:38:C5:C7:AC:39:27:B1:ED:2C:BF:71:DC:FE:B0
mkdir -p -m 700 ~/harbor-client
curl -sSk https://harbor.example.internal/api/v2.0/systeminfo/getcert -o ~/harbor-client/root_ca.crt
openssl x509 -in ~/harbor-client/root_ca.crt -noout -fingerprint -sha256 | grep "=$FP$"
install -D -m 0644 ~/harbor-client/root_ca.crt ~/.config/containers/certs.d/harbor.example.internal/ca.crt
```

- 與 Harbor 手冊第 11 章第 2 步相同
- `grep "=$FP$"`：印出相符的指紋；沒有印出任何東西就是指紋不符，不要執行下一行

**執行結果**

```output
sha256 Fingerprint=83:55:0A:D9:82:32:21:5A:7E:60:21:29:3B:6B:C2:C8:EF:5C:38:C5:C7:AC:39:27:B1:ED:2C:BF:71:DC:FE:B0
```

### 3. 把 robot 密碼交給 client


📍 **執行位置**：Harbor 主機（10.0.0.71），有 sudo 權限的管理帳號


```bash
sudo cat /etc/harbor/secrets/robot-client-pull | ssh pulltest@10.0.0.4 'umask 077; cat > ~/harbor-client/robot-client-pull'
```

- 與 Harbor 手冊第 10 章第 6 步相同：密碼經 SSH 管線送到 client，存成只有 pulltest 可讀的檔案，不出現在畫面

**執行結果**：指令沒有輸出，全部成功結束。

### 4. 以唯讀的 robot 帳號登入 Harbor


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman login --password-stdin -u 'robot$dockerhub+client-pull' harbor.example.internal < ~/harbor-client/robot-client-pull
```

- 與 Harbor 手冊第 11 章第 3 步相同

**執行結果**

```output
Login Succeeded!
```

### 5. 以 admin 登入 Harbor 網頁


📍 **執行位置**：管理員電腦的瀏覽器


用瀏覽器開啟 `https://harbor.example.internal`。之後要在 Harbor 網頁確認或刪除快取時，都在這個分頁操作。

1. Username 輸入 <u><strong>admin</strong></u>
2. Password 輸入 admin 密碼（Harbor 手冊第 5 章產生，存在 /etc/harbor/secrets/admin-password）
3. 按 LOG IN

![以 admin 登入 Harbor](./img/nexus-13-1.5-a-login.png)

*畫面：以 admin 登入 Harbor*

### 6. 以 admin 登入 Nexus 網頁


📍 **執行位置**：管理員電腦的瀏覽器


另開一個分頁開啟 `https://nexus.example.internal`。之後要在 Nexus 網頁確認或刪除快取、修改白名單時，都在這個分頁操作。

1. 按右上角 Log In
2. Username 輸入 <u><strong>admin</strong></u>
3. Password 輸入 admin 密碼（第 7 章設定）
4. 按 Log in
5. 按右上角 Switch to Classic UI
6. 按 Use Classic UI

![首頁開放匿名瀏覽，從右上角登入](./img/nexus-13-1.6-a-home.png)

*畫面：首頁開放匿名瀏覽，從右上角登入*

![以 admin 登入 Nexus](./img/nexus-13-1.6-b-login.png)

*畫面：以 admin 登入 Nexus*

![切換到 Classic UI](./img/nexus-13-1.6-c-classic.png)

*畫面：切換到 Classic UI*

![確認使用 Classic UI](./img/nexus-13-1.6-d-classic.png)

*畫面：確認使用 Classic UI*

## 驗證項目

### 1. 沒有登入就拉取：Harbor 拒絕


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman logout harbor.example.internal
podman pull harbor.example.internal/dockerhub/library/alpine:3.21 2>&1 | grep unauthorized
podman login --password-stdin -u 'robot$dockerhub+client-pull' harbor.example.internal < ~/harbor-client/robot-client-pull
```

- `podman logout`：先登出前置作業第 4 步的登入
- `2>&1 | grep unauthorized`：只顯示錯誤訊息中含 unauthorized 的那一行
- Proxy Cache 專案不是公開的，沒有登入不能拉取
- `podman login`：確認被拒後再登入回來，後面各項都需要登入

**執行結果**

```output
Removed login credentials for harbor.example.internal
Error: initializing source docker://harbor.example.internal/dockerhub/library/alpine:3.21: reading manifest 3.21 in harbor.example.internal/dockerhub/library/alpine: unauthorized: unauthorized to access repository: dockerhub/library/alpine, action: pull: unauthorized to access repository: dockerhub/library/alpine, action: pull
Login Succeeded!
```

### 2. 拉取白名單內的 alpine:3.21，讓 Harbor 與 Nexus 都留下快取


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/library/alpine:3.21
```

- 這一項只是準備第 4 項的情境

**執行結果**

```output
Trying to pull harbor.example.internal/dockerhub/library/alpine:3.21...
Getting image source signatures
Copying blob sha256:871d48e9bf6b789a439a4a19c1e152009924d818e60f7c51e498573223cd7cda
Copying config sha256:e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Writing manifest to image destination
e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
```

### 3. 確認 Harbor 與 Nexus 都有 alpine 的快取


📍 **執行位置**：管理員電腦的瀏覽器


Harbor 在 client 拉取完成後才在背景寫入快取，列表還沒出現時，等幾秒再按重新整理。

1. Harbor 分頁：左側選單點 Projects
2. 專案列表點 dockerhub
3. Repositories 列表有 dockerhub/library/alpine
4. Nexus 分頁：左側選單點 Browse
5. 點 dockerhub-proxy
6. 展開 v2 底下的 library，裡面有 alpine

![Harbor：開啟專案 dockerhub](./img/nexus-13-2.3-a-harbor.png)

*畫面：Harbor：開啟專案 dockerhub*

![Harbor 有 alpine 的快取](./img/nexus-13-2.3-b-harbor-list.png)

*畫面：Harbor 有 alpine 的快取*

![Nexus：瀏覽 dockerhub-proxy](./img/nexus-13-2.3-c-nexus.png)

*畫面：Nexus：瀏覽 dockerhub-proxy*

![Nexus 有 alpine 的快取](./img/nexus-13-2.3-d-nexus-tree.png)

*畫面：Nexus 有 alpine 的快取*

### 4. 白名單內、Harbor 與 Nexus 都有快取：拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman rmi harbor.example.internal/dockerhub/library/alpine:3.21
podman pull harbor.example.internal/dockerhub/library/alpine:3.21
```

- `podman rmi`：先刪除 client 上的 image，確保這次真的經 Harbor 拉取

**執行結果**

```output
Untagged: harbor.example.internal/dockerhub/library/alpine:3.21
Deleted: e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Trying to pull harbor.example.internal/dockerhub/library/alpine:3.21...
Getting image source signatures
Copying blob sha256:871d48e9bf6b789a439a4a19c1e152009924d818e60f7c51e498573223cd7cda
Copying config sha256:e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Writing manifest to image destination
e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
```

### 5. 刪除 Harbor 與 Nexus 上 alpine 的快取


📍 **執行位置**：管理員電腦的瀏覽器

1. Harbor 分頁：左側選單點 Projects
2. 專案列表點 dockerhub
3. 勾選 dockerhub/library/alpine
4. 按 DELETE
5. 確認視窗按 DELETE
6. Nexus 分頁：左側選單點 Browse
7. 點 dockerhub-proxy
8. 展開 v2 底下的 library，點 alpine
9. 按 Delete folder
10. 確認視窗按 Yes
11. 等幾秒後按上方的重新整理圖示，library 底下已經沒有 alpine

- 刪除的是快取，下次有人拉取時會再從 Docker Hub 取得


- Nexus 把 image 層放在共用的 v2/blobs；刪除 alpine 資料夾是刪除 alpine 的 manifest，Nexus 下次會再向 Docker Hub 取得


![Harbor：開啟專案 dockerhub](./img/nexus-13-2.5-a-harbor.png)

*畫面：Harbor：開啟專案 dockerhub*

![勾選 Harbor 上的 dockerhub/library/alpine](./img/nexus-13-2.5-b-harbor-select.png)

*畫面：勾選 Harbor 上的 dockerhub/library/alpine*

![確認刪除 dockerhub/library/alpine](./img/nexus-13-2.5-b-harbor-confirm.png)

*畫面：確認刪除 dockerhub/library/alpine*

![Nexus：瀏覽 dockerhub-proxy](./img/nexus-13-2.5-c-nexus.png)

*畫面：Nexus：瀏覽 dockerhub-proxy*

![選取 Nexus 上的 v2/library/alpine](./img/nexus-13-2.5-d-nexus-folder.png)

*畫面：選取 Nexus 上的 v2/library/alpine*

![確認刪除 v2/library/alpine](./img/nexus-13-2.5-d-nexus-confirm.png)

*畫面：確認刪除 v2/library/alpine*

![Nexus 已沒有 alpine 的快取](./img/nexus-13-2.5-d-nexus-gone.png)

*畫面：Nexus 已沒有 alpine 的快取*

### 6. 白名單內、Harbor 與 Nexus 都沒有快取：拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman rmi harbor.example.internal/dockerhub/library/alpine:3.21
podman pull harbor.example.internal/dockerhub/library/alpine:3.21
```

- Nexus 向 Docker Hub 下載，Harbor 再向 Nexus 下載，之後兩邊又都有快取

**執行結果**

```output
Untagged: harbor.example.internal/dockerhub/library/alpine:3.21
Deleted: e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Trying to pull harbor.example.internal/dockerhub/library/alpine:3.21...
Getting image source signatures
Copying blob sha256:871d48e9bf6b789a439a4a19c1e152009924d818e60f7c51e498573223cd7cda
Copying config sha256:e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Writing manifest to image destination
e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
```

### 7. 只刪除 Nexus 上 alpine 的快取，留下 Harbor 的


📍 **執行位置**：管理員電腦的瀏覽器

1. Harbor 分頁：左側選單點 Projects
2. 專案列表點 dockerhub
3. Repositories 列表有 dockerhub/library/alpine
4. Nexus 分頁：左側選單點 Browse
5. 點 dockerhub-proxy
6. 展開 v2 底下的 library，點 alpine
7. 按 Delete folder
8. 確認視窗按 Yes
9. 等幾秒後按上方的重新整理圖示，library 底下已經沒有 alpine

![Harbor：開啟專案 dockerhub](./img/nexus-13-2.7-a-harbor.png)

*畫面：Harbor：開啟專案 dockerhub*

![Harbor 有 alpine 的快取](./img/nexus-13-2.7-b-harbor-list.png)

*畫面：Harbor 有 alpine 的快取*

![Nexus：瀏覽 dockerhub-proxy](./img/nexus-13-2.7-c-nexus.png)

*畫面：Nexus：瀏覽 dockerhub-proxy*

![選取 Nexus 上的 v2/library/alpine](./img/nexus-13-2.7-d-nexus-folder.png)

*畫面：選取 Nexus 上的 v2/library/alpine*

![確認刪除 v2/library/alpine](./img/nexus-13-2.7-d-nexus-confirm.png)

*畫面：確認刪除 v2/library/alpine*

![Nexus 已沒有 alpine 的快取](./img/nexus-13-2.7-d-nexus-gone.png)

*畫面：Nexus 已沒有 alpine 的快取*

### 8. 白名單內、只有 Harbor 有快取：拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman rmi harbor.example.internal/dockerhub/library/alpine:3.21
podman pull harbor.example.internal/dockerhub/library/alpine:3.21
```

- Harbor 每次都先向 Nexus 確認 manifest，Nexus 沒有快取時會向 Docker Hub 取得

**執行結果**

```output
Untagged: harbor.example.internal/dockerhub/library/alpine:3.21
Deleted: e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Trying to pull harbor.example.internal/dockerhub/library/alpine:3.21...
Getting image source signatures
Copying blob sha256:871d48e9bf6b789a439a4a19c1e152009924d818e60f7c51e498573223cd7cda
Copying config sha256:e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Writing manifest to image destination
e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
```

### 9. 只刪除 Harbor 上 alpine 的快取，留下 Nexus 的


📍 **執行位置**：管理員電腦的瀏覽器

1. Nexus 分頁：左側選單點 Browse
2. 點 dockerhub-proxy
3. 展開 v2 底下的 library，裡面有 alpine
4. Harbor 分頁：左側選單點 Projects
5. 專案列表點 dockerhub
6. 勾選 dockerhub/library/alpine
7. 按 DELETE
8. 確認視窗按 DELETE

![Nexus：瀏覽 dockerhub-proxy](./img/nexus-13-2.9-a-nexus.png)

*畫面：Nexus：瀏覽 dockerhub-proxy*

![Nexus 有 alpine 的快取](./img/nexus-13-2.9-b-nexus-tree.png)

*畫面：Nexus 有 alpine 的快取*

![Harbor：開啟專案 dockerhub](./img/nexus-13-2.9-c-harbor.png)

*畫面：Harbor：開啟專案 dockerhub*

![勾選 Harbor 上的 dockerhub/library/alpine](./img/nexus-13-2.9-d-harbor-select.png)

*畫面：勾選 Harbor 上的 dockerhub/library/alpine*

![確認刪除 dockerhub/library/alpine](./img/nexus-13-2.9-d-harbor-confirm.png)

*畫面：確認刪除 dockerhub/library/alpine*

### 10. 白名單內、只有 Nexus 有快取：拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman rmi harbor.example.internal/dockerhub/library/alpine:3.21
podman pull harbor.example.internal/dockerhub/library/alpine:3.21
```

**執行結果**

```output
Untagged: harbor.example.internal/dockerhub/library/alpine:3.21
Deleted: e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Trying to pull harbor.example.internal/dockerhub/library/alpine:3.21...
Getting image source signatures
Copying blob sha256:871d48e9bf6b789a439a4a19c1e152009924d818e60f7c51e498573223cd7cda
Copying config sha256:e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Writing manifest to image destination
e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
```

### 11. 白名單外、Harbor 與 Nexus 都沒有快取：not found


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/library/redis:7.4-alpine 2>&1 | grep "not found"
```

- redis 從未加入白名單，Nexus 從來沒有下載過，兩邊都不會有快取
- Harbor 顯示 not found，是因為 Nexus 依白名單拒絕下載

**執行結果**

```output
time="2026-12-21T02:18:42Z" level=warning msg="Failed, retrying in 1s ... (1/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/redis:7.4-alpine: reading manifest 7.4-alpine in harbor.example.internal/dockerhub/library/redis: unknown: repository dockerhub/library/redis not found"
time="2026-12-21T02:18:43Z" level=warning msg="Failed, retrying in 1s ... (2/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/redis:7.4-alpine: reading manifest 7.4-alpine in harbor.example.internal/dockerhub/library/redis: unknown: repository dockerhub/library/redis not found"
time="2026-12-21T02:18:44Z" level=warning msg="Failed, retrying in 1s ... (3/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/redis:7.4-alpine: reading manifest 7.4-alpine in harbor.example.internal/dockerhub/library/redis: unknown: repository dockerhub/library/redis not found"
Error: initializing source docker://harbor.example.internal/dockerhub/library/redis:7.4-alpine: reading manifest 7.4-alpine in harbor.example.internal/dockerhub/library/redis: unknown: repository dockerhub/library/redis not found
```

### 12. 暫時把 nginx 與 httpd 加入白名單


📍 **執行位置**：管理員電腦的瀏覽器


第 12–19 項用這兩個 image 準備白名單外的各種快取情境，第 14 項會移出白名單。

1. Nexus 分頁：按左側選單的齒輪圖示（Settings）
2. 左側選單 Repository 底下點 Routing Rules
3. 點 dockerhub-allowlist
4. 按 Add Another Matcher，新欄位輸入 <u><strong>&#94;&#47;v2&#47;library&#47;&#40;nginx&#124;httpd&#41;&#47;&#46;&#42;</strong></u>
5. 按 Save

![開啟白名單 dockerhub-allowlist](./img/nexus-13-2.12-a-rule.png)

*畫面：開啟白名單 dockerhub-allowlist*

![進入 Routing Rules](./img/nexus-13-2.12-b-rule-nav.png)

*畫面：進入 Routing Rules*

![加入 Matcher ^/v2/library/(nginx|httpd)/.*](./img/nexus-13-2.12-c-rule-add.png)

*畫面：加入 Matcher ^/v2/library/(nginx|httpd)/.**

### 13. 加入白名單後立即拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/library/nginx:1.27-alpine
podman pull harbor.example.internal/dockerhub/library/httpd:2.4-alpine
```

- 修改白名單不用重啟 Nexus 或 Harbor
- 拉取後 Harbor 與 Nexus 都有 nginx 與 httpd 的快取

**執行結果**

```output
Trying to pull harbor.example.internal/dockerhub/library/nginx:1.27-alpine...
Getting image source signatures
Copying blob sha256:197eb75867ef4fcecd4724f17b0972ab0489436860a594a9445f8eaff8155053
Copying blob sha256:61ca4f733c802afd9e05a32f0de0361b6d713b8b53292dc15fb093229f648674
Copying blob sha256:f18232174bc91741fdf3da96d85011092101a032a93a388b79e99e69c2d5c870
Copying blob sha256:d7e5070240863957ebb0b5a44a5729963c3462666baa2947d00628cb5f2d5773
Copying blob sha256:b464cfdf2a6319875aeb27359ec549790ce14d8214fcb16ef915e4530e5ed235
Copying blob sha256:81bd8ed7ec6789b0cb7f1b47ee731c522f6dba83201ec73cd6bca1350f582948
Copying blob sha256:34a64644b756511a2e217f0508e11d1a572085d66cd6dc9a555a082ad49a3102
Copying blob sha256:39c2ddfd6010082a4a646e7ca44e95aca9bf3eaebc00f17f7ccc2954004f2a7d
Copying config sha256:6769dc3a703c719c1d2756bda113659be28ae16cf0da58dd5fd823d6b9a050ea
Writing manifest to image destination
6769dc3a703c719c1d2756bda113659be28ae16cf0da58dd5fd823d6b9a050ea
Trying to pull harbor.example.internal/dockerhub/library/httpd:2.4-alpine...
Getting image source signatures
Copying blob sha256:54fd4f7d8081be0e756eef87c14eea2da9cda0780afd6e23460aca3fb6f8a5de
Copying blob sha256:6a2692df188f1334dddc8a5c2f0617c5ff58ce22c6551052e6bf1f87b9601820
Copying blob sha256:4f4fb700ef54461cfa02571ae0db9a0dc1e0cdb5577484a6d75e68dc38e8acc1
Copying blob sha256:977bd1625036eb87c74b52f0be36a2cbf1c5e92d5631235622ea0d6d699f3616
Copying blob sha256:da0a1c98e295b19bf90c5840431e659b00b7b814a34fb0f154b38040131cf2a1
Copying blob sha256:289d28ecbccbcc4ac1eb6f405334d46974177e7aa4c9141dcbf36f65abb34d9a
Copying blob sha256:c16bfa66b48b51130c8fbae9a6113a49a10c291ae60d5843c75749abfa782aba
Copying config sha256:791ee6c4bd0c1845529c8af631c96721b1b77c842025924fde7d0b7bed865bf7
Writing manifest to image destination
791ee6c4bd0c1845529c8af631c96721b1b77c842025924fde7d0b7bed865bf7
```

### 14. 把 nginx 與 httpd 移出白名單


📍 **執行位置**：管理員電腦的瀏覽器

1. Harbor 分頁：左側選單點 Projects
2. 專案列表點 dockerhub
3. Repositories 列表有 dockerhub/library/nginx 與 dockerhub/library/httpd
4. Nexus 分頁：按左側選單的齒輪圖示（Settings）
5. 左側選單 Repository 底下點 Routing Rules
6. 點 dockerhub-allowlist
7. ^/v2/library/(nginx|httpd)/.* 右側按垃圾桶圖示
8. 按 Save

![Harbor：開啟專案 dockerhub](./img/nexus-13-2.14-a-harbor.png)

*畫面：Harbor：開啟專案 dockerhub*

![Harbor 有 nginx、httpd 的快取](./img/nexus-13-2.14-b-harbor-list.png)

*畫面：Harbor 有 nginx、httpd 的快取*

![開啟白名單 dockerhub-allowlist](./img/nexus-13-2.14-c-rule.png)

*畫面：開啟白名單 dockerhub-allowlist*

![進入 Routing Rules](./img/nexus-13-2.14-d-rule-nav.png)

*畫面：進入 Routing Rules*

![移除 Matcher ^/v2/library/(nginx|httpd)/.*](./img/nexus-13-2.14-e-rule-remove.png)

*畫面：移除 Matcher ^/v2/library/(nginx|httpd)/.**

### 15. 移出白名單後立即被擋，即使 Harbor 與 Nexus 都有快取：not found


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman rmi harbor.example.internal/dockerhub/library/nginx:1.27-alpine
podman pull harbor.example.internal/dockerhub/library/nginx:1.27-alpine 2>&1 | grep "not found"
```

- Harbor 拉取時一定先向 Nexus 確認，Nexus 拒絕後，Harbor 不會改用自己的快取

**執行結果**

```output
Untagged: harbor.example.internal/dockerhub/library/nginx:1.27-alpine
Deleted: 6769dc3a703c719c1d2756bda113659be28ae16cf0da58dd5fd823d6b9a050ea
time="2026-12-21T02:20:28Z" level=warning msg="Failed, retrying in 1s ... (1/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found"
time="2026-12-21T02:20:29Z" level=warning msg="Failed, retrying in 1s ... (2/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found"
time="2026-12-21T02:20:30Z" level=warning msg="Failed, retrying in 1s ... (3/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found"
Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found
```

### 16. 刪除 Nexus 上 nginx 的快取，只留下 Harbor 的


📍 **執行位置**：管理員電腦的瀏覽器

1. Nexus 分頁：左側選單點 Browse
2. 點 dockerhub-proxy
3. 展開 v2 底下的 library，點 nginx
4. 按 Delete folder
5. 確認視窗按 Yes
6. 等幾秒後按上方的重新整理圖示，library 底下已經沒有 nginx

![Nexus：瀏覽 dockerhub-proxy](./img/nexus-13-2.16-a-nexus.png)

*畫面：Nexus：瀏覽 dockerhub-proxy*

![選取 Nexus 上的 v2/library/nginx](./img/nexus-13-2.16-b-nexus-folder.png)

*畫面：選取 Nexus 上的 v2/library/nginx*

![確認刪除 v2/library/nginx](./img/nexus-13-2.16-b-nexus-confirm.png)

*畫面：確認刪除 v2/library/nginx*

![Nexus 已沒有 nginx 的快取](./img/nexus-13-2.16-b-nexus-gone.png)

*畫面：Nexus 已沒有 nginx 的快取*

### 17. 白名單外、只有 Harbor 有快取：not found


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/library/nginx:1.27-alpine 2>&1 | grep "not found"
```

**執行結果**

```output
time="2026-12-21T02:21:16Z" level=warning msg="Failed, retrying in 1s ... (1/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found"
time="2026-12-21T02:21:18Z" level=warning msg="Failed, retrying in 1s ... (2/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found"
time="2026-12-21T02:21:19Z" level=warning msg="Failed, retrying in 1s ... (3/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found"
Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found
```

### 18. 刪除 Harbor 上 httpd 的快取，只留下 Nexus 的


📍 **執行位置**：管理員電腦的瀏覽器

1. Nexus 分頁：左側選單點 Browse
2. 點 dockerhub-proxy
3. 展開 v2 底下的 library，裡面有 httpd
4. Harbor 分頁：左側選單點 Projects
5. 專案列表點 dockerhub
6. 勾選 dockerhub/library/httpd
7. 按 DELETE
8. 確認視窗按 DELETE

![Nexus：瀏覽 dockerhub-proxy](./img/nexus-13-2.18-a-nexus.png)

*畫面：Nexus：瀏覽 dockerhub-proxy*

![Nexus 有 httpd 的快取](./img/nexus-13-2.18-b-nexus-tree.png)

*畫面：Nexus 有 httpd 的快取*

![Harbor：開啟專案 dockerhub](./img/nexus-13-2.18-c-harbor.png)

*畫面：Harbor：開啟專案 dockerhub*

![勾選 Harbor 上的 dockerhub/library/httpd](./img/nexus-13-2.18-d-harbor-select.png)

*畫面：勾選 Harbor 上的 dockerhub/library/httpd*

![確認刪除 dockerhub/library/httpd](./img/nexus-13-2.18-d-harbor-confirm.png)

*畫面：確認刪除 dockerhub/library/httpd*

### 19. 白名單外、只有 Nexus 有快取：not found


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman rmi harbor.example.internal/dockerhub/library/httpd:2.4-alpine
podman pull harbor.example.internal/dockerhub/library/httpd:2.4-alpine 2>&1 | grep "not found"
```

- 測試留下的 nginx、httpd 快取不會再被使用，依 Harbor 與 Nexus 的保留政策自動清除

**執行結果**

```output
Untagged: harbor.example.internal/dockerhub/library/httpd:2.4-alpine
Deleted: 791ee6c4bd0c1845529c8af631c96721b1b77c842025924fde7d0b7bed865bf7
time="2026-12-21T02:22:05Z" level=warning msg="Failed, retrying in 1s ... (1/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/httpd:2.4-alpine: reading manifest 2.4-alpine in harbor.example.internal/dockerhub/library/httpd: unknown: repository dockerhub/library/httpd not found"
time="2026-12-21T02:22:06Z" level=warning msg="Failed, retrying in 1s ... (2/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/httpd:2.4-alpine: reading manifest 2.4-alpine in harbor.example.internal/dockerhub/library/httpd: unknown: repository dockerhub/library/httpd not found"
time="2026-12-21T02:22:07Z" level=warning msg="Failed, retrying in 1s ... (3/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/httpd:2.4-alpine: reading manifest 2.4-alpine in harbor.example.internal/dockerhub/library/httpd: unknown: repository dockerhub/library/httpd not found"
Error: initializing source docker://harbor.example.internal/dockerhub/library/httpd:2.4-alpine: reading manifest 2.4-alpine in harbor.example.internal/dockerhub/library/httpd: unknown: repository dockerhub/library/httpd not found
```

### 20. 只允許單一 tag：redhat/ubi10:10.3 拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/redhat/ubi10:10.3
podman run --rm harbor.example.internal/dockerhub/redhat/ubi10:10.3 cat /etc/redhat-release
```

**執行結果**

```output
Trying to pull harbor.example.internal/dockerhub/redhat/ubi10:10.3...
Getting image source signatures
Copying blob sha256:34845718077e1dbfcb8e38ac5971c81d43a82f1184e067b91f061b3f86ee8006
Copying config sha256:0b2dcab64b2851e1e0bef1d5826e6cc6e79fcde689d618291b371a42b79d567e
Writing manifest to image destination
0b2dcab64b2851e1e0bef1d5826e6cc6e79fcde689d618291b371a42b79d567e
Red Hat Enterprise Linux release 10.3 (Coughlan)
```

### 21. 只允許單一 tag：同一個 image 的其他 tag 被擋


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/redhat/ubi10:latest 2>&1 | grep "not found"
```

**執行結果**

```output
time="2026-12-21T02:22:19Z" level=warning msg="Failed, retrying in 1s ... (1/3). Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi10:latest: reading manifest latest in harbor.example.internal/dockerhub/redhat/ubi10: unknown: artifact dockerhub/redhat/ubi10:latest not found"
time="2026-12-21T02:22:20Z" level=warning msg="Failed, retrying in 1s ... (2/3). Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi10:latest: reading manifest latest in harbor.example.internal/dockerhub/redhat/ubi10: unknown: artifact dockerhub/redhat/ubi10:latest not found"
time="2026-12-21T02:22:21Z" level=warning msg="Failed, retrying in 1s ... (3/3). Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi10:latest: reading manifest latest in harbor.example.internal/dockerhub/redhat/ubi10: unknown: artifact dockerhub/redhat/ubi10:latest not found"
Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi10:latest: reading manifest latest in harbor.example.internal/dockerhub/redhat/ubi10: unknown: artifact dockerhub/redhat/ubi10:latest not found
```

### 22. 白名單外的其他 image 被擋


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/redhat/ubi9:9.9 2>&1 | grep "not found"
```

**執行結果**

```output
time="2026-12-21T02:22:23Z" level=warning msg="Failed, retrying in 1s ... (1/3). Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi9:9.9: reading manifest 9.9 in harbor.example.internal/dockerhub/redhat/ubi9: unknown: repository dockerhub/redhat/ubi9 not found"
time="2026-12-21T02:22:24Z" level=warning msg="Failed, retrying in 1s ... (2/3). Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi9:9.9: reading manifest 9.9 in harbor.example.internal/dockerhub/redhat/ubi9: unknown: repository dockerhub/redhat/ubi9 not found"
time="2026-12-21T02:22:25Z" level=warning msg="Failed, retrying in 1s ... (3/3). Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi9:9.9: reading manifest 9.9 in harbor.example.internal/dockerhub/redhat/ubi9: unknown: repository dockerhub/redhat/ubi9 not found"
Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi9:9.9: reading manifest 9.9 in harbor.example.internal/dockerhub/redhat/ubi9: unknown: repository dockerhub/redhat/ubi9 not found
```

### 23. 省略 library/ 的寫法也拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/alpine:3.21
```

- Docker Hub 官方 image 的 `library/` 可以省略；白名單的 `(library/)?` 涵蓋兩種寫法

**執行結果**

```output
Trying to pull harbor.example.internal/dockerhub/alpine:3.21...
Getting image source signatures
Copying blob sha256:871d48e9bf6b789a439a4a19c1e152009924d818e60f7c51e498573223cd7cda
Copying config sha256:e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Writing manifest to image destination
e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
```

### 24. 白名單內但 tag 不存在：也是 not found


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/library/alpine:0.0-nonexistent 2>&1 | grep "not found"
```

- 訊息是 resource not found: ... tag 0.0-nonexistent not found，和被白名單擋下的 repository ... not found 不同
- 使用者回報 not found 時，先到 Docker Hub 確認 tag 存在，再檢查白名單

**執行結果**

```output
time="2026-12-21T02:22:27Z" level=warning msg="Failed, retrying in 1s ... (1/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/alpine:0.0-nonexistent: reading manifest 0.0-nonexistent in harbor.example.internal/dockerhub/library/alpine: unknown: resource not found: repo dockerhub/library/alpine, tag 0.0-nonexistent not found"
time="2026-12-21T02:22:28Z" level=warning msg="Failed, retrying in 1s ... (2/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/alpine:0.0-nonexistent: reading manifest 0.0-nonexistent in harbor.example.internal/dockerhub/library/alpine: unknown: resource not found: repo dockerhub/library/alpine, tag 0.0-nonexistent not found"
time="2026-12-21T02:22:30Z" level=warning msg="Failed, retrying in 1s ... (3/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/alpine:0.0-nonexistent: reading manifest 0.0-nonexistent in harbor.example.internal/dockerhub/library/alpine: unknown: resource not found: repo dockerhub/library/alpine, tag 0.0-nonexistent not found"
Error: initializing source docker://harbor.example.internal/dockerhub/library/alpine:0.0-nonexistent: reading manifest 0.0-nonexistent in harbor.example.internal/dockerhub/library/alpine: unknown: resource not found: repo dockerhub/library/alpine, tag 0.0-nonexistent not found
```

### 25. 以 digest 拉取允許的 tag：拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
D=$(curl -s https://hub.docker.com/v2/repositories/redhat/ubi10/tags/10.3 | grep -o 'sha256:[0-9a-f]*' | tail -n 1)
podman pull harbor.example.internal/dockerhub/redhat/ubi10@$D
```

- `D`：Docker Hub 上 redhat/ubi10:10.3 的 digest；Docker Hub 回應中最後一個 sha256 是整個 tag 的 digest

**執行結果**

```output
Trying to pull harbor.example.internal/dockerhub/redhat/ubi10@sha256:9eb2c13b59afb3323196fce465fdb9a5c36234f6de3cf3c687798f16fe995184...
Getting image source signatures
Copying blob sha256:34845718077e1dbfcb8e38ac5971c81d43a82f1184e067b91f061b3f86ee8006
Copying config sha256:0b2dcab64b2851e1e0bef1d5826e6cc6e79fcde689d618291b371a42b79d567e
Writing manifest to image destination
0b2dcab64b2851e1e0bef1d5826e6cc6e79fcde689d618291b371a42b79d567e
```

### 26. 已知限制：知道其他版本的 digest 時，同一個 image 的其他版本也拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
D=$(curl -s https://hub.docker.com/v2/repositories/redhat/ubi10/tags/10.2 | grep -o 'sha256:[0-9a-f]*' | tail -n 1)
podman pull harbor.example.internal/dockerhub/redhat/ubi10@$D
```

- 用 tag 拉取時，只有第一個請求 manifests/10.3 帶著 tag；之後 client 改用 digest 要各平台的 manifest 與 blob（manifests/sha256:...、blobs/sha256:...）
- 白名單必須放行 manifests/sha256:...，否則連 10.3 都拉不下來；Routing Rule 只比對網址，分不出這個 digest 屬於哪個 tag
- 用 digest 拉 10.2 時，所有請求都是 sha256 格式，從不出現會被擋的 manifests/10.2，所以全部放行
- 請求紀錄與圖解見網站版本步驟；存證：nexus/evidence/20261216T131044Z/v14-digest-bypass-requests-a2.txt
- 需要嚴格限制版本時，改用 Harbor 一般專案，由管理員複製允許的 image

**執行結果**

```output
Trying to pull harbor.example.internal/dockerhub/redhat/ubi10@sha256:65201965dbdf33aecf3796ba454684be29083708fadb6335507b86a56d2df06c...
Getting image source signatures
Copying blob sha256:5bae8acd68bd202103786138072a2ea031f40eb5b0fa68a6926d302e1de82daa
Copying config sha256:d4b8663e3275812dd512b7f9536aca4a41d58567c6ea93a9ba86e362e0bc7532
Writing manifest to image destination
d4b8663e3275812dd512b7f9536aca4a41d58567c6ea93a9ba86e362e0bc7532
```

#### 為什麼用 digest 拉得到 10.2

白名單對 `redhat/ubi10` 只允許 10.3，但驗證項目第 26 項用 digest 卻拉到了 10.2。原因要從「拉取一個 image 時，client 實際送出哪些請求」說起。以下的 digest 與請求紀錄都是實際資料，存證在 `nexus/evidence/20261216T131044Z/v14-digest-bypass-requests-a2.txt`。

##### 一個 image 版本由哪些檔案組成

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

- **digest**：用檔案內容算出的 sha256 雜湊值，當作檔案的名字。內容只要差一個位元，digest 就完全不同，所以 digest 一定對應同一份內容。
- **tag**：好記的別名，例如 `10.3`、`latest`，指向某一份 image index 的 digest。發布者可以把 tag 改指到新的內容。
- **image index**：多平台清單，列出這個版本在每種 CPU 平台（amd64、arm64、s390x、ppc64le）各有一份 manifest。
- **manifest**：單一平台的清單，列出這個平台的 image 由哪些 blob 組成。
- **blob**：實際的資料檔。config blob 是 image 的設定（例如環境變數、預設指令），layer blob 是檔案系統的內容。

**流程**

1. tag `10.3` 指向 image index `sha256:0edef6e6…`。
2. image index 列出 4 個平台各自的 manifest digest。
3. 每個平台的 manifest 再列出它的 config blob 與 layer blob 的 digest。
4. 除了 tag 以外，每個檔案都只用 digest 稱呼。

Docker Hub 上 10.3 與 10.2 的實際 digest（存證第 2 步的輸出）：

```output
== redhat/ubi10:10.3
docker-content-digest: sha256:0edef6e6b251ed736c36d5d323c8032feddda439a6159a68ff5e6400e04394b8
amd64 sha256:0c3502bc0f32dcc00362e7d63a4dd894817d5e8a5d173ba93645a3c8a3736e0e
arm64 sha256:a8f673e220a59e75ad42e3fd0f7cf2a9b7689a26d2bea342570e3953520b27dd
s390x sha256:1f37eaeba383199d74a004d8f4c2ef284e649f56bb93b8acdf5dbe4013a3bb9b
ppc64le sha256:0a8fdecdd0b6cf425332e1328154bc0613529f8c9c0d6ea671635dcade1df542
== redhat/ubi10:10.2
docker-content-digest: sha256:65201965dbdf33aecf3796ba454684be29083708fadb6335507b86a56d2df06c
amd64 sha256:81a6f722bcbc18e2c11ade1effddf8cf44042eb5bc4e21b981a88106ad471192
arm64 sha256:eade9f8242bd97133b78ced06ac33a69f22b4a5e6fc00210208ec9cf8e81e14b
s390x sha256:f6e8921844cbf2f7b86900803693d61172fd932a5f84e242ee9106c00310673d
ppc64le sha256:f531fa8ce4acdd8a9554e17decfda98ee5ea4205290c0f5f002de669bef3b4b5
```

`docker-content-digest` 是 image index 的 digest，下面四行是各平台 manifest 的 digest。

##### 用 tag 拉取 10.3：只有第一個請求帶著 tag

```mermaid
sequenceDiagram
  participant C as Client（podman）
  participant H as Harbor
  participant N as Nexus（Routing Rule）
  C->>H: pull redhat/ubi10:10.3
  H->>N: ① manifests/10.3
  Note over N: 符合規則 1 的 10.3，放行
  N-->>H: image index
  H->>N: ② manifests/sha256:0c3502bc…
  Note over N: 只看得到 sha256，符合規則 1 的 sha256，放行
  N-->>H: amd64 的 manifest
  H->>N: ③ blobs/sha256:0a3962d4…
  Note over N: 符合規則 2，放行
  H->>N: ④ blobs/sha256:c3a51ec1…
  Note over N: 符合規則 2，放行
  N-->>H: config 與 layer
  H-->>C: 10.3 的 image
```

**名詞**

- **Routing Rule**：Nexus 的白名單功能。它只拿請求的網址路徑去比對規則，符合就放行，不符合就回 403。它不會去查某個 digest 屬於哪個 tag。
- **規則 1、規則 2**：白名單裡 ubi10 的兩條規則：

```output
規則 1：^/v2/redhat/ubi10/manifests/(10\.3|sha256:[0-9a-f]{64})$
規則 2：^/v2/redhat/ubi10/blobs/sha256:[0-9a-f]{64}$
```

- **403**：Nexus 拒絕請求時回的狀態碼。Harbor 收到後，client 看到的是 `not found`。

**流程**

1. client 向 Harbor 要 `redhat/ubi10:10.3`。Harbor 向 Nexus 轉送請求，Nexus 再向 Docker Hub 下載。
2. ① 用 tag 要 image index。網址裡有 `10.3`，符合規則 1，放行。這是整個拉取過程中唯一帶著 tag 的請求。
3. ② client 是 amd64，從 image index 挑出 amd64 的 digest，用 digest 要 manifest。網址只剩 `sha256:0c3502bc…`，符合規則 1 的「sha256 加 64 個十六進位字元」，放行。
4. ③④ 依 manifest 列出的 digest 要 config blob 與 layer blob，符合規則 2，放行。
5. ②③④如果不放行，連 10.3 都拉不下來，所以規則 1 必須允許 `sha256:` 開頭的網址。

Nexus 實際收到的請求（台灣時間 2026-12-16 10:03，第一次拉 10.3、還沒有任何快取）：

```output
HEAD /v2/redhat/ubi10/manifests/10.3 200
GET /v2/redhat/ubi10/manifests/10.3 200
HEAD /v2/redhat/ubi10/manifests/sha256:0c3502bc0f32dcc00362e7d63a4dd894817d5e8a5d173ba93645a3c8a3736e0e 200
GET /v2/redhat/ubi10/manifests/sha256:0c3502bc0f32dcc00362e7d63a4dd894817d5e8a5d173ba93645a3c8a3736e0e 200
GET /v2/redhat/ubi10/blobs/sha256:0a3962d45be9b436f0f50b188e8626384f2e9b5f45ad73e66e68e4a04fd8e482 200
GET /v2/redhat/ubi10/blobs/sha256:c3a51ec19ec49072b4c84d47ebcbc1ce8278991da5d6adddec4c4a7597fc5a01 200
```

`HEAD` 是先確認檔案存在，`GET` 是實際下載。第 20 項的執行結果 `Copying config sha256:0a3962d4…`、`Copying blob sha256:c3a51ec1…` 就是這裡的 ③④。

##### 拉取 10.2：用 tag 被擋，用 digest 拉得到

```mermaid
sequenceDiagram
  participant C as Client（podman）
  participant H as Harbor
  participant N as Nexus（Routing Rule）
  C->>H: pull redhat/ubi10:10.2
  H->>N: manifests/10.2
  Note over N: 不是 10.3，也不是 sha256，不符合任何規則
  N-->>H: 403
  H-->>C: not found
  C->>H: pull redhat/ubi10@sha256:65201965…
  H->>N: ① manifests/sha256:65201965…
  Note over N: 只看得到 sha256，符合規則 1，放行
  N-->>H: 10.2 的 image index
  H->>N: ② manifests/sha256:81a6f722…
  Note over N: 符合規則 1，放行
  H->>N: ③ blobs/sha256:d4b8663e…
  H->>N: ④ blobs/sha256:5bae8acd…
  Note over N: 符合規則 2，放行
  N-->>H: 10.2 的 manifest、config 與 layer
  H-->>C: 10.2 的 image
```

**名詞**

- **`@sha256:…`**：拉取時在 image 名稱後面接 `@` 與 digest，代表「不用 tag，直接指定這份內容」。
- **Docker Hub 的公開 API**：不用登入就能查到任何公開 image 每個 tag 的 digest，第 26 項的 `curl` 就是在查這個。

**流程**

1. 用 tag 要 10.2：網址是 `manifests/10.2`，不是 10.3，也不是 sha256，不符合任何規則，Nexus 回 403，client 看到 `not found`。
2. 用 digest 要 10.2：先從 Docker Hub 的公開 API 查到 10.2 的 image index digest `sha256:65201965…`，再用它拉取。
3. ① 網址是 `manifests/sha256:65201965…`，格式和拉 10.3 時的②完全一樣，符合規則 1，放行。
4. ②③④ 依序要 10.2 的 amd64 manifest、config blob、layer blob，全部符合規則 1、2，放行。
5. 整個過程從來沒有出現 `manifests/10.2` 這個網址，唯一會被擋的請求根本沒有送出。

Nexus 實際收到的請求（台灣時間 2026-12-16 10:03 用 tag，11:48 用 digest，都是還沒有快取的時候）。存證第 3 步也再用 tag 要了一次 10.2，Harbor 回 `artifact dockerhub/redhat/ubi10:10.2 not found`：

```output
HEAD /v2/redhat/ubi10/manifests/10.2 403
HEAD /v2/redhat/ubi10/manifests/sha256:65201965dbdf33aecf3796ba454684be29083708fadb6335507b86a56d2df06c 200
GET /v2/redhat/ubi10/manifests/sha256:65201965dbdf33aecf3796ba454684be29083708fadb6335507b86a56d2df06c 200
HEAD /v2/redhat/ubi10/manifests/sha256:81a6f722bcbc18e2c11ade1effddf8cf44042eb5bc4e21b981a88106ad471192 200
GET /v2/redhat/ubi10/manifests/sha256:81a6f722bcbc18e2c11ade1effddf8cf44042eb5bc4e21b981a88106ad471192 200
GET /v2/redhat/ubi10/blobs/sha256:d4b8663e3275812dd512b7f9536aca4a41d58567c6ea93a9ba86e362e0bc7532 200
GET /v2/redhat/ubi10/blobs/sha256:5bae8acd68bd202103786138072a2ea031f40eb5b0fa68a6926d302e1de82daa 200
```

`81a6f722…` 正是上面 Docker Hub 上 10.2 的 amd64 manifest；第 26 項的執行結果 `Copying config sha256:d4b8663e…`、`Copying blob sha256:5bae8acd…` 就是這裡的 ③④。

本章錄影時 Harbor 已經有 10.2 的快取，所以 Nexus 只收到 `HEAD` 確認，沒有 `GET`；放行或拒絕的判斷完全相同。

##### 為什麼不把 10.3 的 digest 逐一寫進白名單

把規則 1 的 `sha256:[0-9a-f]{64}` 換成 10.3 的 image index、4 個平台 manifest 的 digest，規則 2 換成 10.3 所有 blob 的 digest，就能擋住 10.2。但 tag 可以被發布者改指到新的內容：同一個 `10.3` 重新發布後 digest 全部改變，舊的 digest 清單就會讓 10.3 也拉不下來，每次都要有人手動更新規則。所以本手冊不這樣做。

##### 影響與對策

- 一般使用者照 tag 拉取 `10.2`、`latest` 都會被擋（第 21 項）。
- 只有刻意先查出其他版本的 digest、再用 `@sha256:` 拉取的人，才能拉到 10.3 以外的版本。
- 這條規則防得住誤用，防不住刻意繞過。alpine、busybox 這類整個 image 都允許的規則不受影響，因為它們本來就不限制版本。
- 需要嚴格鎖定版本時，改用 Harbor 一般專案，由管理員把確定要用的 image 複製進去，client 只能拉到專案裡有的 image。

## 清理

### 1. 刪除測試帳號 pulltest，讓 client 回到原狀


📍 **執行位置**：client（10.0.0.4），有 sudo 權限的管理帳號


```bash
sudo loginctl disable-linger pulltest
sudo loginctl terminate-user pulltest
sleep 5
sudo userdel -r pulltest
```

- `disable-linger`：關閉前置作業第 1 步開啟的 user session 常駐
- `terminate-user`：結束 pulltest 還在執行的程式（例如 podman 的背景程式），否則 userdel 會失敗；程式在背景結束，所以等 5 秒
- `userdel -r`：連同家目錄（Root CA、登入資訊、robot 密碼、image）一起刪除

**執行結果**

```output
userdel: pulltest mail spool (/var/mail/pulltest) not found
```
