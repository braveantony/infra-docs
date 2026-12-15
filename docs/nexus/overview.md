---
title: "Nexus Repository 總覽"
sidebar_position: 0
---

# Nexus Repository 總覽

Nexus Repository 的架構、檔案位置與前置條件。後續各章依序執行即可從零建置完成。

## 架構

```text
  Nexus 主機   10.0.0.72（RHEL 9.9，Podman 5.8.2，podlet 0.3.2，SELinux enforcing，firewalld）
  網址         https://nexus.example.internal（DNS A 記錄指向 10.0.0.72）
  CA           https://ca.example.internal:9000（Step CA，Root CA 以指紋 bootstrap）
  執行帳號     nexus（系統帳號，無密碼，不屬於任何管理群組，linger 開啟，
               subuid/subgid 165536-231071，與 ops 的 100000-165535 不重疊）
  服務名稱     nexus.service（systemd user 服務，由 Quadlet 從 nexus.kube 產生）

  一個 Pod（名稱 nexus），三個容器，共用網路與行程空間：

    client ──https:443──> [ nginx ] ──http 127.0.0.1:8081──> [ nexus ]
                             ^ 憑證與私鑰（volume nexus-tls）
                             | SIGHUP（pid 檔 /run/nginx/nginx.pid）
                          [ step sidecar：step ca renew --daemon ]──> CA :9000

  nexus   docker.io/sonatype/nexus3:3.99.2。只監聽 127.0.0.1:8081（pod 內部），不發佈到主機。
  nginx   docker.io/nginxinc/nginx-unprivileged:1.31.2-alpine。終止 TLS，發佈主機 443 埠
          （容器內 8443），反向代理到 127.0.0.1:8081；第二個站台 dockerhub.nexus.example.internal
          反向代理到 Docker Hub proxy 的 connector 127.0.0.1:8082（第 10 章）。
  step    docker.io/smallstep/step-cli:0.31.0。以 daemon 模式在憑證效期 2/3 時向 CA 續簽，
          續簽成功後對 nginx 主程序送 SIGHUP，nginx 以 graceful reload 載入新憑證，不中斷連線。

  為什麼 nginx 與 step 都用 UID 1000、並共用行程空間（shareProcessNamespace）：
    step 的 --pid-file 做法是讀 pid 檔、對該 pid 送 SIGHUP。要送得到，兩個條件缺一不可：
    (1) 看得到同一個 pid（共用行程空間；pid 檔放在兩邊共用的 emptyDir /run/nginx）；
    (2) 有權限送訊號（同一個 UID；不同 UID 的程序之間，沒有 capability 就不能互送訊號）。
    相對的替代做法：在 step 容器內用 --exec 呼叫 nginx -s reload，需要 step 容器有 nginx
    執行檔與權限，更複雜。同一個 UID 還有一個好處：憑證私鑰只需 0600、只有這個 UID 讀得到。
    取捨：nginx 與 step 的程序彼此看得到，且同 UID；兩者都已移除所有 capabilities、唯讀根檔案系統。

  憑證層級    Example Internal CA Root CA → Intermediate CA → nexus.example.internal
              （預設效期 720h，續簽時沿用原效期；SAN 含 nexus.example.internal、
              dockerhub.nexus.example.internal 與 10.0.0.72）
```

## 檔案與資料位置

```text
  以下的 ~ 是 nexus 帳號的家目錄 /var/lib/nexus
  ~/.config/containers/systemd/nexus.yaml              Pod YAML（啟動參數只寫在這裡）
  ~/.config/containers/systemd/nexus-config.yaml       ConfigMap：nexus.properties、logback.xml（主設定檔）
  ~/.config/containers/systemd/nexus-nginx-main.yaml   ConfigMap：nginx.conf（主設定檔，變動少）
  ~/.config/containers/systemd/nexus-nginx-site.yaml   ConfigMap：site.conf（經常變動，獨立 volume，不重啟生效）
  ~/.config/containers/systemd/nexus.kube              Quadlet 單元（podlet 產生）
  ~/.config/containers/containers.conf                 log driver 設定（k8s-file，10 MiB）
  ~/root_ca.crt、~/root_ca.fingerprint                 Root CA（公開資料）與其指紋
  podman volume  nexus-data   Nexus 資料（/nexus-data：資料庫、blob、log），擁有者 UID 200
  podman volume  nexus-tls    伺服器憑證與私鑰（/tls），擁有者 UID 1000，私鑰 0600
  podman volume  nexus-step   step 設定與 Root CA（/home/step），擁有者 UID 1000
  podman volume  nexus-config、nexus-nginx-main、nexus-nginx-site   由 ConfigMap 產生
  podman secret  nexus-admin  admin 密碼（kube Secret），不掛進任何容器，只供維運指令讀取
  podman secret  nexus-secrets-key  Nexus 的 secret 加密金鑰（JSON），唯讀掛進 nexus 容器 /nexus-secrets，
                 檔案 0400、擁有者 UID 200；nexus.properties 以 nexus.secrets.file 指向它

  主機端另有：/etc/sysctl.d/90-unprivileged-port.conf（443 埠權限）、firewalld 的 https 服務、
  /usr/local/bin/podlet。
```

## 規格第十條：服務自行填寫項目

