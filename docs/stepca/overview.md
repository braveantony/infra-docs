---
title: "Step CA 總覽"
source_sha256: 12cf7137a5e2
sidebar_position: 0
---

# Step CA 總覽

Step CA 是內部的憑證中心。Harbor 與 Nexus 的 HTTPS 憑證都由它簽發，到期前自動向它續簽。

:::caution 範例值
本頁的主機名稱、IP 都是範例值，請換成你環境的實際值。
:::

## 架構

```mermaid
flowchart LR
  harbor["Harbor"] -- "申請、續簽憑證" --> ca
  nexus["Nexus"] -- "申請、續簽憑證" --> ca
  subgraph CA["CA 主機"]
    svc["systemd"] -- "啟動" --> ca["Pod<br/>step-ca"]
    sec["podman secret"] -. "私鑰密碼" .-> ca
  end
```

**名詞**

- **step-ca**：Smallstep 官方的憑證中心軟體。
- **Pod**：一組一起執行的 container，這裡只有 step-ca 一個。
- **podman secret**：Podman 保存密碼的機制，密碼不會出現在設定檔裡。

**流程**

1. 開機時，systemd 自動啟動 step-ca 的 Pod，監聽 9000 埠。
2. CA 私鑰的密碼存在 podman secret，啟動時交給 step-ca。
3. Harbor 與 Nexus 第一次申請憑證時，用管理員簽發的一次性 token；之後用現有憑證自動續簽。

| 項目 | 內容 |
|---|---|
| 主機 | 10.0.0.3，Ubuntu 24.04 |
| 網址 | `https://ca.example.internal:9000` |
| 執行方式 | rootless Podman，系統帳號 `stepca`，Quadlet 產生 `stepca.service` |
| image | `docker.io/smallstep/step-ca:0.30.2` |
| Provisioner | `admin`，JWK 類型 |
| 伺服器憑證效期 | 預設與上限 720h，最短 5 分鐘，允許過期後續簽 |

## 信任鏈

```text
Root CA            10 年，私鑰只存在 podman secret，不掛進 container
 └ Intermediate CA 10 年
    └ 伺服器憑證   720h
```

## 檔案位置

`~` 是 `stepca` 帳號的家目錄 `/var/lib/stepca`，設定檔都在 `~/.config/containers/systemd/`。

| 位置 | 用途 |
|---|---|
| `stepca.yaml` | Pod YAML，啟動參數只寫在這裡 |
| `stepca-configmap.yaml` | ConfigMap：`ca.json`、`defaults.json` |
| `stepca.kube` | Quadlet 單元 |
| volume `stepca-certs` | Root 與 Intermediate 憑證 |
| volume `stepca-db` | CA 資料庫 |
| secret `stepca-secrets` | CA 私鑰密碼、Intermediate 私鑰、provisioner 密碼 |
| secret `stepca-root-key` | Root 私鑰，只保存，不掛進 container |

## 開始前要準備

1. DNS：`ca.example.internal` 指向 CA 主機。
2. CA 主機已安裝 podman 4.4 以上、podlet、jq、uidmap。
3. 執行者可以 sudo。
4. 每一章在同一個 shell 依序執行，後面的指令會用到前面設定的變數。

## 機敏資料

- 密碼由亂數產生後直接寫檔，不出現在畫面與 shell history。
- 私鑰與密碼轉成 podman secret 後，暫存檔以 shred 刪除。

## 服務規格

| 項目 | 內容 |
|---|---|
| container 內 UID | 1000，對應主機 subuid 166535 |
| 可寫入路徑 | `/home/step/db`、`/tmp`，其餘唯讀 |
| 服務埠 | 9000/tcp，對外開放，需 TLS 與 provisioner 驗證 |
| 設定檔 | `/home/step/config/ca.json`、`defaults.json` |
| 套用設定 | 改 ConfigMap 後重啟服務，見附錄 A；不重啟的做法見附錄 B |
| 設定檢查 | step-ca 沒有檢查指令，套用前用 jq 檢查 JSON 語法 |
| 保留政策 | CA 資料庫永久保留，上限 1 GiB；container log 上限 10 MiB |
| Capabilities | 只保留 `NET_BIND_SERVICE`，因為 step-ca 執行檔帶有這個 file capability |

:::note 第 2 章的提示訊息
`step ca init` 會先印出 `there is no ca.json config file...`。這是尚未初始化時的正常提示。
:::
