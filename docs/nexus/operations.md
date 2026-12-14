---
title: "Nexus Repository 維運與疑難排解"
sidebar_position: 99
---

# Nexus Repository 維運與疑難排解

Nexus Repository 日常維運、驗證方式與常見問題。

## 維運

```text
  進入 nexus 帳號（之後的指令都以 nexus 執行）
    sudo -iu nexus
    export XDG_RUNTIME_DIR=/run/user/$(id -u)   （第 1 章已寫入 ~/.bash_profile，切換帳號後會自動設定）

  服務狀態      systemctl --user status nexus.service
  容器狀態      podman ps --format '{{.Names}} {{.Status}}'
  應用程式 log  podman logs -f nexus-nexus      （Nexus）
                podman logs -f nexus-nginx      （存取 log 與 reload 紀錄）
                podman logs -f nexus-step       （續簽紀錄）
                Nexus 自身的 log 檔在容器內 /nexus-data/log/，以 podman exec nexus-nexus ls /nexus-data/log 查看
  讀寫 volume   一律透過 podman exec 或 podman unshare，例如
                podman unshare ls -ln $(podman volume inspect nexus-data --format '{{.Mountpoint}}')
  伺服器憑證    echo | openssl s_client -connect nexus.example.internal:443 -servername nexus.example.internal 2>/dev/null | openssl x509 -noout -serial -dates
                podman logs nexus-step 2>&1 | tail    （最後一行顯示下次續簽的時間）
  admin 密碼    只存在 podman secret nexus-admin；維運指令以 curl -K <(printf 'user = "admin:%s"\n' ...) 帶入
                （見第 8 章的 A 函式），不要把密碼直接寫在指令列。
                要登入網頁時才顯示（會出現在畫面上，看完請清除畫面）：
                  sudo su - nexus
                  podman secret inspect --showsecret --format '{{.SecretData}}' nexus-admin \
                    | sed -n 's/^  password: //p' | base64 -d; echo

  憑證自動續簽流程（不需人工操作）
    step sidecar 在憑證效期走完約 2/3 時（含少許亂數抖動）以 mTLS 向 CA 續簽，覆寫 /tls 內的
    憑證與私鑰，接著對 /run/nginx/nginx.pid 內的 nginx 主程序送 SIGHUP。nginx 啟動新的 worker
    載入新憑證，舊的 worker 把手上的連線處理完才結束，所以連線不會中斷，容器也不會重啟。
    續簽時沿用原憑證的效期（720h）。step sidecar 若停止超過憑證到期，因為 CA 設定了
    allowRenewalAfterExpiry，仍可續簽；若連續簽都不行，請重做第 3、4 章取得新憑證
    （重做第 4 章前，先 systemctl --user stop nexus.service，完成後再 start）。

  使用者端（client）怎麼用
    先信任 Root CA（把 root_ca.crt 加入系統信任，或 curl 用 --cacert）。匿名存取已關閉，上傳與
    下載都要帳號密碼。raw-hosted 範例：
      curl --cacert root_ca.crt -u <帳號> --upload-file a.bin https://nexus.example.internal/repository/raw-hosted/a.bin
      curl --cacert root_ca.crt -u <帳號> -O https://nexus.example.internal/repository/raw-hosted/a.bin
    日常使用請在 Nexus 建立一般使用者與角色，不要共用 admin。

  Docker Hub proxy（第 10 章）
    入口 https://dockerhub.nexus.example.internal（只供 Harbor 使用，帳號 harbor-pull 唯讀，
    密碼存在 podman secret nexus-harbor-pull）。Docker Hub 帳號與 token 存在 podman secret
    nexus-dockerhub，Nexus 以第 5 章的自訂金鑰加密保存。
    更換 Docker Hub token（token 到期或外洩時）：以 nexus 帳號用附錄 E 第 1 步的 read -rsp 指令
    重建 secret（先 podman secret rm nexus-dockerhub），再到 Nexus 管理介面
    Repository → dockerhub-proxy → HTTP Authentication 更新密碼；更新後以 Harbor 的
    registry ping 確認。
    更換 harbor-pull 密碼：Security → Users → harbor-pull → Change password，依第 10 章第 5 步的
    步驟13 重建 podman secret nexus-harbor-pull，再在 Harbor 主機重跑 Harbor 手冊第 9 章（會更新
    registry endpoint 的帳密並 ping）。
    第 10 章以網頁操作；附錄 E 是同一組設定的 API 版本，nexus/full-run.sh 從零重建時執行附錄 E，
    再以第 10 章第 6 步驗證結果。
    外網中斷時，已快取的映像檔仍由 Nexus 回應（metadataMaxAge 1440 分鐘內不會向上游確認）。
    從零重跑（nexus/full-run.sh）會刪除 nexus 帳號，腳本先把 nexus-dockerhub 暫存到 .71
    只有 root 可讀的檔案，第 1 章後放回並以 shred 刪除暫存檔（verify/v00a、v00b）。

  保留政策的日常檢查（以 API 讀回，見 nexus/verify/v03-api.sh）
    blob store 用量與上限  GET /service/rest/v1/blobstores/default/quota-status
    清除政策               GET /service/rest/internal/cleanup-policies
    compact 排程           GET /service/rest/v1/tasks
    soft quota 超過時只會回報 isViolation=true，不會擋寫入。要真正避免磁碟滿，請監控
    quota-status 與主機磁碟，並在接近上限時調整清除政策或擴充磁碟。
    Community Edition 的使用量上限請對照 Nexus 管理介面與官方公告。
```

