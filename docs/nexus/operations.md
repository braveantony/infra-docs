---
title: "Nexus Repository 維運"
source_sha256: c163c0bbf85d
sidebar_position: 99
---

# Nexus Repository 維運

日常查看、帳密更換、變更作業、備份還原、版本升級，以及建置時遇過的問題。

:::caution 範例值
本頁的主機名稱、IP、檔名都是範例值，請換成你環境的實際值。
:::

## 日常維運

先切換到 `nexus` 帳號，之後的指令都以它執行：

```bash
sudo -iu nexus
```

`XDG_RUNTIME_DIR` 已在第 1 章寫入 `~/.bash_profile`，切換後會自動設定。

### 查看狀態

| 要做什麼 | 指令 |
|---|---|
| 服務狀態 | `systemctl --user status nexus.service` |
| 自動重啟次數 | `systemctl --user show nexus.service -p NRestarts` |
| container 狀態 | `podman ps --format '{{.Names}} {{.Status}}'` |
| Nexus log | `podman logs -f nexus-nexus` |
| 存取與 reload 紀錄 | `podman logs -f nexus-nginx` |
| 續簽紀錄 | `podman logs -f nexus-step`，最後一行是下次續簽時間 |
| Nexus 自身 log 檔 | `podman exec nexus-nexus ls /nexus-data/log` |

Pod 異常結束時，systemd 會依 `Restart=always` 自動重啟服務，見第 6 章第 3 步。

查目前的伺服器憑證：

```bash
echo | openssl s_client -connect nexus.example.internal:443 \
  -servername nexus.example.internal 2>/dev/null \
  | openssl x509 -noout -serial -dates
```

volume 的檔案屬於 container 內的使用者，要讀寫請透過 `podman exec` 或 `podman unshare`：

```bash
podman unshare ls -ln $(podman volume inspect nexus-data --format '{{.Mountpoint}}')
```

### admin 密碼

密碼只存在 podman secret `nexus-admin`。維運指令以第 8 章的 `A` 函式帶入，不要寫在指令列。

要登入網頁時才顯示。密碼會出現在畫面上，看完請清除：

```bash
podman secret inspect --showsecret --format '{{.SecretData}}' nexus-admin \
  | sed -n 's/^  password: //p' | base64 -d; echo
```

### 憑證續簽

平常不用處理。step container 在效期走完約 2/3 時續簽，再讓 nginx 重新載入，連線不中斷。就算憑證已經過期，CA 也允許直接續簽。

連續簽都失敗時，重做第 3、4 章。重做第 4 章前先停止服務，做完再啟動：

```bash
systemctl --user stop nexus.service
```

### client 怎麼用

先信任 Root CA。除了 `ghcr-proxy`，其他儲存庫都要帳號密碼。日常使用請建立一般帳號，不要共用 admin。

```bash
curl --cacert root_ca.crt -u <帳號> --upload-file a.bin \
  https://nexus.example.internal/repository/raw-hosted/a.bin
curl --cacert root_ca.crt -u <帳號> -O \
  https://nexus.example.internal/repository/raw-hosted/a.bin
```

### Docker Hub proxy

| 項目 | 內容 |
|---|---|
| 入口 | `https://dockerhub.nexus.example.internal`，只給 Harbor 用 |
| Harbor 用的帳號 | `harbor-pull`，唯讀，密碼在 podman secret `nexus-harbor-pull` |
| Docker Hub token | podman secret `nexus-dockerhub`，Nexus 加密保存 |
| 外網中斷時 | 已快取的 image 照常回應 |

**更換 Docker Hub token**，token 到期或外洩時：

1. 用附錄 E 第 1 步的 `read -rsp` 指令重建 secret，先 `podman secret rm nexus-dockerhub`。
2. Nexus 管理介面 Repository → dockerhub-proxy → HTTP Authentication 更新密碼。
3. 在 Harbor 做 registry ping 確認。

**更換 harbor-pull 密碼**：

1. Security → Users → harbor-pull → Change password。
2. 依第 10 章第 5 步的步驟13 重建 podman secret `nexus-harbor-pull`。
3. 在 Harbor 主機重跑 Harbor 第 9 章，更新帳密並 ping。

### 立即取得 Docker Hub 的新版

Docker Hub 剛換版時，拉取到的可能還是舊版，最多晚 24 小時，原因見〈[關於 latest 與更新時間](../harbor/about-latest.md)〉。不想等時，照下面做。不會刪除 image，也不需重啟。

先依[第 12 章](./12-allowlist.md)第 1 步登入並進入管理介面，再做下面三步：

