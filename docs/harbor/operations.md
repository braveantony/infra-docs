---
title: "Harbor 維運"
source_sha256: 4b183f9bcfea
sidebar_position: 99
---

# Harbor 維運

日常查看、憑證續簽、變更設定、Trivy 資料庫、client 帳號與掃描。新的 client 要連 Harbor，先看〈[Client 信任 Root CA](./client-trust.md)〉。

:::caution 範例值
本頁的主機名稱、IP、檔名都是範例值，請換成你環境的實際值。
:::

## 附錄 C　日常維運

以下指令都在 Harbor 主機以 root 執行。

### 查看狀態

| 要做什麼 | 指令 |
|---|---|
| Harbor 狀態 | `systemctl status harbor.service`，或 `cd /opt/harbor && docker compose ps` |
| Harbor 日誌 | `/var/log/harbor/*.log` |
| 目前憑證 | `openssl x509 -in /etc/harbor/pki/harbor.crt -noout -serial -dates` |
| 續簽排程 | `systemctl list-timers cert-renewer@harbor.timer` |
| 續簽紀錄 | `journalctl -u cert-renewer@harbor.service`、`journalctl -t harbor-cert-reload` |
| Trivy 資料庫日期 | `/var/lib/harbor/trivy-adapter/trivy/db/metadata.json` 的 `UpdatedAt` |

### 憑證續簽

平常不用處理。憑證效期剩不到 1/3 時，timer 會自動續簽；就算憑證已經過期，CA 也允許直接續簽。

要立即檢查一次：

```bash
systemctl start cert-renewer@harbor.service
```

效期還長時這個指令不會換證。要強制換證：

```bash
/usr/local/sbin/step ca renew --force /pki/harbor.crt /pki/harbor.key \
  && /usr/local/sbin/harbor-cert-reload
```

### 修改 harbor.yml

```bash
cd /opt/harbor && docker compose down && ./prepare --with-trivy \
  && systemctl restart harbor.service
```

`prepare` 會重寫 `docker-compose.yml`，`docker-compose.override.yml` 不受影響。

### Trivy 資料庫

- 完成第 12 章後會自動更新：資料庫過期後，下一次掃描前經 Nexus 下載新版。
- Nexus 無法使用時改回手動：重做第 6 章，並把 `harbor.yml` 的 `skip_update`、`skip_java_db_update` 改回 `true`。
- 升級 Harbor 時，trivy-adapter 內建的 Trivy 版本可能改變。手動更新用的 `aquasec/trivy` 版本要跟著改，版本用 `docker exec trivy-adapter trivy --version` 查。

### Root CA 換發

Harbor API 提供的 Root CA 是 `/var/lib/harbor/ca_download/ca.crt` 這份複本。Root CA 換發後，重做第 10 章第 5 步，並把新指紋交給 client。

### client 的 robot 帳號

- `robot$dockerhub+client-pull` 只能從 `dockerhub` 專案拉取，365 天後到期。
- 可拉取的 image 由 Nexus 白名單決定，見 Nexus 第 12 章。
- 到期前或密碼疑似外洩時，重跑第 10 章換發新密碼，client 再重做第 11 章第 3 步登入。
- 要給其他 client 不同帳號，把第 10 章的 `"name"` 換成別的名稱。

### 掃描與 SBOM

- **網頁**：Projects → 專案 → image → SCAN VULNERABILITY 或 GENERATE SBOM。
- **API**：`POST .../artifacts/<tag>/scan`。弱點掃描不用帶 body；SBOM 的 body 是 `{"scan_type":"sbom"}`。

## 附錄 D　驗證腳本

每項功能怎麼驗證、最近一次通過的日期，見〈[驗證項目一覽](../verification.md)〉的 Harbor 一節。

## 遇到問題時

依錯誤訊息或症狀查〈[Harbor 疑難排解](./troubleshooting.md)〉。
