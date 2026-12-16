---
title: "第 13 章 在乾淨的 client 驗證 Docker Hub 白名單"
sidebar_position: 13
---

# 第 13 章　在乾淨的 client 驗證 Docker Hub 白名單

:::tip 驗證結果
**33 步全部通過，17 項拉取測試全部符合預期（2026-12-16 14:46–14:55 實機錄影）**

白名單內外 × 快取狀態（✅ 拉得到，⛔ 被擋，回 not found，⚠️ 已知限制）

| 快取狀態 | 白名單內 | 白名單外 |
|---|---|---|
| Harbor 與 Nexus 都有 | ✅ 第 10 步 | ⛔ 第 21 步 |
| 都沒有 | ✅ 第 12 步 | ⛔ 第 17 步 |
| 只有 Harbor 有 | ✅ 第 14 步 | ⛔ 第 23 步 |
| 只有 Nexus 有 | ✅ 第 16 步 | ⛔ 第 25 步 |

其他情境

| 情境 | 結果 | 步驟 |
|---|---|---|
| 沒有登入 | ⛔ unauthorized | 3 |
| 白名單加入 nginx、httpd 後 | ✅ 立即拉得到 | 19 |
| 只允許 ubi10:10.3：拉 10.3 | ✅ 拉得到，可執行 | 26 |
| 只允許 ubi10:10.3：拉 latest | ⛔ 被擋 | 27 |
| 白名單外的 ubi9 | ⛔ 被擋 | 28 |
| 省略 library/ 的寫法 | ✅ 拉得到 | 29 |
| 白名單內但 tag 不存在 | ⛔ not found | 30 |
| 以 digest 拉 10.3 | ✅ 拉得到 | 31 |
| 以 digest 拉 10.2 | ⚠️ 拉得到（已知限制） | 32 |

結論：白名單外的 image 一律被擋，與 Harbor、Nexus 有沒有快取無關；白名單的增減立即生效。
唯一的漏洞是第 32 步：知道其他版本的 digest 就能繞過單一 tag 的限制。
:::

:::info 執行位置
本章混合網頁操作與指令，每一步開頭的「執行位置」標出在哪台主機、用哪個帳號或在瀏覽器操作。網頁步驟的編號對應截圖上的紅框「步驟N」；整章依序實際執行並錄影存證（`ui-shots/nexus-13-run.sh`），指令與本頁相同。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

:::note 執行結果
每個指令步驟下方的「執行結果」是錄影存證 `ui-shots/evidence/20261216T063807Z/nexus-13-run-a2.txt` 的原文，`$ ` 開頭的是指令，其餘是輸出；網頁步驟的結果看截圖。
:::

## 1. 建立全新的帳號 pulltest，當作乾淨的 client


📍 **執行位置**：client（10.0.0.4），有 sudo 權限的管理帳號


```bash
sudo useradd -m -s /bin/bash pulltest
sudo loginctl enable-linger pulltest
sudo install -d -m 700 -o pulltest -g pulltest /home/pulltest/.ssh
sudo install -m 600 -o pulltest -g pulltest ~/.ssh/authorized_keys /home/pulltest/.ssh/
```

- 新帳號沒有信任過 Root CA、沒有登入過 Harbor、沒有任何 image，等同一台全新的 client
- `enable-linger`：讓 pulltest 有自己的 systemd user session，rootless podman 才能正常運作
- `authorized_keys`：複製管理帳號的 SSH 公鑰，讓管理員可以在第 4 步把 robot 密碼送到 pulltest
- 之後標示「帳號 pulltest」的步驟，都以 pulltest 登入 client 後執行

**執行結果**

```output
$ sudo useradd -m -s /bin/bash pulltest
$ sudo loginctl enable-linger pulltest
$ sudo install -d -m 700 -o pulltest -g pulltest /home/pulltest/.ssh
$ sudo install -m 600 -o pulltest -g pulltest ~/.ssh/authorized_keys /home/pulltest/.ssh/
```

指令沒有輸出，全部成功結束。

## 2. 從 Harbor 下載 Root CA，核對指紋後設為信任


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
$ FP=83:55:0A:D9:82:32:21:5A:7E:60:21:29:3B:6B:C2:C8:EF:5C:38:C5:C7:AC:39:27:B1:ED:2C:BF:71:DC:FE:B0
$ mkdir -p -m 700 ~/harbor-client
$ curl -sSk https://harbor.example.internal/api/v2.0/systeminfo/getcert -o ~/harbor-client/root_ca.crt
$ openssl x509 -in ~/harbor-client/root_ca.crt -noout -fingerprint -sha256 | grep "=$FP$"
sha256 Fingerprint=83:55:0A:D9:82:32:21:5A:7E:60:21:29:3B:6B:C2:C8:EF:5C:38:C5:C7:AC:39:27:B1:ED:2C:BF:71:DC:FE:B0
$ install -D -m 0644 ~/harbor-client/root_ca.crt ~/.config/containers/certs.d/harbor.example.internal/ca.crt
```

## 3. 沒有登入就拉取：Harbor 拒絕


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/library/alpine:3.21 2>&1 | grep unauthorized
```

