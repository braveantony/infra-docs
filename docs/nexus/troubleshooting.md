---
title: "Nexus Repository 疑難排解"
source_sha256: e4945c2ed854
sidebar_position: 100
---

# Nexus Repository 疑難排解

建置與維運時實際遇過的問題。標題是看到的症狀或錯誤訊息，底下是原因與處理方式。日常的查看狀態、變更與備份見〈[Nexus Repository 維運](./operations.md)〉。

## 讀取 /var/lib/nexus 回 Permission denied

- **原因**：系統帳號的家目錄權限是 0700，其他帳號讀不到。
- **處理**：用 `sudo cat`，第 3 章讀指紋就是這樣做。

## step 要求終端機：error allocating terminal

錯誤訊息：`error allocating terminal: open /dev/tty`

- **原因**：token 檔不存在或已過期，step 改成要求輸入密碼。
- **處理**：重做第 3 章簽新 token，5 分鐘內接著做第 4 章。

## 別台主機連 443：No route to host

- **原因**：firewalld 沒有開放 https。rootless container 的埠一樣受 firewalld 管制，這點和 Docker 不同。
- **處理**：第 2 章的 `firewall-cmd --permanent --add-service=https`。

## container 無法綁定 443

- **原因**：一般使用者預設只能綁定 1024 以上的埠。
- **處理**：第 2 章的 `/etc/sysctl.d/90-unprivileged-port.conf`。

## 接受授權條款回 500 Invalid EULA disclaimer

- **原因**：送出的 disclaimer 必須和 GET 回傳的原文完全相同。
- **處理**：第 7 章用 jq 取出原文再送回。

## quota 上限顯示 40 B

- **原因**：API 文件寫單位是 MB，實際是 bytes。
- **處理**：上限填 bytes，第 8 章填 `42949672960`。

## 排程的下次執行變成 1970 年

- **原因**：`startDate` 要毫秒，不是秒。
- **處理**：`date +%s` 後面補 `000`，見第 8 章。

## nginx 日誌：can not modify default.conf

- **原因**：nginx image 的 entrypoint 想改預設設定，但根檔案系統唯讀。這是正常訊息。
- **處理**：Pod YAML 以 `command: ["nginx"]` 直接執行 nginx，略過 entrypoint。
