---
title: "第 6 章 準備並載入 Trivy 漏洞資料庫（離線）"
sidebar_position: 6
---

# 第 6 章　準備並載入 Trivy 漏洞資料庫（離線）

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/06-trivy-db.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 確認 Harbor 內建 Trivy 的版本

```bash
docker exec trivy-adapter trivy --version
```

- 下載資料庫用的 Trivy 必須同版本，資料庫格式才相容

## 2. 【可上網的準備端】建立資料庫下載目錄


本手冊以 .71 主機本身當準備端，使用 Docker 預設網路，不是已離線的 Harbor 網路。


```bash
install -d -m 0755 /var/tmp/trivy-offline/cache
```

- `/var/tmp/trivy-offline/cache`：Trivy 的快取目錄，資料庫下載到這裡

## 3. 【準備端】下載 Trivy 漏洞資料庫與 Java 資料庫

```bash
docker run --rm -v /var/tmp/trivy-offline/cache:/cache docker.io/aquasec/trivy:0.76.2 \
  --cache-dir /cache image --download-db-only --no-progress
docker run --rm -v /var/tmp/trivy-offline/cache:/cache docker.io/aquasec/trivy:0.76.2 \
  --cache-dir /cache image --download-java-db-only --no-progress
```

- `docker.io/aquasec/trivy:0.76.2`：與 Harbor 內建 Trivy 同版本
- `-v /var/tmp/trivy-offline/cache:/cache` 與 `--cache-dir /cache`：資料庫寫入主機的下載目錄
- `--download-db-only`：只下載漏洞資料庫（trivy-db），不掃描
- `--download-java-db-only`：只下載 Java 資料庫（trivy-java-db），不掃描
- `--no-progress`：不顯示進度列

## 4. 【準備端】打包資料庫並產生校驗檔


打包檔與 .sha256 校驗檔就是要搬進離線環境的內容。


```bash
B=trivy-offline-db-$(date +%Y%m%d)
tar -C /var/tmp/trivy-offline/cache -czf /var/tmp/trivy-offline/$B.tar.gz db java-db
(cd /var/tmp/trivy-offline \
  && sha256sum $B.tar.gz > $B.tar.gz.sha256 \
  && cat $B.tar.gz.sha256 \
  && ls -lh $B.tar.gz)
```

- `B=trivy-offline-db-$(date +%Y%m%d)`：檔名帶上當天日期
- `-C /var/tmp/trivy-offline/cache ... db java-db`：只打包 db 與 java-db 兩個目錄
- `sha256sum $B.tar.gz > $B.tar.gz.sha256`：產生 sha256 校驗檔

## 5. 【離線端】驗證搬入檔案的完整性

```bash
(cd /var/tmp/trivy-offline && sha256sum -c $B.tar.gz.sha256)
```

- `sha256sum -c`：依校驗檔比對打包檔

## 6. 【離線端】把資料庫放進 Harbor 的 Trivy 資料目錄

```bash
tar -xzf /var/tmp/trivy-offline/$B.tar.gz -C /var/lib/harbor/trivy-adapter/trivy
chown -R 10000:10000 /var/lib/harbor/trivy-adapter/trivy
ls -lR /var/lib/harbor/trivy-adapter/trivy
```

- `-C /var/lib/harbor/trivy-adapter/trivy`：Harbor 的 Trivy 資料目錄
- `chown -R 10000:10000`：擁有者改為 trivy-adapter 容器的 UID 10000

## 7. 確認資料庫版本與更新時間

```bash
cat /var/lib/harbor/trivy-adapter/trivy/db/metadata.json; echo
cat /var/lib/harbor/trivy-adapter/trivy/java-db/metadata.json; echo
```

- `metadata.json`：記錄資料庫版本與更新時間，日後依此判斷是否需要更新
- `echo`：補上換行，讓兩份 metadata 分行顯示

![Trivy 掃描器（離線資料庫）](./img/harbor-06-7-scanner.png)

*畫面佐證：Trivy 掃描器（離線資料庫）*

## 8. 刪除準備端的下載暫存

```bash
rm -rf /var/tmp/trivy-offline/cache
```

- 只刪除 cache 目錄，保留打包檔以便稽核