- `2>&1 | grep unauthorized`：只顯示錯誤訊息中含 unauthorized 的那一行
- Proxy Cache 專案不是公開的，沒有登入不能拉取

**執行結果**

```output
$ podman pull harbor.example.internal/dockerhub/library/alpine:3.21 2>&1 | grep unauthorized
Error: initializing source docker://harbor.example.internal/dockerhub/library/alpine:3.21: reading manifest 3.21 in harbor.example.internal/dockerhub/library/alpine: unauthorized: unauthorized to access repository: dockerhub/library/alpine, action: pull: unauthorized to access repository: dockerhub/library/alpine, action: pull
```

## 4. 把 robot 密碼交給 client


📍 **執行位置**：Harbor 主機（10.0.0.71），有 sudo 權限的管理帳號


```bash
sudo cat /etc/harbor/secrets/robot-client-pull | ssh pulltest@10.0.0.4 'umask 077; cat > ~/harbor-client/robot-client-pull'
```

- 與 Harbor 手冊第 10 章第 6 步相同：密碼經 SSH 管線送到 client，存成只有 pulltest 可讀的檔案，不出現在畫面

**執行結果**

```output
$ sudo cat /etc/harbor/secrets/robot-client-pull | ssh pulltest@10.0.0.4 'umask 077; cat > ~/harbor-client/robot-client-pull'
```

指令沒有輸出，全部成功結束。

## 5. 以唯讀的 robot 帳號登入 Harbor


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman login --password-stdin -u 'robot$dockerhub+client-pull' harbor.example.internal < ~/harbor-client/robot-client-pull
```

- 與 Harbor 手冊第 11 章第 3 步相同

**執行結果**

```output
$ podman login --password-stdin -u 'robot$dockerhub+client-pull' harbor.example.internal < ~/harbor-client/robot-client-pull
Login Succeeded!
```

## 6. 以 admin 登入 Harbor 網頁


📍 **執行位置**：管理員電腦的瀏覽器


用瀏覽器開啟 `https://harbor.example.internal`。之後要在 Harbor 網頁確認或刪除快取時，都在這個分頁操作。

1. Username 輸入 <u><strong>admin</strong></u>
2. Password 輸入 admin 密碼（Harbor 手冊第 5 章產生，存在 /etc/harbor/secrets/admin-password）
3. 按 LOG IN

![以 admin 登入 Harbor](./img/nexus-13-6-a-login.png)

*畫面：以 admin 登入 Harbor*

## 7. 以 admin 登入 Nexus 網頁


📍 **執行位置**：管理員電腦的瀏覽器


另開一個分頁開啟 `https://nexus.example.internal`。之後要在 Nexus 網頁確認或刪除快取、修改白名單時，都在這個分頁操作。

1. 按右上角 Log In
2. Username 輸入 <u><strong>admin</strong></u>
3. Password 輸入 admin 密碼（第 7 章設定）
4. 按 Log in
5. 按右上角 Switch to Classic UI
6. 按 Use Classic UI

![首頁開放匿名瀏覽，從右上角登入](./img/nexus-13-7-a-home.png)

*畫面：首頁開放匿名瀏覽，從右上角登入*

![以 admin 登入 Nexus](./img/nexus-13-7-b-login.png)

*畫面：以 admin 登入 Nexus*

![切換到 Classic UI](./img/nexus-13-7-c-classic.png)

*畫面：切換到 Classic UI*

![確認使用 Classic UI](./img/nexus-13-7-d-classic.png)

*畫面：確認使用 Classic UI*

## 8. 拉取白名單內的 alpine:3.21，讓 Harbor 與 Nexus 都留下快取


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/library/alpine:3.21
```

- 這一步只是準備第 10 步的情境

**執行結果**

```output
$ podman pull harbor.example.internal/dockerhub/library/alpine:3.21
Trying to pull harbor.example.internal/dockerhub/library/alpine:3.21...
Getting image source signatures
Copying blob sha256:871d48e9bf6b789a439a4a19c1e152009924d818e60f7c51e498573223cd7cda
Copying config sha256:e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Writing manifest to image destination
e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
```

## 9. 確認 Harbor 與 Nexus 都有 alpine 的快取


📍 **執行位置**：管理員電腦的瀏覽器


Harbor 在 client 拉取完成後才在背景寫入快取，列表還沒出現時，等幾秒再按重新整理。

1. Harbor 分頁：左側選單點 Projects
2. 專案列表點 dockerhub
3. Repositories 列表有 dockerhub/library/alpine
4. Nexus 分頁：左側選單點 Browse
5. 點 dockerhub-proxy
6. 展開 v2 底下的 library，裡面有 alpine

![Harbor：開啟專案 dockerhub](./img/nexus-13-9-a-harbor.png)

*畫面：Harbor：開啟專案 dockerhub*

![Harbor 有 alpine 的快取](./img/nexus-13-9-b-harbor-list.png)

*畫面：Harbor 有 alpine 的快取*

![Nexus：瀏覽 dockerhub-proxy](./img/nexus-13-9-c-nexus.png)

*畫面：Nexus：瀏覽 dockerhub-proxy*

![Nexus 有 alpine 的快取](./img/nexus-13-9-d-nexus-tree.png)

*畫面：Nexus 有 alpine 的快取*

## 10. 白名單內、Harbor 與 Nexus 都有快取：拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman rmi harbor.example.internal/dockerhub/library/alpine:3.21
podman pull harbor.example.internal/dockerhub/library/alpine:3.21
```

