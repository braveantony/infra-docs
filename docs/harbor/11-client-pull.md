---
title: "第 11 章 Client 拉取 Docker Hub image"
sidebar_position: 11
---

# 第 11 章　Client 拉取 Docker Hub image

:::info 執行位置
主機 `10.0.0.3`，身分 `ops`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/11-client-pull.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 設定之後各步驟共用的變數

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
R=harbor.example.internal
IMG=$R/dockerhub/library/alpine:3.21
```

- `XDG_RUNTIME_DIR`：podman 把登入資訊存在這個目錄；以 `sudo -iu` 切換帳號時不會自動設定
- `R`：Harbor 的主機名稱
- `IMG`：對應 Docker Hub 的 `docker.io/library/alpine:3.21`，寫法是 `<Harbor>/dockerhub/<Docker Hub 上的路徑>`
- `library/`：官方 image 的路徑前綴，`docker pull alpine` 會自動補上，經 Harbor 拉取時要自己寫
- 非官方 image 照原路徑，例如 `redhat/ubi10:10.3` 寫成 `$R/dockerhub/redhat/ubi10:10.3`
- 只拉得到 Nexus 白名單內的 image（Nexus 手冊第 12 章），其他會出現 not found

## 2. 從 Harbor 下載內部 Root CA，核對指紋後設為信任

```bash
FP=83:55:0A:D9:82:32:21:5A:7E:60:21:29:3B:6B:C2:C8:EF:5C:38:C5:C7:AC:39:27:B1:ED:2C:BF:71:DC:FE:B0
mkdir -p -m 700 ~/harbor-client
curl -sSk https://$R/api/v2.0/systeminfo/getcert -o ~/harbor-client/root_ca.crt
openssl x509 -in ~/harbor-client/root_ca.crt -noout -fingerprint -sha256 \
  | grep "=$FP$" || { echo "指紋不符，不信任"; exit 1; }
install -D -m 0644 ~/harbor-client/root_ca.crt ~/.config/containers/certs.d/$R/ca.crt
```

- `mkdir -p -m 700 ~/harbor-client`：存放 Root CA 與 robot 密碼的目錄，只有自己可讀；乾淨的主機上還沒有這個目錄
- `FP`：管理員提供的 Root CA 指紋（第 10 章第 5 步輸出），要從可信的管道取得
- `curl -k`：這時還不信任 Root CA，只能不驗證憑證下載，所以要核對指紋
- `grep "=$FP$" || { ...; exit 1; }`：指紋不同就中止，不設為信任
- `~/.config/containers/certs.d/<主機名稱>/ca.crt`：rootless podman 連這台 registry 時信任的 CA
- root 的 podman 用 `/etc/containers/certs.d/`，docker 用 `/etc/docker/certs.d/`；其他工具見附錄 B

## 3. 以唯讀的 robot 帳號登入 Harbor


robot 密碼由管理員以第 10 章第 6 步交付到這台主機的 ~/harbor-client/robot-client-pull


```bash
[ -s ~/harbor-client/robot-client-pull ] || { echo "沒有 robot 密碼檔，請管理員先做第 10 章第 6 步"; exit 1; }
podman login --password-stdin -u 'robot$dockerhub+client-pull' $R \
  < ~/harbor-client/robot-client-pull
podman login --get-login $R
```

- `[ -s ... ] || { ...; exit 1; }`：密碼檔不存在或是空的就中止，並說明要找誰
- `-u 'robot$dockerhub+client-pull'`：第 10 章建立的 robot 帳號；名稱含 `$`，要用單引號
- `--password-stdin <`：密碼從檔案讀入，不出現在指令列與畫面
- 登入時 podman 以第 2 步的 Root CA 驗證 Harbor 憑證，驗證失敗就無法登入
- `--get-login`：顯示目前登入的帳號

## 4. 經 proxy cache 拉取 Docker Hub image 並執行

```bash
podman rmi -i $IMG >/dev/null
podman pull $IMG
V=$(podman run --rm $IMG cat /etc/alpine-release); echo "alpine-release=$V"
[[ $V == 3.21.* ]] && echo "PASS: pulled alpine:3.21 from Docker Hub through Harbor and ran it"
```

- `podman rmi -i`：先刪除本機副本，確保這次真的從 Harbor 下載；`-i` 表示本機沒有也不算錯誤
- 第一次拉取時 Harbor 與 Nexus 都還沒有快取，由 Nexus 向 Docker Hub 下載，之後兩邊都留有快取

## 5. 對照組：robot 帳號只能拉取，推送必須被拒絕

```bash
podman tag $IMG $R/library/alpine:push-test
E=$(podman push $R/library/alpine:push-test 2>&1 | tail -n 1 || true); echo "$E"
podman rmi -i $R/library/alpine:push-test >/dev/null
grep -qiE 'unauthorized|denied' <<<"$E" && echo "PASS: robot account cannot push"
```

- `podman tag`：把 image 加上 library 專案的名稱，試著推送
- `|| true`：推送失敗是預期結果，不讓指令中止
- `unauthorized|denied`：Harbor 拒絕推送時的錯誤訊息

## 6. 用完登出

```bash
podman logout $R
```

- `podman logout`：刪除本機儲存的登入資訊
