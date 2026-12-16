---
title: "Nexus Repository 總覽"
source_sha256: 87c338e5485d
sidebar_position: 0
---

# Nexus Repository 總覽

Nexus 提供檔案倉庫，並代理 Docker Hub，讓不能上網的 Harbor 也能取得 Docker Hub 的 image。

:::caution 範例值
本頁的主機名稱、IP 都是範例值，請換成你環境的實際值。
:::

## 架構

一個 Pod 裡有三個 container：nginx 負責 HTTPS，nexus 是倉庫本體，step 負責續簽憑證。

```mermaid
flowchart TB
  client["Client、Harbor"] -- "HTTPS" --> nginx
  subgraph P["Pod"]
    nginx["nginx"] --> nexus["Nexus Repository"]
    step["step sidecar"] -- "reload" --> nginx
  end
  step -- "續簽" --> ca["Step CA"]
  nexus -- "Proxy Repository" --> hub[("Docker Hub")]
  nexus -- "Proxy Repository" --> ghcr[("GitHub Container Registry")]
```

**名詞**

- **Pod**：一組一起執行的 container，這裡有 nginx、Nexus Repository、step 三個。
- **Proxy Repository**：Nexus 官方功能，代替別人去外部下載並留一份副本。
- **sidecar**：和主程式放在同一個 Pod、負責輔助工作的 container。

**流程**

1. Client 與 Harbor 經 HTTPS 連到 nginx，nginx 再轉給 Nexus Repository。
2. Nexus 沒有副本時，透過 Proxy Repository 向 Docker Hub 或 GitHub Container Registry 下載。
3. step sidecar 在背景向 Step CA 續簽憑證，換證後通知 nginx 載入新憑證。

| 項目 | 內容 |
|---|---|
| 主機 | 10.0.0.72，RHEL 9.9，SELinux enforcing |
| 網址 | `https://nexus.example.internal` |
| Docker Hub 代理 | `https://dockerhub.nexus.example.internal`，見第 10 章；只提供白名單內的 image，見第 12 章 |
| Trivy 資料庫代理 | 儲存庫 `ghcr-proxy`，唯一開放匿名讀取，見第 11 章 |
| 執行方式 | rootless Podman，系統帳號 `nexus`，Quadlet 產生 `nexus.service` |
| 憑證 | Step CA 簽發，效期 720h，到 2/3 時自動續簽 |
| 記憶體 | 主機 7 GB，JVM heap 2703 MB，首次啟動約 30 秒 |

### 三個 container

| container | image | 做什麼 |
|---|---|---|
| nginx | `nginxinc/nginx-unprivileged:1.31.2-alpine` | 終止 TLS，轉給 nexus；對外 443 |
| nexus | `sonatype/nexus3:3.99.2` | 倉庫本體，只聽 pod 內部 8081 |
| step | `smallstep/step-cli:0.31.0` | 續簽憑證，成功後讓 nginx 重新載入 |

:::info 為什麼 nginx 與 step 用同一個 UID、共用行程空間
step 換證後要對 nginx 送 SIGHUP。要送得到，兩個 container 必須看得到同一個 pid，並且是同一個 UID。兩者都已移除所有 capabilities，根檔案系統唯讀。
:::

## 檔案位置

`~` 是 `nexus` 帳號的家目錄 `/var/lib/nexus`，設定檔都在 `~/.config/containers/systemd/`。

| 位置 | 用途 |
|---|---|
| `nexus.yaml` | Pod YAML，啟動參數只寫在這裡 |
| `nexus-config.yaml` | ConfigMap：`nexus.properties`、`logback.xml` |
| `nexus-nginx-main.yaml` | ConfigMap：`nginx.conf` |
| `nexus-nginx-site.yaml` | ConfigMap：`site.conf`，改了不必重啟 |
| `nexus.kube` | Quadlet 單元 |
| volume `nexus-data` | Nexus 資料、blob、log |
| volume `nexus-tls` | 伺服器憑證與私鑰 |
| volume `nexus-step` | step 設定與 Root CA |
| secret `nexus-admin` | admin 密碼，不掛進 container，只供維運指令讀取 |
| secret `nexus-secrets-key` | Nexus 的加密金鑰 |

## 開始前要準備

1. DNS：`nexus.example.internal` 指向 Nexus 主機。
2. Step CA 已建置完成並運作中。
3. Nexus 主機已安裝 podman 4.4 以上、jq、curl、openssl，且可以上網。
4. 執行者可以 sudo。第 3 章在 Harbor 主機執行，其餘章節在 Nexus 主機執行。
5. 每一章在同一個 shell 依序執行。
6. 第 3 章的一次性 token 5 分鐘內有效，第 4 章要馬上接著做。

:::warning 授權
Nexus Community Edition 有使用量上限，並強制遙測。第 7 章會接受授權條款，執行前請先閱讀 [授權條款全文](https://links.sonatype.com/products/nxrm/ce-eula)。
:::

## 機敏資料

- 第 7 章把 admin 密碼換成亂數，存成 podman secret `nexus-admin`，再刪除初始密碼檔。
- 密碼不出現在畫面、指令列與 shell history。
- TLS 私鑰只在 `nexus-tls` volume，權限 0600。

## 服務規格

| 項目 | 內容 |
|---|---|
| container 內 UID | nexus 200，nginx 與 step 1000 |
| 服務埠 | 443/tcp 對外；8081 只在 pod 內部 |
| 匿名存取 | 只能讀取 `ghcr-proxy`，其他儲存庫都要登入 |
| 套用設定 | nginx 送 SIGHUP，見附錄 A；Nexus 要重啟服務，見附錄 B |
| 設定檢查 | nginx 用 `nginx -t`；`logback.xml` 用 xmllint |
| 保留政策 | blob store 上限 40 GiB；90 天沒被下載的元件刪除；Nexus log 保留 30 天；container log 10 MiB |
| Capabilities | 三個 container 都移除全部 capabilities |

:::note CA 主機上的提示訊息
在 CA 主機執行 `sudo -iu stepca` 時會印出 `'unknown': I need something more specific.`，與指令結果無關。
:::
