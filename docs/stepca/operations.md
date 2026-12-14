---
title: "Step CA 維運與疑難排解"
sidebar_position: 99
---

# Step CA 維運與疑難排解

Step CA 日常維運、驗證方式與常見問題。

## 維運

```text
  進入 stepca 帳號（之後的指令都以 stepca 執行）
    sudo -iu stepca
    export XDG_RUNTIME_DIR=/run/user/$(id -u)   （第 1 章已寫入 ~/.profile，切換帳號後會自動設定）

  服務狀態      systemctl --user status stepca.service
  應用程式 log  podman logs -f stepca-step-ca
  Root 指紋     podman exec stepca-step-ca step certificate fingerprint /home/step/certs/root_ca.crt
  CA 健康檢查   curl https://ca.example.internal:9000/health（client 需先信任 Root CA）
  讀寫 volume   一律透過 podman exec 或 podman unshare，例如
                podman unshare ls -ln $(podman volume inspect stepca-db --format '{{.Mountpoint}}')

  簽發一次性 token（client 申請新憑證用，token 5 分鐘內有效，以 stepca 執行）
    podman exec stepca-step-ca step ca token <名稱> --ca-url https://127.0.0.1:9000 \
      --root /home/step/certs/root_ca.crt --san <名稱> --provisioner admin \
      --password-file /home/step/secrets/provisioner-password
```

## 版本升級

```text
  1. 先執行附錄 C 備份。
  2. 閱讀新版 release notes（https://github.com/smallstep/certificates/releases），
     確認沒有不相容的變更。
  3. 修改 stepca.yaml 的 image tag，執行
       systemctl --user daemon-reload && systemctl --user restart stepca.service
  4. 檢查 podman logs 與 /health。
  注意：附錄 C 的備份目錄同時含有 Root、Intermediate 私鑰與密碼，備份完成後應移到
  離線且受控的位置，並從 CA 主機刪除（shred -u）。
```

## 疑難排解（建置時實際遇到的問題）

```text
  症狀  exec container process /usr/local/bin/step-ca: Operation not permitted
  原因  映像檔的執行檔帶 file capability，禁止提權時必須先持有該 capability
  處理  Pod YAML 的 capabilities.add 加回 NET_BIND_SERVICE（第 3 章）

  症狀  podman logs 沒有任何輸出，journalctl --user 顯示權限不足
  原因  stepca 是 UID < 1000 的系統帳號，journald 不會為它分出個人日誌
  處理  ~/.config/containers/containers.conf 改用 k8s-file log driver（第 3 章）

  症狀  step-ca 讀不到 /home/step/secrets/password（Permission denied）
  原因  podman 4.9 由 secret 產生的檔案屬於容器內 root、權限 0400
  處理  kube play --start=false 先產生 volume，再以 podman unshare chown 1000:1000
        （第 3 章）；之後重建 pod 時擁有者會保留

  症狀  在 CA 容器內執行 step ca token 逾時
  原因  rootless pod 無法經主機對外 IP 連回自己
  處理  CA 憑證加上 127.0.0.1，指令加 --ca-url https://127.0.0.1:9000（第 2 章）
```
