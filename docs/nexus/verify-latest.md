---
title: 驗證 latest 多久更新
sidebar_position: 97
---

# 驗證 latest 多久更新

照這一頁複製貼上，就能自己看到 Docker Hub 換版後什麼時候才拉得到新版，以及怎麼馬上拿到。原因的說明在〈[關於 latest 與更新時間](../harbor/about-latest.md)〉。

內容分成兩部分，可以只做其中一個：

- **測試環境**：前置作業、驗證項目、清理三段，約 5 分鐘。Docker Hub 什麼時候換版，我們沒辦法控制，所以架一個假的 Docker Hub，由你自己換版。不會碰到正式環境。
- **[正式環境](#在正式環境觀察)**：約 2 分鐘。只拉取 image 和查看紀錄，不改任何設定。

指令下方的「執行結果」是實際執行的輸出，讓你和自己的畫面對照。ID 和版本的最後一碼可能不同。

## 前置作業

準備一台裝了 Docker、連得到 Docker Hub 的主機，或自己的電腦，要有 3 GB 以上的可用記憶體。

- Linux 主機：先執行 `sudo -i` 切換成 root。
- 從頭到尾使用同一個終端機。

完成後會有兩個測試用的 container：

- `lab-hub`：假的 Docker Hub。
- `lab-nexus`：測試用 Nexus，裡面有兩個 proxy 儲存庫。`hub-1min` 把答案記住 1 分鐘，`hub-1440min` 和正式環境一樣記住 1440 分鐘，也就是 24 小時。

### 1. 建立測試用的目錄與網路

<!-- run: nexus/verify/v17-latest-diy-lab.sh 1.1 -->

```bash
mkdir -m 700 ~/latest-lab
cd ~/latest-lab
docker network create latest-lab
```

- `~/latest-lab`：放這次的設定檔，最後會整個刪除
- `docker network create`：讓兩個測試用的 container 用名稱找到對方

**執行結果**

```output
18765e2489e3e0e6785c92d84ef722b5e26215ae28c156c1299e8c9fa9dd4608
```

<!-- end run -->

### 2. 啟動假的 Docker Hub

<!-- run: nexus/verify/v17-latest-diy-lab.sh 1.2 -->

```bash
docker run -q -d --name lab-hub --network latest-lab \
  -p 127.0.0.1:15000:5000 registry:3
```

- `registry:3`：官方的 image 倉庫程式，裡面放哪一版由你決定
- `127.0.0.1:`：只有這台主機連得到

**執行結果**

```output
adbafefdb10d3d4c9870061367e01c10832fed01e98c72574053d0852995bc9e
```

<!-- end run -->

### 3. 啟動測試用 Nexus

<!-- run: nexus/verify/v17-latest-diy-lab.sh 1.3 -->

```bash
docker run -q -d --name lab-nexus --network latest-lab \
  -p 127.0.0.1:18081:8081 sonatype/nexus3:3.99.2
```

- `3.99.2`：和正式環境相同的版本

**執行結果**

```output
aa5a8a5a692d087a6c3b9a4d8709fce43e3bf8a09aebf87fc7ebe943e0cb860f
```

<!-- end run -->

### 4. 等 Nexus 啟動完成

<!-- run: nexus/verify/v17-latest-diy-lab.sh 1.4 -->

```bash
curl -s -f -o /dev/null --retry 60 --retry-delay 3 --retry-all-errors \
  http://127.0.0.1:18081/service/rest/v1/status/writable \
  && echo "Nexus 已啟動"
```

- `--retry 60 --retry-delay 3`：每 3 秒試一次，最多 60 次；通常半分鐘左右會好

**執行結果**

```output
Nexus 已啟動
```

<!-- end run -->

### 5. 取得測試用 Nexus 的管理員帳密

<!-- run: nexus/verify/v17-latest-diy-lab.sh 1.5 -->

```bash
docker exec lab-nexus sed 's/.*/user = "admin:&"/' \
  /nexus-data/admin.password > nexus-login
NEXUS=http://127.0.0.1:18081/service/rest/v1
```

- `nexus-login`：Nexus 第一次啟動時產生的隨機密碼，存成檔案給後面的 `curl -K` 使用，不會顯示在畫面上
- `NEXUS`：Nexus 的 API 網址；中途換過終端機時，先回到 `~/latest-lab` 再執行一次這一行

**執行結果**：指令沒有輸出，全部成功結束。

<!-- end run -->

### 6. 同意 Nexus 的授權條款

<!-- run: nexus/verify/v17-latest-diy-lab.sh 1.6 -->

```bash
curl -s -K nexus-login $NEXUS/system/eula \
  | sed 's/"accepted" : false/"accepted" : true/' > eula.json
curl -s -K nexus-login -w 'HTTP %{http_code}\n' \
  -H 'Content-Type: application/json' -d @eula.json $NEXUS/system/eula
```

- 條款全文在 `https://links.sonatype.com/products/nxrm/ce-eula`；沒有同意之前，Nexus 不提供 image
- `HTTP 204`：設定成功

**執行結果**

```output
HTTP 204
```

<!-- end run -->

### 7. 開放測試用 Nexus 的連線與拉取

<!-- run: nexus/verify/v17-latest-diy-lab.sh 1.7 -->

```bash
curl -s -K nexus-login -o /dev/null -w 'HTTP %{http_code}\n' \
  -H 'Content-Type: application/json' -X PUT \
  -d '{"enabled": true, "allowedIPs": [], "allowedDomains": ["lab-hub"]}' \
  $NEXUS/security/ssrf-protection
curl -s -K nexus-login -o /dev/null -w 'HTTP %{http_code}\n' \
  -H 'Content-Type: application/json' -X PUT \
  -d '["NexusAuthenticatingRealm", "DockerToken"]' \
  $NEXUS/security/realms/active
curl -s -K nexus-login -o /dev/null -w 'HTTP %{http_code}\n' \
  -H 'Content-Type: application/json' -X PUT \
  -d '{"enabled": true}' \
  $NEXUS/security/anonymous
```

- 第一個指令：Nexus 預設不連內部網路的位址，這裡只放行 `lab-hub`
- 後兩個指令：開放不登入就能拉取，省去 `docker login`；只適合測試環境，正式環境拉取 Docker Hub image 要帳號密碼
- `HTTP 200` 或 `HTTP 204`：設定成功

**執行結果**

```output
HTTP 200
HTTP 204
HTTP 200
```

<!-- end run -->

### 8. 建立兩個 proxy 儲存庫

兩個儲存庫只差在名稱和 Maximum metadata age，也就是 Nexus 把「這個 tag 現在是哪一版」的答案記住多久。

<!-- run: nexus/verify/v17-latest-diy-lab.sh 1.8 -->

```bash
cat > hub-1min.json <<'JSON'
{
  "name": "hub-1min",
  "online": true,
  "storage": {"blobStoreName": "default", "strictContentTypeValidation": true},
  "proxy": {
    "remoteUrl": "http://lab-hub:5000",
    "contentMaxAge": 1440,
    "metadataMaxAge": 1
  },
  "negativeCache": {"enabled": true, "timeToLive": 1440},
  "httpClient": {"blocked": false, "autoBlock": true},
  "docker": {"v1Enabled": false, "forceBasicAuth": false, "pathEnabled": true},
  "dockerProxy": {"indexType": "REGISTRY"}
}
JSON
sed -e 's/hub-1min/hub-1440min/' \
  -e 's/"metadataMaxAge": 1$/"metadataMaxAge": 1440/' \
  hub-1min.json > hub-1440min.json
curl -s -K nexus-login -w 'HTTP %{http_code}\n' \
  -H 'Content-Type: application/json' -d @hub-1min.json \
  $NEXUS/repositories/docker/proxy
curl -s -K nexus-login -w 'HTTP %{http_code}\n' \
  -H 'Content-Type: application/json' -d @hub-1440min.json \
  $NEXUS/repositories/docker/proxy
```

- `metadataMaxAge`：就是網頁上的 Maximum metadata age，單位是分鐘。`hub-1min` 記住 1 分鐘，`hub-1440min` 和正式環境一樣記住 1440 分鐘
- `contentMaxAge`：就是 Maximum component age，兩個都是 1440
- `HTTP 201`：建立成功

**執行結果**

```output
HTTP 201
HTTP 201
```

<!-- end run -->

## 驗證項目

### 1. 在假的 Docker Hub 發布舊版

<!-- run: nexus/verify/v17-latest-diy-lab.sh 2.1 -->

```bash
docker pull -q alpine:3.20
docker pull -q alpine:3.21
docker tag alpine:3.20 127.0.0.1:15000/app:latest
docker push -q 127.0.0.1:15000/app:latest > /dev/null
```

- 這裡用 alpine 3.20 當舊版、3.21 當新版，名稱都是 `app:latest`

**執行結果**

```output
docker.io/library/alpine:3.20
docker.io/library/alpine:3.21
```

<!-- end run -->

### 2. 上游換成新版後馬上拉取

先拉取一次，讓 Nexus 記住舊版，再把上游換成新版，馬上重新拉取。上游就是 Nexus 去問的對象，這裡是假的 Docker Hub。

<!-- run: nexus/verify/v17-latest-diy-lab.sh 2.2 -->

```bash
echo "換版前"
docker run -q --rm --pull always \
  127.0.0.1:18081/hub-1min/app:latest cat /etc/alpine-release
docker run -q --rm --pull always \
  127.0.0.1:18081/hub-1440min/app:latest cat /etc/alpine-release
docker tag alpine:3.21 127.0.0.1:15000/app:latest
docker push -q 127.0.0.1:15000/app:latest > /dev/null
echo "換版後"
docker run -q --rm --pull always \
  127.0.0.1:18081/hub-1min/app:latest cat /etc/alpine-release
docker run -q --rm --pull always \
  127.0.0.1:18081/hub-1440min/app:latest cat /etc/alpine-release
```

- `--pull always`：每次都重新拉取，不直接用本機的 image
- `cat /etc/alpine-release`：顯示拿到的是哪一版

**執行結果**

```output
換版前
3.20.10
3.20.10
換版後
3.20.10
3.20.10
```

<!-- end run -->

「換版前」和「換版後」底下的兩個版本，依序來自 `hub-1min` 和 `hub-1440min`。

**代表什麼**：上游已經換成 3.21，但兩個儲存庫都還是給 3.20。Nexus 用的是記住的答案，沒有去問上游。

### 3. 確認上游已經是新版

<!-- run: nexus/verify/v17-latest-diy-lab.sh 2.3 -->

```bash
docker run -q --rm --pull always \
  127.0.0.1:15000/app:latest cat /etc/alpine-release
```

- `127.0.0.1:15000`：不經過 Nexus，直接問假的 Docker Hub

**執行結果**

```output
3.21.10
```

<!-- end run -->

**代表什麼**：上游確實換版了，上一步拿到舊版是因為 Nexus。

### 4. 等 1 分鐘後直接執行

<!-- run: nexus/verify/v17-latest-diy-lab.sh 2.4 -->

```bash
sleep 60
docker run -q --rm \
  127.0.0.1:18081/hub-1min/app:latest cat /etc/alpine-release
```

- `sleep 60`：等 60 秒，這段時間畫面不會動
- 這次沒有 `--pull always`

**執行結果**

```output
3.20.10
```

<!-- end run -->

**代表什麼**：就算時間到了，`docker run` 發現本機已有 image，還是直接拿來用。要拿到新版，得先重新拉取。

### 5. 重新拉取

<!-- run: nexus/verify/v17-latest-diy-lab.sh 2.5 -->

```bash
docker run -q --rm --pull always \
  127.0.0.1:18081/hub-1min/app:latest cat /etc/alpine-release
docker run -q --rm --pull always \
  127.0.0.1:18081/hub-1440min/app:latest cat /etc/alpine-release
```

**執行結果**

```output
3.21.10
3.20.10
```

<!-- end run -->

**代表什麼**：第一行的 `hub-1min` 過了 1 分鐘，重新問上游，拿到 3.21。第二行的 `hub-1440min` 還沒到 1440 分鐘，仍然是 3.20。兩者只差在 Maximum metadata age，所以決定多久更新的就是它。

### 6. 清除 Nexus 記住的答案後拉取

<!-- run: nexus/verify/v17-latest-diy-lab.sh 2.6 -->

```bash
curl -s -K nexus-login -w 'HTTP %{http_code}\n' -X POST \
  $NEXUS/repositories/hub-1440min/invalidate-cache
docker run -q --rm --pull always \
  127.0.0.1:18081/hub-1440min/app:latest cat /etc/alpine-release
```

- `invalidate-cache`：和網頁上的 Invalidate cache 按鈕是同一個功能

**執行結果**

```output
HTTP 204
3.21.10
```

<!-- end run -->

**代表什麼**：清除之後，`hub-1440min` 不用等 24 小時，馬上拿到 3.21。正式環境要這樣做時，照 [Nexus 維運](./operations.md#立即取得-docker-hub-的新版)的步驟在網頁上按。

## 清理

### 1. 移除測試用的 container 與網路

<!-- run: nexus/verify/v17-latest-diy-lab.sh 3.1 -->

```bash
docker rm -f -v lab-hub lab-nexus
docker network rm latest-lab
```

- `-v`：連同測試用 Nexus 的資料一起刪除

**執行結果**

```output
lab-hub
lab-nexus
latest-lab
```

<!-- end run -->

### 2. 刪除測試用的 image 與目錄

<!-- run: nexus/verify/v17-latest-diy-lab.sh 3.2 -->

```bash
docker rmi 127.0.0.1:15000/app:latest \
  127.0.0.1:18081/hub-1min/app:latest \
  127.0.0.1:18081/hub-1440min/app:latest > /dev/null
docker rmi alpine:3.20 alpine:3.21 registry:3 \
  sonatype/nexus3:3.99.2 > /dev/null
cd ~
rm -rf ~/latest-lab
```

- 第二個 `docker rmi`：如果這些 image 你原本就在用，就不要刪

**執行結果**：指令沒有輸出，全部成功結束。

<!-- end run -->

## 在正式環境觀察

:::caution 範例值
這一段的主機名稱、IP 是範例值，請換成你環境的實際值。
:::

### 1. 查看 Nexus 記住答案的時間

📍 **執行位置**：瀏覽器

先依[第 12 章](./12-allowlist.md)第 1 步登入 Nexus 並進入管理介面。只查看，不要修改：

1. 左側選單 Repository 底下點 Repositories
2. 點 dockerhub-proxy
3. 往下捲到 Proxy 區塊，查看 Maximum metadata age，也就是圖中標示步驟15 的欄位

![dockerhub-proxy 的 Proxy 區塊](./img/nexus-10-3-d-proxy.png)

*畫面：dockerhub-proxy 的 Proxy 區塊，取自第 10 章的建立過程*

目前是 1440 分鐘，所以最多可能晚 24 小時才拿到新版。

### 2. 登入 Harbor

📍 **執行位置**：client，照 [Harbor 第 11 章](../harbor/11-client-pull.md)設定過的帳號

<!-- run: nexus/verify/v18a-latest-client-pull.sh 1 -->

```bash
podman login --password-stdin -u 'robot$dockerhub+client-pull' \
  harbor.example.internal < ~/harbor-client/robot-client-pull
```

- robot 密碼檔由管理員交付，見 Harbor 手冊第 11 章第 3 步

**執行結果**

```output
Login Succeeded!
```

<!-- end run -->

### 3. 拉取同一個 image 兩次

📍 **執行位置**：和上一步相同

<!-- run: nexus/verify/v18a-latest-client-pull.sh 2 -->

```bash
podman pull -q harbor.example.internal/dockerhub/library/alpine:3.18
podman pull -q harbor.example.internal/dockerhub/library/alpine:3.18
```

- `3.18`：要選 24 小時內沒有人拉過的版本，第一次才會上網問

**執行結果**

```output
802c91d5298192c0f3a08101aeb5f9ade2992e22c9e27fa8b88eab82602550d0
802c91d5298192c0f3a08101aeb5f9ade2992e22c9e27fa8b88eab82602550d0
```

<!-- end run -->

### 4. 查看 Nexus 回答花了多久

📍 **執行位置**：Nexus 主機 `10.0.0.72`，先執行 `sudo -iu nexus` 切換成 `nexus` 帳號

<!-- run: nexus/verify/v18b-latest-request-log.sh 1 -->

```bash
podman exec nexus-nexus grep 'HEAD .*library/alpine/manifests/3.18 ' \
  /nexus-data/log/request.log | tail -n 2
```

- `HEAD .../manifests/3.18`：Harbor 在問「`3.18` 現在是哪一版」
- `tail -n 2`：只看最後兩筆，也就是剛才的兩次拉取

**執行結果**

```output
10.89.0.2 - harbor-pull [22/Dec/2026:05:55:47 +0000] "HEAD /repository/dockerhub-proxy/v2/library/alpine/manifests/3.18 HTTP/1.1" 200 - 0 1244 "harbor-registry-client" [qtp1065183472-39]
10.89.0.2 - harbor-pull [22/Dec/2026:05:55:47 +0000] "HEAD /repository/dockerhub-proxy/v2/library/alpine/manifests/3.18 HTTP/1.1" 200 - 0 1 "harbor-registry-client" [qtp1065183472-39]
```

<!-- end run -->

看 `200 - 0` 後面的數字，那是 Nexus 回答花的毫秒數：

- **第一筆 1000 毫秒左右或更久**：Nexus 沒有可用的答案，上網問了 Docker Hub。
- **第二筆不到 100 毫秒**：Nexus 用記住的答案，沒有上網。接下來 24 小時內再拉都是這樣。
- **第一筆也不到 100 毫秒**：24 小時內有人拉過這個版本。把 `3.18` 換成別的版本，例如 `3.17`，從上一步重做。

紀錄裡的時間是 UTC，加 8 小時才是台灣時間。

### 5. 登出 Harbor

📍 **執行位置**：和第 3 步相同

<!-- run: nexus/verify/v18a-latest-client-pull.sh 3 -->

```bash
podman logout harbor.example.internal
```

**執行結果**

```output
Removed login credentials for harbor.example.internal
```

<!-- end run -->

## 測試環境和正式環境的差別

- 測試環境用 1 分鐘代替 1440 分鐘，不用真的等 24 小時。Nexus 版本相同。
- 測試環境直接向 Nexus 拉取，沒有架 Harbor。正式環境的 Harbor 每次拉取都會問 Nexus，所以第 4 步看得到兩筆紀錄。
- 沒有在正式環境等到 Docker Hub 真的換版，因為換版時間不是我們能決定的。
