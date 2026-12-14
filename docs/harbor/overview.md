---
title: "Harbor 總覽"
sidebar_position: 0
---

# Harbor 總覽

Harbor 的架構、檔案位置與前置條件。後續各章依序執行即可從零建置完成。

## 架構

```text
  Harbor 主機   10.0.0.71（RHEL 9.9，SELinux Enforcing，firewalld）
  Harbor 網址   https://harbor.example.internal（只開 443，不開 80）
  Harbor 版本   v2.15.5 offline installer，含 Trivy 0.76.2（離線模式）
  Harbor 網路   docker network harbor_harbor，bridge 固定名稱 harbor0；
                DOCKER-USER 規則丟棄 harbor0 往外發起的新連線（模擬離線），
                外部連進 Harbor（443、9090）不受影響；.71 主機本身仍可上網，
                在本手冊中當作「可上網的準備端」下載 Trivy 資料庫
  Trivy 資料庫  trivy-db 與 trivy-java-db 由準備端以同版本 Trivy 下載、打包、
                sha256 校驗後放入 /var/lib/harbor/trivy-adapter/trivy；
                harbor.yml 設定 skip_update、skip_java_db_update、offline_scan 皆為 true
  Proxy cache   專案 dockerhub 經 Nexus（https://dockerhub.nexus.example.internal，唯讀帳號
                harbor-pull）取得 Docker Hub 映像檔；DOCKER-USER 只放行 harbor0 → 10.0.0.72:443；
                保留 14 天內拉取過的映像檔、每週 GC、專案配額 30 GiB（第 9 章）
  Root CA 信任  harbor.yml storage_service.ca_bundle，prepare 注入所有 Harbor 容器
  Metrics       http://harbor.example.internal:9090/metrics，只允許 10.0.0.0/24
  容器引擎      Docker CE（官方套件庫）+ docker compose plugin
  憑證來源      Step CA（https://ca.example.internal:9000，見 stepca/MANUAL.txt）
  憑證效期      720h（30 天），效期剩不到 1/3（約 10 天）時自動續簽
  續簽方式      systemd timer 每 5 分鐘檢查 → step ca renew（mTLS，不需密碼）
                → hook 複製憑證並讓 nginx 重新載入（不中斷連線）
  step-cli      以容器 docker.io/smallstep/step-cli:0.31.0 執行，
                身分為系統帳號 step-renewer，唯讀根檔案系統、無 capabilities
```

## 檔案與資料位置

```text
  /opt/harbor                              安裝程式、harbor.yml、docker-compose.yml
  /opt/harbor/docker-compose.override.yml  重新定義對外埠（443、9090，不含 80），固定 bridge 名稱 harbor0
  /var/lib/harbor/trivy-adapter/trivy      Trivy 資料庫（db/、java-db/，擁有者 UID 10000）
  /var/tmp/trivy-offline/                  打包好的 Trivy 資料庫與 sha256 校驗檔
  /var/lib/harbor                          Harbor 資料（data_volume）
  /var/log/harbor                          Harbor 日誌
  /etc/harbor/pki                          Harbor 伺服器憑證與私鑰（step-renewer 擁有）
  /etc/harbor/secrets                      admin 與資料庫密碼（只有 root 可讀）
  /etc/step                                step-cli 設定與 Root CA（step-renewer 擁有）
  /usr/local/sbin/step                     step-cli 容器包裝指令
  /usr/local/sbin/harbor-cert-reload       換證後的 hook
  /etc/systemd/system/harbor.service       開機自動啟動 Harbor
  /etc/systemd/system/cert-renewer@.service、cert-renewer@.timer  自動續簽
```

## 前置條件

```text
  1. DNS：harbor.example.internal 指向 10.0.0.71，ca.example.internal 指向 CA 主機。
  2. Step CA 已依 stepca/MANUAL.txt 建置完成；第 9 章另需 Nexus 已完成 nexus/MANUAL.txt 第 10 章。
  3. 執行者（本手冊為 ops）可以 sudo，且能以 SSH 金鑰登入 CA 主機 10.0.0.3；
     在 CA 主機上的 sudo 必須免密碼（NOPASSWD）。第 3、4 章經由 ssh 取得指紋與 token
     時沒有終端機可輸入密碼，若需要密碼，取得的內容會是錯誤訊息而不是 token。
  4. 本手冊各章以 root 執行（sudo -i）。第 3、4 章會以 ops 身分 SSH 到 CA 主機
     取得 Root CA 指紋與一次性 token。
  5. 每一章請在同一個 shell 依序執行（後面的指令會用到前面設定的變數）。
  6. 注意：第 1 章會清空 root 與 ops 所有 Podman 容器、映像檔與 volume。
  7. 第 5 章的防火牆規則寫死網卡名稱 ens18，請先以 ip -br addr 確認實際名稱並替換。
```

## 重要說明：Docker 發布的埠不受 firewalld zone 規則管制

```text
  實測確認：Harbor 由 Docker 發布的 443、9090（以及預設的 80）即使沒有在
  firewalld 的 public zone 開放，外部仍然可以連線。因此本手冊：
  - 以 docker-compose.override.yml 取消 80 的發布（第 5 章）。
  - 在 Docker 官方提供的 DOCKER-USER 鏈限制 9090 的來源，並丟棄 Harbor 網路
    往外的新連線（第 5 章，在安裝前設定，Harbor 從未連過外網），
    以 firewalld direct rule 永久保存。
  - 不需要也不使用 firewalld 的 https service 規則。
```
