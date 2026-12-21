---
title: "Step CA 疑難排解"
source_sha256: 1b73c23a59fd
sidebar_position: 100
---

# Step CA 疑難排解

建置與維運時實際遇過的問題。標題是看到的症狀或錯誤訊息，底下是原因與處理方式。日常的查看狀態、變更與備份見〈[Step CA 維運](./operations.md)〉。

## step-ca 啟動失敗：Operation not permitted

錯誤訊息：`exec container process /usr/local/bin/step-ca: Operation not permitted`

- **原因**：step-ca 執行檔帶有 file capability；禁止提權時，程序必須先持有這個 capability。
- **處理**：Pod YAML 的 `capabilities.add` 加回 `NET_BIND_SERVICE`，見第 3 章。

## podman logs 沒有輸出

- **原因**：`stepca` 是系統帳號，journald 不會替它分出個人日誌。
- **處理**：`~/.config/containers/containers.conf` 改用 `k8s-file` log driver，見第 3 章。

## 讀不到密碼檔：Permission denied

錯誤訊息：step-ca 讀不到 `/home/step/secrets/password`。

- **原因**：podman 4.9 由 secret 產生的檔案屬於 container 內 root，權限 0400。
- **處理**：先以 `kube play --start=false` 產生 volume，再用 `podman unshare chown 1000:1000`，見第 3 章。之後重建 pod 擁有者會保留。

## 在 CA container 內簽 token 逾時

- **原因**：rootless pod 無法經主機對外 IP 連回自己。
- **處理**：CA 憑證加上 `127.0.0.1`，指令加 `--ca-url https://127.0.0.1:9000`，見第 2 章。