1. 左側選單 Repository 底下點 Repositories
2. 點 dockerhub-proxy
3. 按 Invalidate cache

![進入儲存庫列表](./img/nexus-refresh-2-a-nav.png)

*畫面：進入儲存庫列表*

![在 dockerhub-proxy 按 Invalidate cache](./img/nexus-refresh-2-b-invalidate.png)

*畫面：在 dockerhub-proxy 按 Invalidate cache*

最後在 client 重新拉取：

```bash
podman pull harbor.example.internal/dockerhub/library/alpine:latest
```

這會影響 `dockerhub-proxy` 的所有 image：每個 tag 在下一次拉取時，Nexus 都會重新問 Docker Hub。

### Docker Hub 白名單

- `dockerhub-proxy` 套用 Routing Rule `dockerhub-allowlist`，只允許 alpine、busybox 與 `redhat/ubi10:10.3`，見第 12 章。
- **新增或移除 image**：Repository → Routing Rules → `dockerhub-allowlist`，增刪 Matcher 後按 Save；或修改附錄 F 第 2 步的 matchers 再執行附錄 F。立即生效，不需重啟。
- 移出白名單的 image，Harbor 仍留著副本，但不再提供給 client。
- 只允許單一 tag 時，client 仍可用 digest（`@sha256:...`）拉取同一個 image 的其他版本。
- **停用**：`dockerhub-proxy` 的 Routing Rule 改選 None 後按 Save。
- **驗證**：第 13 章在乾淨的 client 逐一驗證各種快取狀態與白名單情境，可重複執行，結束時刪除測試帳號。

### Trivy 資料庫 proxy

- 儲存庫 `ghcr-proxy` 代理 ghcr.io，讓 Harbor 的 Trivy 自動更新資料庫，見 Harbor 第 12 章。
- 這是唯一開放匿名讀取的儲存庫，其他儲存庫仍要登入。
- 匿名可以下載 ghcr.io 上任何公開 image，都是公開資料。
- 要停用：Security → Anonymous Access 關閉匿名存取，Harbor 改回手動更新，見 Harbor 附錄 C。

### 保留政策

| 要查什麼 | API |
|---|---|
| blob store 用量與上限 | `GET /service/rest/v1/blobstores/default/quota-status` |
| 清除政策 | `GET /service/rest/internal/cleanup-policies` |
| compact 排程 | `GET /service/rest/v1/tasks` |

:::warning soft quota 不會擋寫入
超過上限只會回報 `isViolation=true`。請監控 quota-status 與主機磁碟，接近上限時調整清除政策或擴充磁碟。
:::

## 變更作業

| 改什麼 | 怎麼套用 | 會中斷嗎 |
|---|---|---|
| nginx 站台設定 | 附錄 A：先以 `nginx -t` 檢查，通過才送 SIGHUP | 不中斷 |
| `nexus.properties`、`logback.xml`、Pod YAML | 附錄 B：重啟服務 | 約 30 秒 |

附錄 A 檢查失敗時不會重新載入，執行中的 nginx 維持舊設定。

## 備份與還原

- **備份**：執行附錄 C，存到 `~/backup/<時間>`。內容包括所有 volume、設定檔，以及所有 podman secret。
- **還原**：重做第 1、2 章，把備份放回 `~/backup/`，再執行附錄 D。

:::danger 備份含有密碼與私鑰
備份完成後移到離線且受控的位置，並以 `shred -u` 從 Nexus 主機刪除。
:::

還原已實際演練過：清空主機後依備份還原，admin 密碼、檔案內容、儲存庫設定、憑證序號都與備份前相同。演練中遇到兩個問題，附錄 D 已經處理：

- `podman volume import` 不會還原 volume 根目錄的擁有者，step 會無法寫入憑證，附錄 D 第 4 步修正。
- `~/root_ca.crt` 不在備份內，附錄 D 第 5 步從 volume 取回。

## 版本升級

1. 執行附錄 C 備份。升級可能遷移資料庫，遷移後無法降版，備份是唯一退路。
2. 閱讀 release notes，留意不相容變更與 Community Edition 授權的變化。
3. 修改 `nexus.yaml` 的 image tag，然後重啟：

   ```bash
   systemctl --user daemon-reload && systemctl --user restart nexus.service
   ```

4. 檢查 `podman logs nexus-nexus` 與 `https://nexus.example.internal/service/rest/v1/status`。

## 遇到問題時

依錯誤訊息或症狀查〈[Nexus Repository 疑難排解](./troubleshooting.md)〉。
