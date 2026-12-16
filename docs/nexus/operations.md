---
title: "Nexus Repository 維運與疑難排解"
source_sha256: e4945c2ed854
sidebar_position: 99
---

# Nexus Repository 維運與疑難排解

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

## 疑難排解

### 讀取 /var/lib/nexus 回 Permission denied

- **原因**：系統帳號的家目錄權限是 0700，其他帳號讀不到。
- **處理**：用 `sudo cat`，第 3 章讀指紋就是這樣做。

### step 要求終端機：error allocating terminal

錯誤訊息：`error allocating terminal: open /dev/tty`

- **原因**：token 檔不存在或已過期，step 改成要求輸入密碼。
- **處理**：重做第 3 章簽新 token，5 分鐘內接著做第 4 章。

### 別台主機連 443：No route to host

- **原因**：firewalld 沒有開放 https。rootless container 的埠一樣受 firewalld 管制，這點和 Docker 不同。
- **處理**：第 2 章的 `firewall-cmd --permanent --add-service=https`。

### container 無法綁定 443

- **原因**：一般使用者預設只能綁定 1024 以上的埠。
- **處理**：第 2 章的 `/etc/sysctl.d/90-unprivileged-port.conf`。

### 接受授權條款回 500 Invalid EULA disclaimer

- **原因**：送出的 disclaimer 必須和 GET 回傳的原文完全相同。
- **處理**：第 7 章用 jq 取出原文再送回。

### quota 上限顯示 40 B

- **原因**：API 文件寫單位是 MB，實際是 bytes。
- **處理**：上限填 bytes，第 8 章填 `42949672960`。

### 排程的下次執行變成 1970 年

- **原因**：`startDate` 要毫秒，不是秒。
- **處理**：`date +%s` 後面補 `000`，見第 8 章。

### nginx 日誌：can not modify default.conf

- **原因**：nginx image 的 entrypoint 想改預設設定，但根檔案系統唯讀。這是正常訊息。
- **處理**：Pod YAML 以 `command: ["nginx"]` 直接執行 nginx，略過 entrypoint。