- `podman rmi`：先刪除 client 上的 image，確保這次真的經 Harbor 拉取

**執行結果**

```output
$ podman rmi harbor.example.internal/dockerhub/library/alpine:3.21
Untagged: harbor.example.internal/dockerhub/library/alpine:3.21
Deleted: e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
$ podman pull harbor.example.internal/dockerhub/library/alpine:3.21
Trying to pull harbor.example.internal/dockerhub/library/alpine:3.21...
Getting image source signatures
Copying blob sha256:871d48e9bf6b789a439a4a19c1e152009924d818e60f7c51e498573223cd7cda
Copying config sha256:e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Writing manifest to image destination
e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
```

## 11. 刪除 Harbor 與 Nexus 上 alpine 的快取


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


![Harbor：開啟專案 dockerhub](./img/nexus-13-11-a-harbor.png)

*畫面：Harbor：開啟專案 dockerhub*

![勾選 Harbor 上的 dockerhub/library/alpine](./img/nexus-13-11-b-harbor-select.png)

*畫面：勾選 Harbor 上的 dockerhub/library/alpine*

![確認刪除 dockerhub/library/alpine](./img/nexus-13-11-b-harbor-confirm.png)

*畫面：確認刪除 dockerhub/library/alpine*

![Nexus：瀏覽 dockerhub-proxy](./img/nexus-13-11-c-nexus.png)

*畫面：Nexus：瀏覽 dockerhub-proxy*

![選取 Nexus 上的 v2/library/alpine](./img/nexus-13-11-d-nexus-folder.png)

*畫面：選取 Nexus 上的 v2/library/alpine*

![確認刪除 v2/library/alpine](./img/nexus-13-11-d-nexus-confirm.png)

*畫面：確認刪除 v2/library/alpine*

![Nexus 已沒有 alpine 的快取](./img/nexus-13-11-d-nexus-gone.png)

*畫面：Nexus 已沒有 alpine 的快取*

## 12. 白名單內、Harbor 與 Nexus 都沒有快取：拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman rmi harbor.example.internal/dockerhub/library/alpine:3.21
podman pull harbor.example.internal/dockerhub/library/alpine:3.21
```

- Nexus 向 Docker Hub 下載，Harbor 再向 Nexus 下載，之後兩邊又都有快取

**執行結果**

```output
$ podman rmi harbor.example.internal/dockerhub/library/alpine:3.21
Untagged: harbor.example.internal/dockerhub/library/alpine:3.21
Deleted: e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
$ podman pull harbor.example.internal/dockerhub/library/alpine:3.21
Trying to pull harbor.example.internal/dockerhub/library/alpine:3.21...
Getting image source signatures
Copying blob sha256:871d48e9bf6b789a439a4a19c1e152009924d818e60f7c51e498573223cd7cda
Copying config sha256:e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Writing manifest to image destination
e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
```

## 13. 只刪除 Nexus 上 alpine 的快取，留下 Harbor 的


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

![Harbor：開啟專案 dockerhub](./img/nexus-13-13-a-harbor.png)

*畫面：Harbor：開啟專案 dockerhub*

![Harbor 有 alpine 的快取](./img/nexus-13-13-b-harbor-list.png)

*畫面：Harbor 有 alpine 的快取*

![Nexus：瀏覽 dockerhub-proxy](./img/nexus-13-13-c-nexus.png)

*畫面：Nexus：瀏覽 dockerhub-proxy*

![選取 Nexus 上的 v2/library/alpine](./img/nexus-13-13-d-nexus-folder.png)

*畫面：選取 Nexus 上的 v2/library/alpine*

![確認刪除 v2/library/alpine](./img/nexus-13-13-d-nexus-confirm.png)

*畫面：確認刪除 v2/library/alpine*

![Nexus 已沒有 alpine 的快取](./img/nexus-13-13-d-nexus-gone.png)

*畫面：Nexus 已沒有 alpine 的快取*

## 14. 白名單內、只有 Harbor 有快取：拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman rmi harbor.example.internal/dockerhub/library/alpine:3.21
podman pull harbor.example.internal/dockerhub/library/alpine:3.21
```

- Harbor 每次都先向 Nexus 確認 manifest，Nexus 沒有快取時會向 Docker Hub 取得

**執行結果**

```output
$ podman rmi harbor.example.internal/dockerhub/library/alpine:3.21
Untagged: harbor.example.internal/dockerhub/library/alpine:3.21
Deleted: e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
$ podman pull harbor.example.internal/dockerhub/library/alpine:3.21
Trying to pull harbor.example.internal/dockerhub/library/alpine:3.21...
Getting image source signatures
Copying blob sha256:871d48e9bf6b789a439a4a19c1e152009924d818e60f7c51e498573223cd7cda
Copying config sha256:e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Writing manifest to image destination
e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
```

## 15. 只刪除 Harbor 上 alpine 的快取，留下 Nexus 的


📍 **執行位置**：管理員電腦的瀏覽器

