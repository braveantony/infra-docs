---
title: "Step CA 總覽"
sidebar_position: 0
---

# Step CA 總覽

Step CA 的架構、檔案位置與前置條件。後續各章依序執行即可從零建置完成。

## 架構

```text
  CA 主機      10.0.0.3（Ubuntu 24.04，Podman 4.9.3，podlet 0.3.1）
  CA 網址      https://ca.example.internal:9000（DNS A 記錄指向 10.0.0.3）
  執行帳號     stepca（系統帳號，無密碼，不屬於任何管理群組，linger 開啟）
  服務名稱     stepca.service（systemd user 服務，由 Quadlet 從 stepca.kube 產生）
  映像檔       docker.io/smallstep/step-ca:0.30.2
  憑證層級     Example Internal CA Root CA（10 年）
               └ Example Internal CA Intermediate CA（10 年）
                 └ 伺服器憑證（預設與上限 720h，最短 5m，允許過期後續簽）
  Provisioner  admin（JWK，密碼與 CA 私鑰密碼不同）
```

## 檔案與資料位置

```text
  以下的 ~ 是 stepca 帳號的家目錄 /var/lib/stepca
  ~/.config/containers/systemd/stepca.yaml            Pod YAML（啟動參數只寫在這裡）
  ~/.config/containers/systemd/stepca-configmap.yaml  ConfigMap：ca.json、defaults.json
  ~/.config/containers/systemd/stepca.kube            Quadlet 單元（podlet 產生）
  ~/.config/containers/containers.conf               log driver 設定（k8s-file，10 MiB）
  podman volume  stepca-certs     Root 與 Intermediate 憑證（公開資料）
  podman volume  stepca-db        CA 資料庫（badger）
  podman volume  stepca-config    由 ConfigMap 產生（podman kube play 時寫入）
  podman volume  stepca-secrets   由 secret 產生，檔案 0400、擁有者為容器內 UID 1000
  podman secret  stepca-secrets   password、intermediate_ca_key、provisioner-password
  podman secret  stepca-root-key  root_ca_key（只保存，不掛進容器）
```

## 規格第十條：服務自行填寫項目

```text
  項目                  內容
  --------------------  ------------------------------------------------
  映像檔與版本          docker.io/smallstep/step-ca:0.30.2（Docker Hub 官方）
  容器內執行 UID        1000（映像檔預設使用者 step），對應主機 subuid 166535
                        （第 3 章最後以 podman top 實際確認）
  可寫入的路徑          /home/step/db（volume stepca-db）、/tmp（emptyDir）；
                        其餘唯讀：config（ConfigMap）、certs、secrets
  服務埠                9000/tcp，綁定 0.0.0.0（對外開放：TLS + provisioner
                        身分驗證；未啟用 remote management 管理 API）
  設定檔路徑            /home/step/config/ca.json、/home/step/config/defaults.json
  重新載入方式          標準做法：修改 ConfigMap 後 systemctl --user restart
                        stepca.service（附錄 A）。step-ca 支援 SIGHUP 重新
                        載入，不重啟的參考做法見附錄 B。資料庫設定變更一律
                        需要重啟。
  設定檢查工具          step-ca 沒有提供設定檢查指令；套用前以 jq 檢查 JSON
                        語法。依 step-ca 原始碼（ca/ca.go Reload），SIGHUP 時設定
                        若有誤會記錄錯誤並保留舊設定繼續運作（本次未實測錯誤情境）。
  保留政策              CA 資料庫：永久保留（憑證紀錄用於撤銷與防止 token
                        重複使用），容量上限 1 GiB（實際每年預估不到 1 MB），
                        屬文件上的政策，依決議不設自動檢查或強制。容器 log：k8s-file，單一容器上限 10 MiB。
  需要的 capabilities   NET_BIND_SERVICE。原因：映像檔對 /usr/local/bin/step-ca
                        做了 setcap CAP_NET_BIND_SERVICE=+eip（上游 Dockerfile），
                        在禁止提權（allowPrivilegeEscalation: false）時，程序
                        必須已持有此 capability 才能 exec，否則回報
                        "Operation not permitted"。
```

## 前置條件

```text
  1. DNS：ca.example.internal 的 A 記錄指向 10.0.0.3。
  2. CA 主機已安裝 podman（4.4 以上，支援 Quadlet）、podlet、jq、uidmap。
  3. 執行者可以 sudo。stepca 帳號的指令以 sudo -iu stepca 進入後執行。
  4. 每章開頭標示執行位置與執行帳號。
  5. 每一章請在同一個 shell 依序執行（例如第 2 章的 $INIT 變數會跨步驟使用）。
  6. 第 2 章的 step ca init 會先印出 "there is no ca.json config file..."，這是映像檔
     entrypoint 在尚未初始化時的提示，屬正常訊息，之後的初始化輸出才是結果。
```

## 機敏資料處理原則

```text
  - CA 私鑰密碼與 provisioner 密碼由亂數產生，直接寫檔，不經過鍵盤輸入，
    不出現在畫面或 shell history。
  - 私鑰與密碼經管線轉成 podman secret，暫存檔以 shred 刪除。
  - ConfigMap 內 provisioner 的 encryptedKey 是以 provisioner 密碼加密的
    JWE，step-ca 本身就會在 /provisioners API 公開提供，不屬於機敏資料。
```