## 變更作業

```text
  經常變動的設定：nginx 站台設定（附錄 A）
    修改 ConfigMap nexus-nginx-site 的內容 → 以暫時 volume 執行 nginx -t 檢查 → 通過才寫入
    ConfigMap volume 並送 SIGHUP。不重啟、連線不中斷。檢查失敗時不會進到重新載入，
    執行中的 nginx 維持舊設定。
  其餘變更：重啟（附錄 B）
    nexus.properties、logback.xml、Pod YAML（含 JVM 參數、映像檔版本）變更後
    systemctl --user daemon-reload && systemctl --user restart nexus.service。
    重啟會重建整個 Pod（三個容器），Nexus 需要約 30 秒才能服務。
```

## 備份與還原

```text
  備份：執行附錄 C。備份目錄 ~/backup/<時間> 權限 0700，內含 nexus-data.tar、nexus-tls.tar
  （含 TLS 私鑰）、nexus-step.tar、Pod YAML、ConfigMap、Quadlet 單元與所有 podman secret
  （admin 密碼、secret 加密金鑰、Docker Hub token、harbor-pull 密碼；全部檔案 0600），
  備份完成後應移到離線且受控的位置，並從 Nexus 主機刪除（shred -u）。
  還原：執行附錄 D（前提：重做第 1、2 章，並把離線保存的備份目錄放回 nexus 的 ~/backup/）。
  已實際演練（存證 nexus/evidence/20261214T081958Z/，流程見 tools/drill-nexus-restore.sh）：
  備份 → 備份搬到 .71 → 備份後再上傳檔案 → 清空 Nexus 主機（帳號、volume、secret、設定全部刪除）
  → 重做第 1、2 章 → 放回備份 → 附錄 D → 驗證。結果：原 admin 密碼可登入、匿名 401；備份前的檔案
  sha256 一致；備份後才上傳的檔案為 404；儲存庫、quota、憑證序號與備份前相同；還原後強制換證成功。
  還原時要注意（演練中實際遇到）：
  - podman volume import 不會還原 volume 根目錄的擁有者（變成容器內 root），step 將無法寫入 /tls，
    約 20 天後自動換證會失敗；附錄 D 第 4 步已處理。
  - 家目錄的 ~/root_ca.crt 不在備份內；附錄 D 第 5 步從 nexus-step volume 取回。
```

## 版本升級

```text
  1. 先執行附錄 C 備份。
  2. 閱讀新版 release notes，確認沒有不相容的變更。Nexus 升級可能需要資料庫遷移，遷移後
     無法降回舊版，所以步驟 1 的備份是唯一的退路。同時留意 Community Edition 授權條款與
     使用量上限的變化。
  3. 修改 nexus.yaml 的 image tag，執行
       systemctl --user daemon-reload && systemctl --user restart nexus.service
  4. 檢查 podman logs nexus-nexus 與 https://nexus.example.internal/service/rest/v1/status。
```

## 疑難排解（建置時實際遇到的問題）

```text
  症狀  從 ops 執行 cat /var/lib/nexus/... 回報 Permission denied
  原因  系統帳號的家目錄權限是 0700，其他帳號讀不到
  處理  用 sudo cat（第 3 章讀指紋的做法）

  症狀  step ca certificate 印出 "error allocating terminal: open /dev/tty"
  原因  token 檔案不存在或已過期，step 轉而要求輸入 provisioner 密碼（容器內沒有終端機）
  處理  重做第 3 章簽新的 token（5 分鐘內有效），立刻接著做第 4 章

  症狀  從別台主機連 443 回報 No route to host，但服務在跑
  原因  firewalld 沒有開放 https。rootless 容器發佈的埠一樣受 firewalld INPUT 規則約束
        （與 Docker 不同，Docker 會自己改 iptables 繞過）
  處理  第 2 章的 firewall-cmd --permanent --add-service=https；驗證 v02 第 6 步有對照組

  症狀  容器無法綁定主機 443 埠
  原因  net.ipv4.ip_unprivileged_port_start 預設 1024
  處理  第 2 章的 /etc/sysctl.d/90-unprivileged-port.conf

  症狀  POST /v1/system/eula 回 500 "Invalid EULA disclaimer"
  原因  送出的 disclaimer 文字必須與 GET 回傳的原文逐字相同
  處理  第 7 章以 jq 取出原文再送回

  症狀  blob store soft quota 設 40 之後，quota-status 顯示上限 40 B 之類的小數字
  原因  API 文件寫單位是 MB，實測單位是 bytes
  處理  limit 填 bytes（第 8 章：42949672960）

  症狀  建立 weekly 排程後 nextRun 變成 1970 年
  原因  frequency.startDate 要的是毫秒，不是秒
  處理  date +%s 後面補 000（第 8 章）

  症狀  nginx 容器日誌出現 docker-entrypoint 的 "can not modify default.conf (read-only file system?)"
  原因  nginx 映像檔的 entrypoint 腳本想改預設設定，唯讀根檔案系統下改不了，屬正常訊息
  處理  Pod YAML 以 command: ["nginx"] 直接執行 nginx，繞過 entrypoint 腳本
```