1. Nexus 分頁：左側選單點 Browse
2. 點 dockerhub-proxy
3. 展開 v2 底下的 library，裡面有 alpine
4. Harbor 分頁：左側選單點 Projects
5. 專案列表點 dockerhub
6. 勾選 dockerhub/library/alpine
7. 按 DELETE
8. 確認視窗按 DELETE

![Nexus：瀏覽 dockerhub-proxy](./img/nexus-13-15-a-nexus.png)

*畫面：Nexus：瀏覽 dockerhub-proxy*

![Nexus 有 alpine 的快取](./img/nexus-13-15-b-nexus-tree.png)

*畫面：Nexus 有 alpine 的快取*

![Harbor：開啟專案 dockerhub](./img/nexus-13-15-c-harbor.png)

*畫面：Harbor：開啟專案 dockerhub*

![勾選 Harbor 上的 dockerhub/library/alpine](./img/nexus-13-15-d-harbor-select.png)

*畫面：勾選 Harbor 上的 dockerhub/library/alpine*

![確認刪除 dockerhub/library/alpine](./img/nexus-13-15-d-harbor-confirm.png)

*畫面：確認刪除 dockerhub/library/alpine*

## 16. 白名單內、只有 Nexus 有快取：拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman rmi harbor.example.internal/dockerhub/library/alpine:3.21
podman pull harbor.example.internal/dockerhub/library/alpine:3.21
```

**執行結果**

```output
$ podman rmi harbor.example.internal/dockerhub/library/alpine:3.21
Untagged: harbor.example.internal/dockerhub/library/alpine:3.21
Deleted: e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
$ podman pull harbor.example.internal/dockerhub/library/alpine:3.21
Trying to pull harbor.example.internal/dockerhub/library/alpine:3.21...
Getting image source signatures
Copying blob sha256:871d48e9bf6b789a439a4a19c1e152009924d818e60f7c51e498573223cd7cda
Copying config sha256:e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Writing manifest to image destination
e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
```

## 17. 白名單外、Harbor 與 Nexus 都沒有快取：not found


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/library/redis:7.4-alpine 2>&1 | grep "not found"
```

- redis 從未加入白名單，Nexus 從來沒有下載過，兩邊都不會有快取
- Harbor 顯示 not found，是因為 Nexus 依白名單拒絕下載

**執行結果**

```output
$ podman pull harbor.example.internal/dockerhub/library/redis:7.4-alpine 2>&1 | grep "not found"
time="2026-12-16T06:51:53Z" level=warning msg="Failed, retrying in 1s ... (1/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/redis:7.4-alpine: reading manifest 7.4-alpine in harbor.example.internal/dockerhub/library/redis: unknown: repository dockerhub/library/redis not found"
time="2026-12-16T06:51:54Z" level=warning msg="Failed, retrying in 1s ... (2/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/redis:7.4-alpine: reading manifest 7.4-alpine in harbor.example.internal/dockerhub/library/redis: unknown: repository dockerhub/library/redis not found"
time="2026-12-16T06:51:55Z" level=warning msg="Failed, retrying in 1s ... (3/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/redis:7.4-alpine: reading manifest 7.4-alpine in harbor.example.internal/dockerhub/library/redis: unknown: repository dockerhub/library/redis not found"
Error: initializing source docker://harbor.example.internal/dockerhub/library/redis:7.4-alpine: reading manifest 7.4-alpine in harbor.example.internal/dockerhub/library/redis: unknown: repository dockerhub/library/redis not found
```

## 18. 暫時把 nginx 與 httpd 加入白名單


📍 **執行位置**：管理員電腦的瀏覽器


第 18–25 步用這兩個 image 準備白名單外的各種快取情境，第 20 步會移出白名單。

1. Nexus 分頁：按左側選單的齒輪圖示（Settings）
2. 左側選單 Repository 底下點 Routing Rules
3. 點 dockerhub-allowlist
4. 按 Add Another Matcher，新欄位輸入 <u><strong>&#94;&#47;v2&#47;library&#47;&#40;nginx&#124;httpd&#41;&#47;&#46;&#42;</strong></u>
5. 按 Save

![開啟白名單 dockerhub-allowlist](./img/nexus-13-18-a-rule.png)

*畫面：開啟白名單 dockerhub-allowlist*

![進入 Routing Rules](./img/nexus-13-18-b-rule-nav.png)

*畫面：進入 Routing Rules*

![加入 Matcher ^/v2/library/(nginx|httpd)/.*](./img/nexus-13-18-c-rule-add.png)

*畫面：加入 Matcher ^/v2/library/(nginx|httpd)/.**