```text
  項目                  內容
  --------------------  ------------------------------------------------
  映像檔與版本          docker.io/sonatype/nexus3:3.99.2（Sonatype 官方）
                        docker.io/nginxinc/nginx-unprivileged:1.31.2-alpine（NGINX 官方非特權版）
                        docker.io/smallstep/step-cli:0.31.0（Smallstep 官方）
  容器內執行 UID        nexus 200（映像檔預設使用者）→ 主機 subuid 165735
                        nginx、step 1000（Pod YAML 指定）→ 主機 subuid 166535
                        （驗證 v01 以 /proc/<pid>/status 實際確認）
  可寫入的路徑          nexus：/nexus-data（volume nexus-data）、/tmp（emptyDir）
                        nginx：/tmp、/run/nginx（emptyDir；pid 檔）
                        step：/tls（volume nexus-tls，續簽覆寫憑證）、/tmp（emptyDir）
                        其餘唯讀：ConfigMap、/home/step、nginx 讀的 /tls
  服務埠                443/tcp 綁定 0.0.0.0（對外：TLS，Nexus 自身的帳號驗證，匿名已關閉）
                        nexus 8081 只在 pod 內 127.0.0.1，不發佈到主機
  設定檔路徑            /nexus-data/etc/nexus.properties、/nexus-data/etc/logback/logback.xml
                        （ConfigMap nexus-config，以 subPath 唯讀掛載）
                        /etc/nginx-main/nginx.conf（ConfigMap nexus-nginx-main）
                        /etc/nginx-site/site.conf（ConfigMap nexus-nginx-site，經常變動的設定）
  重新載入方式          nginx：SIGHUP（podman kill --signal HUP nexus-nginx，附錄 A）
                        憑證換新：step 續簽後自動對 nginx 送 SIGHUP
                        Nexus：不支援重新載入，nexus.properties、logback.xml 與啟動參數
                        變更一律 systemctl --user restart nexus.service（附錄 B）
  設定檢查工具          nginx：nginx -t（附錄 A 以暫時 volume 測試候選設定，通過才重新載入）
                        Nexus：沒有設定檢查指令；logback.xml 以 xmllint 檢查 XML 語法
  保留政策              資料 blob store「default」：soft quota 40 GiB（可用空間 62 GiB 的 80% 是 49 GiB，
                        第 8 章顯示算式）；清除政策 raw-90d-unused：超過 90 天沒被下載的
                        元件刪除；每週日 03:00 的 compact blob store 排程實際釋放空間；
                        Nexus log 保留 30 天（logback.xml maxHistory）；
                        容器 log：k8s-file，單一容器 10 MiB。
                        注意：soft quota 只會讓 quota-status 回報超限（可接告警），不會擋住寫入。
  需要的 capabilities   無（三個容器都 drop ALL，不加回任何項目）。
                        與 Step CA 不同：這三個映像檔的執行檔沒有 file capability，
                        在 drop ALL 加禁止提權下可正常執行；443 埠由主機端 sysctl 開放，
                        nginx 容器內只監聽 8443。
```

## 前置條件與注意事項

```text
  1. DNS：nexus.example.internal 的 A 記錄指向 10.0.0.72。
  2. Step CA（10.0.0.3）已依 stepca 手冊建好並運作中；CA 設定：預設與上限效期 720h，
     最短 5 分鐘，allowRenewalAfterExpiry。
  3. Nexus 主機已安裝 podman（4.4 以上，支援 Quadlet）、jq、curl、openssl，可連網下載映像檔
     與 podlet。podlet 由第 2 章以固定版本安裝並核對 SHA-256。
  4. 執行者可以 sudo。nexus 帳號的指令以 sudo -iu nexus 進入後執行。
  5. 每章開頭標示執行位置與執行帳號。第 3 章在 10.0.0.71 以 ops 執行（需能 ssh 到
     CA 主機與 Nexus 主機，並 sudo）；其餘章節在 10.0.0.72 執行。
  6. 每一章請在同一個 shell 依序執行；章與章之間不共用 shell 變數（變數都在章內定義）。
  7. 第 3 章簽出的一次性 token 5 分鐘內有效，第 4 章要馬上接著執行。
  8. 在 CA 主機執行 sudo -iu stepca 時，會印出 "'unknown': I need something more specific."，
     這是 CA 主機登入環境的 which 別名所產生的訊息，與指令結果無關。
  9. Nexus Community Edition（3.77 以後）有使用量上限（元件數量與請求量等限制，詳細數字與
     超過後的行為以 Sonatype 官方說明為準，本手冊未實測），超過上限的用量需要升級授權。
     使用 Community Edition 必須接受其授權條款（EULA）並確認強制遙測；第 7 章以 API 完成，
     執行者必須先自行閱讀授權條款全文：https://links.sonatype.com/products/nxrm/ce-eula 。
 10. 記憶體：主機 7 GB，JVM 設定 -Xms2703m -Xmx2703m -XX:MaxDirectMemorySize=2703m
     （只寫在 Pod YAML 的環境變數 INSTALL4J_ADD_VM_PARAMS）。首次啟動約 30 秒。
```

## 機敏資料處理原則

```text
  - Nexus 初始 admin 密碼檔 admin.password 由 Nexus 產生；第 7 章用 API 把 admin 密碼換成
    亂數新密碼，只存在 shell 變數，並存成 podman secret「nexus-admin」，之後刪除初始密碼檔。
    密碼不出現在畫面、指令列或 shell history（API 驗證資訊以 curl -K 的設定檔管線傳入）。
  - TLS 私鑰只存在 nexus-tls volume（0600，擁有者 UID 1000）。一次性 token 寫成 0600 檔案，
    用完以 shred 刪除。
  - Pod YAML、ConfigMap、Quadlet 單元內沒有任何密碼或金鑰（驗證 v01 第 8 步以搜尋確認）。
```
