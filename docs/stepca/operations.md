---
title: "Step CA 維運"
source_sha256: 1b73c23a59fd
sidebar_position: 99
---

# Step CA 維運

日常查看、簽發 token、版本升級，以及建置時遇過的問題。

:::caution 範例值
本頁的主機名稱、IP、檔名都是範例值，請換成你環境的實際值。
:::

## 日常維運

先切換到 `stepca` 帳號，之後的指令都以它執行：

```bash
sudo -iu stepca
```

`XDG_RUNTIME_DIR` 已在第 1 章寫入 `~/.profile`，切換後會自動設定。

| 要做什麼 | 指令 |
|---|---|
| 服務狀態 | `systemctl --user status stepca.service` |
| 自動重啟次數 | `systemctl --user show stepca.service -p NRestarts` |
| 看 log | `podman logs -f stepca-step-ca` |
| 健康檢查 | `curl https://ca.example.internal:9000/health` |
| 查 Root 指紋 | `podman exec stepca-step-ca step certificate fingerprint /home/step/certs/root_ca.crt` |

Pod 異常結束時，systemd 會依 `Restart=always` 自動重啟服務，見第 3 章第 4 步。

volume 的檔案屬於 container 內的使用者，要讀寫請透過 `podman exec` 或 `podman unshare`：

```bash
podman unshare ls -ln $(podman volume inspect stepca-db --format '{{.Mountpoint}}')
```

### 簽發一次性 token

新主機申請憑證時需要 token，5 分鐘內有效：

```bash
podman exec stepca-step-ca step ca token <名稱> \
  --ca-url https://127.0.0.1:9000 \
  --root /home/step/certs/root_ca.crt \
  --san <名稱> --provisioner admin \
  --password-file /home/step/secrets/provisioner-password
```

## 版本升級

1. 執行附錄 C 備份。
2. 閱讀 [release notes](https://github.com/smallstep/certificates/releases)，確認沒有不相容的變更。
3. 修改 `stepca.yaml` 的 image tag，然後重啟：

   ```bash
   systemctl --user daemon-reload && systemctl --user restart stepca.service
   ```

4. 檢查 `podman logs` 與 `/health`。

:::danger 備份含有私鑰
附錄 C 的備份有 Root、Intermediate 私鑰與密碼。備份完成後移到離線且受控的位置，並以 `shred -u` 從 CA 主機刪除。
:::

## 遇到問題時

依錯誤訊息或症狀查〈[Step CA 疑難排解](./troubleshooting.md)〉。