## 19. 加入白名單後立即拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/library/nginx:1.27-alpine
podman pull harbor.example.internal/dockerhub/library/httpd:2.4-alpine
```

- 修改白名單不用重啟 Nexus 或 Harbor
- 拉取後 Harbor 與 Nexus 都有 nginx 與 httpd 的快取

**執行結果**

```output
$ podman pull harbor.example.internal/dockerhub/library/nginx:1.27-alpine
Trying to pull harbor.example.internal/dockerhub/library/nginx:1.27-alpine...
Getting image source signatures
Copying blob sha256:197eb75867ef4fcecd4724f17b0972ab0489436860a594a9445f8eaff8155053
Copying blob sha256:f18232174bc91741fdf3da96d85011092101a032a93a388b79e99e69c2d5c870
Copying blob sha256:61ca4f733c802afd9e05a32f0de0361b6d713b8b53292dc15fb093229f648674
Copying blob sha256:d7e5070240863957ebb0b5a44a5729963c3462666baa2947d00628cb5f2d5773
Copying blob sha256:81bd8ed7ec6789b0cb7f1b47ee731c522f6dba83201ec73cd6bca1350f582948
Copying blob sha256:b464cfdf2a6319875aeb27359ec549790ce14d8214fcb16ef915e4530e5ed235
Copying blob sha256:34a64644b756511a2e217f0508e11d1a572085d66cd6dc9a555a082ad49a3102
Copying blob sha256:39c2ddfd6010082a4a646e7ca44e95aca9bf3eaebc00f17f7ccc2954004f2a7d
Copying config sha256:6769dc3a703c719c1d2756bda113659be28ae16cf0da58dd5fd823d6b9a050ea
Writing manifest to image destination
6769dc3a703c719c1d2756bda113659be28ae16cf0da58dd5fd823d6b9a050ea
$ podman pull harbor.example.internal/dockerhub/library/httpd:2.4-alpine
Trying to pull harbor.example.internal/dockerhub/library/httpd:2.4-alpine...
Getting image source signatures
Copying blob sha256:b47bafccc78dfac2ff7e77febd3de5663479908bb9afeaf28785a49965461dd5
Copying blob sha256:11a27ee6ca20788b10cc824953b21f26b6d3f40587c56368e7fd30f1274abcc3
Copying blob sha256:916b0eb93fdee80c2fba4dbe91e5d1bec47c7d8424a3a15ad7f7526b3032a30b
Copying blob sha256:4f4fb700ef54461cfa02571ae0db9a0dc1e0cdb5577484a6d75e68dc38e8acc1
Copying blob sha256:ae9f7d3e26aed004ec8960516bdf0354b5c4cd3af46164f031388e959ea83ea9
Copying blob sha256:89365a2576e5b3b561252a9de9f9c73c2900a202eec2de06f9142b7e29842234
Copying blob sha256:76fffc68827929bf522d0cbcafd8516698d73b7b6943149ca8d1d579ecce73f4
Copying config sha256:b6310a2ef5721e02f01f1a3480986e2811c4ea1ca7cc9e5cc922e79d83a5e74a
Writing manifest to image destination
b6310a2ef5721e02f01f1a3480986e2811c4ea1ca7cc9e5cc922e79d83a5e74a
```

## 20. 把 nginx 與 httpd 移出白名單


📍 **執行位置**：管理員電腦的瀏覽器

1. Harbor 分頁：左側選單點 Projects
2. 專案列表點 dockerhub
3. Repositories 列表有 dockerhub/library/nginx 與 dockerhub/library/httpd
4. Nexus 分頁：按左側選單的齒輪圖示（Settings）
5. 左側選單 Repository 底下點 Routing Rules
6. 點 dockerhub-allowlist
7. ^/v2/library/(nginx|httpd)/.* 右側按垃圾桶圖示
8. 按 Save

![Harbor：開啟專案 dockerhub](./img/nexus-13-20-a-harbor.png)

*畫面：Harbor：開啟專案 dockerhub*

![Harbor 有 nginx、httpd 的快取](./img/nexus-13-20-b-harbor-list.png)

*畫面：Harbor 有 nginx、httpd 的快取*

![開啟白名單 dockerhub-allowlist](./img/nexus-13-20-c-rule.png)

*畫面：開啟白名單 dockerhub-allowlist*

![進入 Routing Rules](./img/nexus-13-20-d-rule-nav.png)

*畫面：進入 Routing Rules*

![移除 Matcher ^/v2/library/(nginx|httpd)/.*](./img/nexus-13-20-e-rule-remove.png)

*畫面：移除 Matcher ^/v2/library/(nginx|httpd)/.**

## 21. 移出白名單後立即被擋，即使 Harbor 與 Nexus 都有快取：not found


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman rmi harbor.example.internal/dockerhub/library/nginx:1.27-alpine
podman pull harbor.example.internal/dockerhub/library/nginx:1.27-alpine 2>&1 | grep "not found"
```

- Harbor 拉取時一定先向 Nexus 確認，Nexus 拒絕後，Harbor 不會改用自己的快取

**執行結果**

```output
$ podman rmi harbor.example.internal/dockerhub/library/nginx:1.27-alpine
Untagged: harbor.example.internal/dockerhub/library/nginx:1.27-alpine
Deleted: 6769dc3a703c719c1d2756bda113659be28ae16cf0da58dd5fd823d6b9a050ea
$ podman pull harbor.example.internal/dockerhub/library/nginx:1.27-alpine 2>&1 | grep "not found"
time="2026-12-16T06:53:35Z" level=warning msg="Failed, retrying in 1s ... (1/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found"
time="2026-12-16T06:53:36Z" level=warning msg="Failed, retrying in 1s ... (2/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found"
time="2026-12-16T06:53:37Z" level=warning msg="Failed, retrying in 1s ... (3/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found"
Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found
```

