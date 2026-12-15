---
title: "第 11 章 Client 經 Harbor proxy cache 拉取 Docker Hub 映像檔"
sidebar_position: 11
---

# 第 11 章　Client 經 Harbor proxy cache 拉取 Docker Hub 映像檔

:::info 執行位置
主機 `10.0.0.3`，身分 `ops`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/11-client-pull.sh`）。
:::

## 1. 設定 rootless podman 需要的環境變數

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
```

- `XDG_RUNTIME_DIR`：podman 把登入資訊存在 `$XDG_RUNTIME_DIR/containers/auth.json`；以 `sudo -iu` 切換帳號時不會自動設定

## 2. 信任簽發 Harbor 憑證的內部 Root CA

```bash
mkdir -p ~/.config/containers/certs.d/harbor.example.internal
install -m 0644 ~/harbor-client/root_ca.crt ~/.config/containers/certs.d/harbor.example.internal/ca.crt
openssl x509 -in ~/.config/containers/certs.d/harbor.example.internal/ca.crt -noout -subject -fingerprint -sha256
```

- `~/.config/containers/certs.d/<主機名稱>/ca.crt`：rootless podman 連這台 registry 時額外信任的 CA，只影響這個帳號、這個主機名稱
- root 執行的 podman 用 `/etc/containers/certs.d/<主機名稱>/ca.crt`；docker 用 `/etc/docker/certs.d/<主機名稱>/ca.crt`
- `openssl x509 ... -fingerprint -sha256`：顯示 Root CA 指紋，可與 Step CA 第 2 章的 Root CA 指紋比對

## 3. 以 robot 帳號登入 Harbor

```bash
podman login -u 'robot$dockerhub+client-pull' --password-stdin harbor.example.internal < ~/harbor-client/robot-client-pull
podman login --get-login harbor.example.internal
```

- `-u 'robot$dockerhub+client-pull'`：第 10 章建立的唯讀 robot 帳號；名稱含 `$`，要用單引號
- `--password-stdin < 檔案`：密碼從檔案讀入，不出現在指令列與畫面
- `--get-login`：顯示目前登入的帳號

## 4. 經 proxy cache 拉取 Docker Hub 官方映像檔並執行

```bash
podman rmi -i harbor.example.internal/dockerhub/library/alpine:3.21 >/dev/null
podman pull harbor.example.internal/dockerhub/library/alpine:3.21
V=$(podman run --rm harbor.example.internal/dockerhub/library/alpine:3.21 cat /etc/alpine-release); echo "alpine-release=$V"
[[ $V == 3.21.* ]] && echo "PASS: client pulled docker.io/library/alpine:3.21 through Harbor and ran it"
```

- `harbor.example.internal/dockerhub/library/alpine:3.21`：對應 Docker Hub 的 `docker.io/library/alpine:3.21`；寫法是 `<Harbor>/dockerhub/<Docker Hub 上的路徑>`
- `library/`：Docker Hub 官方映像檔的路徑前綴，平常 `docker pull alpine` 會自動補上，經 Harbor 拉取時要自己寫
- 非官方映像檔照原路徑，例如 `docker.io/grafana/grafana:11.4.0` 寫成 `harbor.example.internal/dockerhub/grafana/grafana:11.4.0`
- `podman rmi -i`：先刪除本機副本，確保這次真的從 Harbor 下載；`-i` 表示本機沒有也不算錯誤
- 第一次拉取時 Harbor 與 Nexus 都還沒有快取，會由 Nexus 向 Docker Hub 下載，之後兩邊都留有快取

## 5. 對照組：robot 帳號只能拉取，推送映像檔必須被拒絕

```bash
podman tag harbor.example.internal/dockerhub/library/alpine:3.21 harbor.example.internal/library/alpine:robot-push-test
E=$(podman push harbor.example.internal/library/alpine:robot-push-test 2>&1 | tail -n 1 || true); echo "$E"
podman rmi -i harbor.example.internal/library/alpine:robot-push-test >/dev/null
grep -qiE 'unauthorized|denied|forbidden' <<<"$E" && echo "PASS: robot account cannot push"
```

- `podman tag ... library/alpine:robot-push-test`：把映像檔加上 library 專案的名稱，試著推送到 Harbor
- `|| true`：推送失敗是預期結果，不讓指令中止
- `unauthorized|denied|forbidden`：Harbor 拒絕推送時的錯誤訊息
- `podman rmi -i`：刪除測試用的標籤

## 6. 用完登出，刪除本機的登入資訊

```bash
podman logout harbor.example.internal
```

- `podman logout`：從 `auth.json` 移除這台 Harbor 的登入資訊；`XDG_RUNTIME_DIR` 在登出系統或重新開機後也會清空
