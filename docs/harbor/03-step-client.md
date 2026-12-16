---
title: "第 3 章 設定 step 用戶端並信任 Root CA"
sidebar_position: 3
---

# 第 3 章　設定 step 用戶端並信任 Root CA

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/03-step-client.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 建立憑證續簽專用的系統帳號

```bash
id step-renewer >/dev/null 2>&1 \
  || useradd --system --no-create-home --shell /sbin/nologin step-renewer
```

- `id step-renewer >/dev/null 2>&1 ||`：帳號已存在就略過
- `--system`：系統帳號
- `--no-create-home`：不建立家目錄
- `--shell /sbin/nologin`：不可登入

## 2. 建立 step 設定與 Harbor 憑證的存放目錄

```bash
install -d -m 0750 -o step-renewer -g step-renewer /etc/step /etc/harbor/pki
```

- `/etc/step`：step 設定目錄（Root CA 與 defaults.json）
- `/etc/harbor/pki`：Harbor 憑證目錄
- `-d`：建立目錄
- `-m 0750 -o step-renewer -g step-renewer`：擁有者為 step-renewer，其他人不可讀

## 3. 下載 step-cli 工具 image

```bash
docker pull docker.io/smallstep/step-cli:0.31.0
```

- `docker.io/smallstep/step-cli:0.31.0`：固定版本的 image

## 4. 建立在 container 中以最小權限執行 step-cli 的包裝指令

```bash
cat > /usr/local/sbin/step <<'SH'
#!/bin/bash
exec docker run --rm --user "$(id -u step-renewer):$(id -g step-renewer)" --read-only --cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp -v /etc/step:/home/step -v /etc/harbor/pki:/pki docker.io/smallstep/step-cli:0.31.0 step "$@"
SH
chmod 0755 /usr/local/sbin/step
```

- `/usr/local/sbin/step`：包裝指令的路徑，之後直接執行 `step ...` 即可
- `--rm`：執行完就刪除 container
- `--user "$(id -u step-renewer):$(id -g step-renewer)"`：以 step-renewer 身分執行
- `--read-only`：唯讀根檔案系統
- `--cap-drop ALL`：移除所有 capabilities
- `--security-opt no-new-privileges`：禁止提權
- `--tmpfs /tmp`：根檔案系統唯讀，提供可寫的暫存目錄
- `-v /etc/step:/home/step -v /etc/harbor/pki:/pki`：掛載 step 設定目錄與 Harbor 憑證目錄
- `"$@"`：把參數原樣傳給 container 內的 step

## 5. 取得 Root CA 指紋，用來安全地 bootstrap

```bash
FP=$(sudo -u ops ssh -n 10.0.0.3 \
  'sudo -iu stepca bash -c "XDG_RUNTIME_DIR=/run/user/\$(id -u) podman exec stepca-step-ca step certificate fingerprint /home/step/certs/root_ca.crt"' \
  | tail -1)
echo "Root CA fingerprint: $FP"
```

- `sudo -u ops ssh -n 10.0.0.3`：以 ops 經 SSH 連到 CA 主機；`-n` 不讀取 stdin
- `sudo -iu stepca bash -c "..."`：在 CA 主機切換成 stepca 帳號執行
- `XDG_RUNTIME_DIR=/run/user/\$(id -u)`：rootless podman 需要的環境變數；`\$` 讓 `id -u` 在 CA 主機上展開
- `podman exec stepca-step-ca step certificate fingerprint ...`：在 CA container 內計算 Root CA 指紋
- `tail -1`：只取最後一行（指紋）

## 6. 下載並驗證 Root CA，建立 step 連線 CA 的設定

```bash
/usr/local/sbin/step ca bootstrap --ca-url https://ca.example.internal:9000 --fingerprint "$FP" \
  --force
cat /etc/step/config/defaults.json
```

- `ca bootstrap`：下載 Root CA 並寫入 /etc/step/config/defaults.json
- `--ca-url https://ca.example.internal:9000`：CA 的位址
- `--fingerprint "$FP"`：以上一步取得的指紋比對下載的 Root CA
- `--force`：重跑時覆寫既有設定

## 7. 讓系統信任 Root CA

```bash
install -m 0644 /etc/step/certs/root_ca.crt /etc/pki/ca-trust/source/anchors/internal-root-ca.crt
update-ca-trust
```

- `/etc/pki/ca-trust/source/anchors/`：系統信任清單的來源目錄
- `update-ca-trust`：重新產生系統信任清單

## 8. 讓 Docker 存取 Harbor 時信任 Root CA

```bash
install -d -m 0755 /etc/docker/certs.d/harbor.example.internal
install -m 0644 /etc/step/certs/root_ca.crt /etc/docker/certs.d/harbor.example.internal/ca.crt
```

- `/etc/docker/certs.d/harbor.example.internal/ca.crt`：Docker 連線 harbor.example.internal 這個 registry 時使用的 CA 憑證

## 9. 確認系統已信任 CA

```bash
curl -s https://ca.example.internal:9000/health
```

- 不加 `-k` 也能連上 CA 的 health 端點，表示系統已信任 Root CA