## 22. 刪除 Nexus 上 nginx 的快取，只留下 Harbor 的


📍 **執行位置**：管理員電腦的瀏覽器

1. Nexus 分頁：左側選單點 Browse
2. 點 dockerhub-proxy
3. 展開 v2 底下的 library，點 nginx
4. 按 Delete folder
5. 確認視窗按 Yes
6. 等幾秒後按上方的重新整理圖示，library 底下已經沒有 nginx

![Nexus：瀏覽 dockerhub-proxy](./img/nexus-13-22-a-nexus.png)

*畫面：Nexus：瀏覽 dockerhub-proxy*

![選取 Nexus 上的 v2/library/nginx](./img/nexus-13-22-b-nexus-folder.png)

*畫面：選取 Nexus 上的 v2/library/nginx*

![確認刪除 v2/library/nginx](./img/nexus-13-22-b-nexus-confirm.png)

*畫面：確認刪除 v2/library/nginx*

![Nexus 已沒有 nginx 的快取](./img/nexus-13-22-b-nexus-gone.png)

*畫面：Nexus 已沒有 nginx 的快取*

## 23. 白名單外、只有 Harbor 有快取：not found


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/library/nginx:1.27-alpine 2>&1 | grep "not found"
```

**執行結果**

```output
$ podman pull harbor.example.internal/dockerhub/library/nginx:1.27-alpine 2>&1 | grep "not found"
time="2026-12-16T06:54:23Z" level=warning msg="Failed, retrying in 1s ... (1/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found"
time="2026-12-16T06:54:24Z" level=warning msg="Failed, retrying in 1s ... (2/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found"
time="2026-12-16T06:54:25Z" level=warning msg="Failed, retrying in 1s ... (3/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found"
Error: initializing source docker://harbor.example.internal/dockerhub/library/nginx:1.27-alpine: reading manifest 1.27-alpine in harbor.example.internal/dockerhub/library/nginx: unknown: artifact dockerhub/library/nginx:1.27-alpine not found
```

## 24. 刪除 Harbor 上 httpd 的快取，只留下 Nexus 的


📍 **執行位置**：管理員電腦的瀏覽器

1. Nexus 分頁：左側選單點 Browse
2. 點 dockerhub-proxy
3. 展開 v2 底下的 library，裡面有 httpd
4. Harbor 分頁：左側選單點 Projects
5. 專案列表點 dockerhub
6. 勾選 dockerhub/library/httpd
7. 按 DELETE
8. 確認視窗按 DELETE

![Nexus：瀏覽 dockerhub-proxy](./img/nexus-13-24-a-nexus.png)

*畫面：Nexus：瀏覽 dockerhub-proxy*

![Nexus 有 httpd 的快取](./img/nexus-13-24-b-nexus-tree.png)

*畫面：Nexus 有 httpd 的快取*

![Harbor：開啟專案 dockerhub](./img/nexus-13-24-c-harbor.png)

*畫面：Harbor：開啟專案 dockerhub*

![勾選 Harbor 上的 dockerhub/library/httpd](./img/nexus-13-24-d-harbor-select.png)

*畫面：勾選 Harbor 上的 dockerhub/library/httpd*

![確認刪除 dockerhub/library/httpd](./img/nexus-13-24-d-harbor-confirm.png)

*畫面：確認刪除 dockerhub/library/httpd*

## 25. 白名單外、只有 Nexus 有快取：not found


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman rmi harbor.example.internal/dockerhub/library/httpd:2.4-alpine
podman pull harbor.example.internal/dockerhub/library/httpd:2.4-alpine 2>&1 | grep "not found"
```

- 測試留下的 nginx、httpd 快取不會再被使用，依 Harbor 與 Nexus 的保留政策自動清除

**執行結果**

```output
$ podman rmi harbor.example.internal/dockerhub/library/httpd:2.4-alpine
Untagged: harbor.example.internal/dockerhub/library/httpd:2.4-alpine
Deleted: b6310a2ef5721e02f01f1a3480986e2811c4ea1ca7cc9e5cc922e79d83a5e74a
$ podman pull harbor.example.internal/dockerhub/library/httpd:2.4-alpine 2>&1 | grep "not found"
time="2026-12-16T06:55:11Z" level=warning msg="Failed, retrying in 1s ... (1/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/httpd:2.4-alpine: reading manifest 2.4-alpine in harbor.example.internal/dockerhub/library/httpd: unknown: repository dockerhub/library/httpd not found"
time="2026-12-16T06:55:12Z" level=warning msg="Failed, retrying in 1s ... (2/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/httpd:2.4-alpine: reading manifest 2.4-alpine in harbor.example.internal/dockerhub/library/httpd: unknown: repository dockerhub/library/httpd not found"
time="2026-12-16T06:55:13Z" level=warning msg="Failed, retrying in 1s ... (3/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/httpd:2.4-alpine: reading manifest 2.4-alpine in harbor.example.internal/dockerhub/library/httpd: unknown: repository dockerhub/library/httpd not found"
Error: initializing source docker://harbor.example.internal/dockerhub/library/httpd:2.4-alpine: reading manifest 2.4-alpine in harbor.example.internal/dockerhub/library/httpd: unknown: repository dockerhub/library/httpd not found
```

