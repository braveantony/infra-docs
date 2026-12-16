---
title: "第 12 章 限制可拉取的 Docker Hub image"
sidebar_position: 12
---

# 第 12 章　限制可拉取的 Docker Hub image

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本章以網頁操作。編號步驟對應截圖上的紅框「步驟N」；截圖來自驗證時以無頭瀏覽器實際照本章步驟點選建立的錄影存證（`ui-shots/nexus-12-gui.js`），最後一步的指令與錄影執行的指令檔相同（`nexus/steps/12-allowlist.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 以 admin 登入 Nexus 網頁並進入管理介面


用瀏覽器開啟 `https://nexus.example.internal`；第 11 章開放匿名讀取後，首頁不再直接顯示登入表單。

1. 按右上角 Log In
2. Username 輸入 <u><strong>admin</strong></u>
3. Password 輸入 admin 密碼（第 7 章設定）
4. 按 Log in
5. 按右上角 Switch to Classic UI
6. 按 Use Classic UI
7. 按左側選單的齒輪圖示（Settings）

![首頁開放匿名瀏覽，從右上角登入](./img/nexus-12-1-a-home.png)

*畫面：首頁開放匿名瀏覽，從右上角登入*

![以 admin 登入](./img/nexus-12-1-b-login.png)

*畫面：以 admin 登入*

![切換到 Classic UI](./img/nexus-12-1-c-classic.png)

*畫面：切換到 Classic UI*

![確認使用 Classic UI](./img/nexus-12-1-d-classic.png)

*畫面：確認使用 Classic UI*

![進入管理介面](./img/nexus-12-1-e-settings.png)

*畫面：進入管理介面*

## 2. 建立白名單，列出 Client 可以拉取的 Docker Hub image


規則 dockerhub-allowlist 使用 Allow 模式：路徑符合任一個 Matcher 才能經 dockerhub-proxy 下載，其他一律拒絕。


Matcher 是正規表示式，比對 Harbor 向 Nexus 要求的路徑 /v2/&lt;image>/...：


- `^/v2/$`：Harbor 檢查連線用


- `^/v2/(library/)?alpine/.*`：alpine 的所有 tag；`(library/)?` 涵蓋 Client 省略 `library/` 的寫法


- `^/v2/(library/)?busybox/.*`：busybox 的所有 tag


- `^/v2/redhat/ubi10/manifests/(10\.3|sha256:[0-9a-f]{64})$`：redhat/ubi10 只允許 tag 10.3；`sha256:` 是拉取時依 digest 取得各平台的 manifest


- `^/v2/redhat/ubi10/blobs/sha256:[0-9a-f]{64}$`：redhat/ubi10 的 image 層

1. 左側選單 Repository 底下點 Routing Rules
2. 按 Create Routing Rule
3. Name 輸入 <u><strong>dockerhub&#45;allowlist</strong></u>
4. Description 輸入 <u><strong>Docker Hub images clients may pull</strong></u>
5. Mode 選 <u><strong>Allow</strong></u>
6. 第 1 個 Matcher 輸入 <u><strong>&#94;&#47;v2&#47;&#36;</strong></u>
7. 按 Add Another Matcher，第 2 個輸入 <u><strong>&#94;&#47;v2&#47;&#40;library&#47;&#41;&#63;alpine&#47;&#46;&#42;</strong></u>
8. 按 Add Another Matcher，第 3 個輸入 <u><strong>&#94;&#47;v2&#47;&#40;library&#47;&#41;&#63;busybox&#47;&#46;&#42;</strong></u>
9. 按 Add Another Matcher，第 4 個輸入 <u><strong>&#94;&#47;v2&#47;redhat&#47;ubi10&#47;manifests&#47;&#40;10&#92;&#46;3&#124;sha256&#58;&#91;0&#45;9a&#45;f&#93;&#123;64&#125;&#41;&#36;</strong></u>
10. 按 Add Another Matcher，第 5 個輸入 <u><strong>&#94;&#47;v2&#47;redhat&#47;ubi10&#47;blobs&#47;sha256&#58;&#91;0&#45;9a&#45;f&#93;&#123;64&#125;&#36;</strong></u>
11. 按 Create Routing Rule

![進入 Routing Rules](./img/nexus-12-2-a-nav.png)

*畫面：進入 Routing Rules*

![白名單 dockerhub-allowlist：Allow 模式與 5 個 Matcher](./img/nexus-12-2-b-form.png)

*畫面：白名單 dockerhub-allowlist：Allow 模式與 5 個 Matcher*

## 3. 把白名單套用到 Docker Hub proxy 儲存庫


Docker Hub token 不用重新輸入，儲存時保持不變。

1. 左側選單 Repository 底下點 Repositories
2. 點 dockerhub-proxy
3. Routing Rule 選 <u><strong>dockerhub&#45;allowlist</strong></u>
4. 按 Save

![進入儲存庫列表](./img/nexus-12-3-a-nav.png)

*畫面：進入儲存庫列表*

![dockerhub-proxy 套用白名單](./img/nexus-12-3-b-rule.png)

*畫面：dockerhub-proxy 套用白名單*

## 4. 驗證白名單：允許的 image 拿得到，其他的一律拒絕

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
U=https://nexus.example.internal
A() {
  curl -s \
    -K <(printf 'user = "admin:%s"\n' "$(podman secret inspect --showsecret --format '{{.SecretData}}' nexus-admin | sed -n 's/^  password: //p' | base64 -d)") \
    --cacert ~/root_ca.crt "$@"
}
A $U/service/rest/v1/routing-rules/dockerhub-allowlist | jq -c '{mode, matchers}'
A $U/service/rest/v1/repositories/docker/proxy/dockerhub-proxy | jq -c '{routingRuleName}'
M() {
  curl -s -I \
    -K <(printf 'user = "harbor-pull:%s"\n' "$(podman secret inspect --showsecret --format '{{.SecretData}}' nexus-harbor-pull | sed -n 's/^  password: //p' | base64 -d)") \
    --cacert ~/root_ca.crt -o /dev/null -w "%{http_code}  $1:$2\n" \
    -H 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json' \
    https://dockerhub.nexus.example.internal/v2/$1/manifests/$2
}
R=$(M library/alpine 3.21; M alpine 3.21; M library/busybox 1.36.1; M redhat/ubi10 10.3; M redhat/ubi10 latest; M redhat/ubi10 10.2; M library/nginx 1.27-alpine)
echo "$R"
[ "$(awk '{print $1}' <<<"$R" | tr '\n' ' ')" = "200 200 200 200 403 403 403 " ] \
  && echo "PASS: allowlist lets alpine, busybox and ubi10:10.3 through and blocks the rest"
```

- `M <image> <tag>`：以 Harbor 使用的 harbor-pull 帳號查詢 manifest，只看 HTTP 狀態碼
- 200：白名單允許；403：被白名單擋下，經 Harbor 拉取時 Client 看到的是 not found
- `redhat/ubi10:latest` 與 `10.2` 是對照組：同一個 image，tag 不在白名單就拿不到