## 26. 只允許單一 tag：redhat/ubi10:10.3 拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/redhat/ubi10:10.3
podman run --rm harbor.example.internal/dockerhub/redhat/ubi10:10.3 cat /etc/redhat-release
```

**執行結果**

```output
$ podman pull harbor.example.internal/dockerhub/redhat/ubi10:10.3
Trying to pull harbor.example.internal/dockerhub/redhat/ubi10:10.3...
Getting image source signatures
Copying blob sha256:c3a51ec19ec49072b4c84d47ebcbc1ce8278991da5d6adddec4c4a7597fc5a01
Copying config sha256:0a3962d45be9b436f0f50b188e8626384f2e9b5f45ad73e66e68e4a04fd8e482
Writing manifest to image destination
0a3962d45be9b436f0f50b188e8626384f2e9b5f45ad73e66e68e4a04fd8e482
$ podman run --rm harbor.example.internal/dockerhub/redhat/ubi10:10.3 cat /etc/redhat-release
Red Hat Enterprise Linux release 10.3 (Coughlan)
```

## 27. 只允許單一 tag：同一個 image 的其他 tag 被擋


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/redhat/ubi10:latest 2>&1 | grep "not found"
```

**執行結果**

```output
$ podman pull harbor.example.internal/dockerhub/redhat/ubi10:latest 2>&1 | grep "not found"
time="2026-12-16T06:55:17Z" level=warning msg="Failed, retrying in 1s ... (1/3). Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi10:latest: reading manifest latest in harbor.example.internal/dockerhub/redhat/ubi10: unknown: artifact dockerhub/redhat/ubi10:latest not found"
time="2026-12-16T06:55:18Z" level=warning msg="Failed, retrying in 1s ... (2/3). Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi10:latest: reading manifest latest in harbor.example.internal/dockerhub/redhat/ubi10: unknown: artifact dockerhub/redhat/ubi10:latest not found"
time="2026-12-16T06:55:19Z" level=warning msg="Failed, retrying in 1s ... (3/3). Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi10:latest: reading manifest latest in harbor.example.internal/dockerhub/redhat/ubi10: unknown: artifact dockerhub/redhat/ubi10:latest not found"
Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi10:latest: reading manifest latest in harbor.example.internal/dockerhub/redhat/ubi10: unknown: artifact dockerhub/redhat/ubi10:latest not found
```

## 28. 白名單外的其他 image 被擋


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/redhat/ubi9:9.9 2>&1 | grep "not found"
```

**執行結果**

```output
$ podman pull harbor.example.internal/dockerhub/redhat/ubi9:9.9 2>&1 | grep "not found"
time="2026-12-16T06:55:20Z" level=warning msg="Failed, retrying in 1s ... (1/3). Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi9:9.9: reading manifest 9.9 in harbor.example.internal/dockerhub/redhat/ubi9: unknown: repository dockerhub/redhat/ubi9 not found"
time="2026-12-16T06:55:21Z" level=warning msg="Failed, retrying in 1s ... (2/3). Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi9:9.9: reading manifest 9.9 in harbor.example.internal/dockerhub/redhat/ubi9: unknown: repository dockerhub/redhat/ubi9 not found"
time="2026-12-16T06:55:22Z" level=warning msg="Failed, retrying in 1s ... (3/3). Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi9:9.9: reading manifest 9.9 in harbor.example.internal/dockerhub/redhat/ubi9: unknown: repository dockerhub/redhat/ubi9 not found"
Error: initializing source docker://harbor.example.internal/dockerhub/redhat/ubi9:9.9: reading manifest 9.9 in harbor.example.internal/dockerhub/redhat/ubi9: unknown: repository dockerhub/redhat/ubi9 not found
```

## 29. 省略 library/ 的寫法也拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/alpine:3.21
```

- Docker Hub 官方 image 的 `library/` 可以省略；白名單的 `(library/)?` 涵蓋兩種寫法

**執行結果**

```output
$ podman pull harbor.example.internal/dockerhub/alpine:3.21
Trying to pull harbor.example.internal/dockerhub/alpine:3.21...
Getting image source signatures
Copying blob sha256:871d48e9bf6b789a439a4a19c1e152009924d818e60f7c51e498573223cd7cda
Copying config sha256:e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
Writing manifest to image destination
e50d940e9d2c4d81e5b3506b2ed87bfc7e91267b36ff016eb4b4cb21c39a3331
```

## 30. 白名單內但 tag 不存在：也是 not found


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
podman pull harbor.example.internal/dockerhub/library/alpine:0.0-nonexistent 2>&1 | grep "not found"
```

- 訊息是 resource not found: ... tag 0.0-nonexistent not found，和被白名單擋下的 repository ... not found 不同
- 使用者回報 not found 時，先到 Docker Hub 確認 tag 存在，再檢查白名單

**執行結果**

```output
$ podman pull harbor.example.internal/dockerhub/library/alpine:0.0-nonexistent 2>&1 | grep "not found"
time="2026-12-16T06:55:25Z" level=warning msg="Failed, retrying in 1s ... (1/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/alpine:0.0-nonexistent: reading manifest 0.0-nonexistent in harbor.example.internal/dockerhub/library/alpine: unknown: resource not found: repo dockerhub/library/alpine, tag 0.0-nonexistent not found"
time="2026-12-16T06:55:27Z" level=warning msg="Failed, retrying in 1s ... (2/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/alpine:0.0-nonexistent: reading manifest 0.0-nonexistent in harbor.example.internal/dockerhub/library/alpine: unknown: resource not found: repo dockerhub/library/alpine, tag 0.0-nonexistent not found"
time="2026-12-16T06:55:29Z" level=warning msg="Failed, retrying in 1s ... (3/3). Error: initializing source docker://harbor.example.internal/dockerhub/library/alpine:0.0-nonexistent: reading manifest 0.0-nonexistent in harbor.example.internal/dockerhub/library/alpine: unknown: resource not found: repo dockerhub/library/alpine, tag 0.0-nonexistent not found"
Error: initializing source docker://harbor.example.internal/dockerhub/library/alpine:0.0-nonexistent: reading manifest 0.0-nonexistent in harbor.example.internal/dockerhub/library/alpine: unknown: resource not found: repo dockerhub/library/alpine, tag 0.0-nonexistent not found
```

## 31. 以 digest 拉取允許的 tag：拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
D=$(curl -s https://hub.docker.com/v2/repositories/redhat/ubi10/tags/10.3 | grep -o 'sha256:[0-9a-f]*' | tail -n 1)
podman pull harbor.example.internal/dockerhub/redhat/ubi10@$D
```

- `D`：Docker Hub 上 redhat/ubi10:10.3 的 digest；Docker Hub 回應中最後一個 sha256 是整個 tag 的 digest

**執行結果**

```output
$ D=$(curl -s https://hub.docker.com/v2/repositories/redhat/ubi10/tags/10.3 | grep -o 'sha256:[0-9a-f]*' | tail -n 1)
$ podman pull harbor.example.internal/dockerhub/redhat/ubi10@$D
Trying to pull harbor.example.internal/dockerhub/redhat/ubi10@sha256:0edef6e6b251ed736c36d5d323c8032feddda439a6159a68ff5e6400e04394b8...
Getting image source signatures
Copying blob sha256:c3a51ec19ec49072b4c84d47ebcbc1ce8278991da5d6adddec4c4a7597fc5a01
Copying config sha256:0a3962d45be9b436f0f50b188e8626384f2e9b5f45ad73e66e68e4a04fd8e482
Writing manifest to image destination
0a3962d45be9b436f0f50b188e8626384f2e9b5f45ad73e66e68e4a04fd8e482
```

## 32. 已知限制：知道其他版本的 digest 時，同一個 image 的其他版本也拉得到


📍 **執行位置**：client（10.0.0.4），帳號 pulltest


```bash
D=$(curl -s https://hub.docker.com/v2/repositories/redhat/ubi10/tags/10.2 | grep -o 'sha256:[0-9a-f]*' | tail -n 1)
podman pull harbor.example.internal/dockerhub/redhat/ubi10@$D
```

- 白名單必須放行 `manifests/sha256:...`，拉取多平台 image 才會成功；Routing Rule 只看路徑，分不出 digest 屬於哪個 tag
- 需要嚴格限制版本時，改用 Harbor 一般專案，由管理員複製允許的 image

**執行結果**

```output
$ D=$(curl -s https://hub.docker.com/v2/repositories/redhat/ubi10/tags/10.2 | grep -o 'sha256:[0-9a-f]*' | tail -n 1)
$ podman pull harbor.example.internal/dockerhub/redhat/ubi10@$D
Trying to pull harbor.example.internal/dockerhub/redhat/ubi10@sha256:65201965dbdf33aecf3796ba454684be29083708fadb6335507b86a56d2df06c...
Getting image source signatures
Copying blob sha256:5bae8acd68bd202103786138072a2ea031f40eb5b0fa68a6926d302e1de82daa
Copying config sha256:d4b8663e3275812dd512b7f9536aca4a41d58567c6ea93a9ba86e362e0bc7532
Writing manifest to image destination
d4b8663e3275812dd512b7f9536aca4a41d58567c6ea93a9ba86e362e0bc7532
```

## 33. 刪除測試帳號 pulltest，讓 client 回到原狀


📍 **執行位置**：client（10.0.0.4），有 sudo 權限的管理帳號


```bash
sudo loginctl disable-linger pulltest
sudo loginctl terminate-user pulltest
sleep 5
sudo userdel -r pulltest
```

- `disable-linger`：關閉第 1 步開啟的 user session 常駐
- `terminate-user`：結束 pulltest 還在執行的程式（例如 podman 的背景程式），否則 userdel 會失敗；程式在背景結束，所以等 5 秒
- `userdel -r`：連同家目錄（Root CA、登入資訊、robot 密碼、image）一起刪除

**執行結果**

```output
$ sudo loginctl disable-linger pulltest
$ sudo loginctl terminate-user pulltest
$ sleep 5
$ sudo userdel -r pulltest
userdel: pulltest mail spool (/var/mail/pulltest) not found
```
