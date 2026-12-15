---
title: "第 5 章 安裝 Harbor v2.15.5（離線網路，含 Trivy 離線模式與 metrics）"
sidebar_position: 5
---

# 第 5 章　安裝 Harbor v2.15.5（離線網路，含 Trivy 離線模式與 metrics）

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/05-install-harbor.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 下載 Harbor 離線安裝包

```bash
cd /var/tmp
curl -sSfLO \
  https://github.com/goharbor/harbor/releases/download/v2.15.5/harbor-offline-installer-v2.15.5.tgz
```

- `cd /var/tmp`：下載到 /var/tmp
- `-sS`：不顯示進度，但出錯時仍顯示錯誤訊息
- `-f`：HTTP 錯誤時以非 0 結束，不把錯誤頁存成檔案
- `-L`：跟隨 GitHub 的轉址
- `-O`：以網址中的檔名存檔

## 2. 驗證安裝包完整性

```bash
echo \
  "18f9d4c47ad603743591e814b6c32136532ba7670132a94f4d9661f0fe46882c  harbor-offline-installer-v2.15.5.tgz" \
  | sha256sum -c -
```

- `18f9d4c4...882c`：GitHub release 公布的 sha256
- `sha256sum -c -`：從 stdin 讀入「雜湊值  檔名」並比對

## 3. 解壓縮安裝包

```bash
tar -xzf harbor-offline-installer-v2.15.5.tgz -C /opt
ls /opt/harbor
```

- `-C /opt`：解壓到 /opt，產生 /opt/harbor

## 4. 產生 Harbor admin 與資料庫的隨機密碼

```bash
install -d -m 0700 /etc/harbor/secrets
[ -s /etc/harbor/secrets/admin-password ] \
  || (umask 077; printf 'Hb%s1\n' "$(openssl rand -hex 12)" > /etc/harbor/secrets/admin-password)
[ -s /etc/harbor/secrets/db-password ] \
  || (umask 077; openssl rand -hex 16 > /etc/harbor/secrets/db-password)
ls -l /etc/harbor/secrets
```

- `install -d -m 0700 /etc/harbor/secrets`：只有 root 可進入的密碼目錄
- `[ -s ... ] ||`：檔案已存在且非空就略過，重跑不會換掉密碼
- `umask 077`：新檔案只有 root 可讀寫
- `openssl rand -hex 12`、`openssl rand -hex 16`：產生隨機字串，直接寫入檔案，不顯示在畫面上
- `printf 'Hb%s1\n'`：admin 密碼前後補上大寫字母與數字，符合 Harbor 的密碼複雜度要求

## 5. 由範本建立 Harbor 設定檔

```bash
cd /opt/harbor
cp harbor.yml.tmpl harbor.yml
sed -i 's|^hostname: .*|hostname: harbor.example.internal|' harbor.yml
sed -i '/^http:/,/^  port: 80/ s|^|#|' harbor.yml
sed -i \
  's|^  certificate: .*|  certificate: /etc/harbor/pki/harbor.crt|; s|^  private_key: .*|  private_key: /etc/harbor/pki/harbor.key|' \
  harbor.yml
sed -i \
  "s|^harbor_admin_password: .*|harbor_admin_password: $(cat /etc/harbor/secrets/admin-password)|" \
  harbor.yml
sed -i \
  "/^database:/,/^  password:/ s|^  password: .*|  password: $(cat /etc/harbor/secrets/db-password)|" \
  harbor.yml
sed -i 's|^data_volume: .*|data_volume: /var/lib/harbor|' harbor.yml
```

- `hostname: harbor.example.internal`：Harbor 的主機名稱
- `/^http:/,/^  port: 80/ s|^|#|`：註解掉 http 區塊，只開 https
- `certificate`、`private_key`：使用第 4 章申請的 /etc/harbor/pki/harbor.crt 與 harbor.key
- `harbor_admin_password`：填入上一步產生的 admin 密碼
- `/^database:/,/^  password:/`：只改 database 區塊內的 password，填入資料庫密碼
- `data_volume: /var/lib/harbor`：Harbor 的資料目錄

## 6. 啟用 Harbor 的 metrics

```bash
sed -i \
  's|^# metric:|metric:|; s|^#   enabled: false|  enabled: true|; s|^#   port: 9090|  port: 9090|; s|^#   path: /metrics|  path: /metrics|' \
  harbor.yml
```

- 取消範本中 metric 區塊的註解
- `enabled: true`：啟用 metrics
- `port: 9090`、`path: /metrics`：metrics 的埠號與路徑

## 7. 將 Trivy 設為離線模式

```bash
sed -i \
  's|^  skip_update: false|  skip_update: true|; s|^  skip_java_db_update: false|  skip_java_db_update: true|; s|^  offline_scan: false|  offline_scan: true|' \
  harbor.yml
sed -n '/^trivy:/,/^  timeout/p' harbor.yml | grep -v '^ *#'
```

- `skip_update: true`：不自動下載漏洞資料庫
- `skip_java_db_update: true`：不自動下載 Java 資料庫
- `offline_scan: true`：掃描時不連網
- `sed -n '/^trivy:/,/^  timeout/p' | grep -v '^ *#'`：顯示 trivy 區塊中未註解的設定

## 8. 讓 Harbor 所有元件信任內部 Root CA


這樣第 9 章 Harbor 以 https 連 Nexus（Step CA 簽發的憑證）時才能驗證憑證。


```bash
grep -q '^storage_service:' harbor.yml \
  || printf \
    '\nstorage_service:\n  ca_bundle: /etc/pki/ca-trust/source/anchors/internal-root-ca.crt\n' \
    >> harbor.yml
sed -n '/^storage_service:/,/ca_bundle/p' harbor.yml
```

- `grep -q '^storage_service:' harbor.yml ||`：已有 storage_service 區塊就略過
- `storage_service.ca_bundle`：prepare 會把這個檔案注入所有元件（core、jobservice、registry…）的信任清單
- `/etc/pki/ca-trust/source/anchors/internal-root-ca.crt`：第 3 章放入系統信任清單的 Root CA
- 儲存後端仍是預設的本機檔案系統，只加 ca_bundle

## 9. 限制 Harbor 設定檔的權限

```bash
chmod 0600 harbor.yml
```

- `chmod 0600`：harbor.yml 內含密碼，只有 root 可讀

## 10. 檢查設定檔的修改結果

```bash
grep -nE \
  '^(hostname|#http|#  port|https|  port|  certificate|  private_key|harbor_admin_password|data_volume|metric|  enabled|  path)' \
  harbor.yml \
  | sed -E 's/(harbor_admin_password: ).*/\1***/'
sed -n '/^database:/,/^  password:/p' harbor.yml | sed -E 's/(password: ).*/\1***/'
grep -A4 '^log:' harbor.yml
```

- `grep -nE '^(...)'`：列出前面步驟修改過的設定行與行號
- `sed -E 's/(...password: ).*/\1***/'`：密碼欄位以 *** 遮蔽
- `grep -A4 '^log:'`：顯示 log 區塊

## 11. 固定 Harbor 網路的 bridge 名稱，並限制對外發布的埠


Harbor 的 prepare 每次都會重寫 docker-compose.yml 並發布 80:8080；override 檔不會被覆寫，install.sh 執行 docker compose up 時會自動合併。


```bash
cat > /opt/harbor/docker-compose.override.yml <<'YAML'
services:
  proxy:
    ports: !override
      - "443:8443"
      - "0.0.0.0:9090:9090"
networks:
  harbor:
    driver_opts:
      com.docker.network.bridge.name: harbor0
YAML
```

- `docker-compose.override.yml`：docker compose 自動合併的覆寫檔
- `ports: !override`：整份取代 proxy 原本的埠清單，而不是附加
- `"443:8443"`：只開 https，不開 80
- `"0.0.0.0:9090:9090"`：metrics 只發布在 IPv4
- `com.docker.network.bridge.name: harbor0`：Harbor 網路的 bridge 介面固定叫 harbor0，供下一步的防火牆規則指定

## 12. 設定防火牆，限制 metrics 來源並讓 Harbor 網路無法上網


在安裝前先設好：Docker 發布的埠與容器對外連線都不經過 firewalld zone 規則，要用 DOCKER-USER chain 控制。


```bash
firewall-cmd --permanent --direct --add-chain ipv4 filter DOCKER-USER
firewall-cmd --permanent --direct --add-rule ipv4 filter DOCKER-USER 0 -i ens18 -p tcp \
  -m conntrack --ctorigdstport 9090 --ctdir ORIGINAL ! -s 10.0.0.0/24 -j DROP
firewall-cmd --permanent --direct --add-rule ipv4 filter DOCKER-USER 0 -i harbor0 ! -o harbor0 \
  -m conntrack --ctstate NEW -j DROP
firewall-cmd --reload
firewall-cmd --direct --get-all-rules
```

- `--permanent --direct`：永久的 direct 規則，直接寫入 iptables
- `--add-chain ipv4 filter DOCKER-USER`：建立 DOCKER-USER chain，Docker 轉送封包前會先經過它
- `0`：規則優先序
- `-i ens18 -p tcp -m conntrack --ctorigdstport 9090 --ctdir ORIGINAL ! -s 10.0.0.0/24 -j DROP`：從 ens18 進來、原始目的埠為 9090（Docker DNAT 之前）的連線，來源不是 10.0.0.0/24 就丟棄；只有內網可存取 metrics
- `-i harbor0 ! -o harbor0 -m conntrack --ctstate NEW -j DROP`：丟棄 Harbor 網路往外發起的新連線（離線）；外部連進 Harbor 的回應封包不是 NEW，不受影響
- `--reload`：套用永久規則
- `--get-all-rules`：列出目前的 direct 規則

## 13. 安裝 Harbor

```bash
./install.sh --with-trivy
```

- `--with-trivy`：一併安裝 Trivy 弱點掃描

## 14. 等待所有容器轉為 healthy


安裝後 nginx 與 jobservice 會因啟動順序短暫重啟。


```bash
for i in $(seq 1 36); do
  grep -q -e Restarting -e starting <<<"$(docker compose ps --format '{{.Status}}')" || break
  sleep 5
done
docker compose ps --format 'table {{.Name}}\t{{.Status}}'
```

- `seq 1 36` 與 `sleep 5`：每 5 秒檢查一次，最多等 3 分鐘
- `grep -q -e Restarting -e starting`：還有容器在重啟或健康檢查啟動中就繼續等，否則 `break`
- `<<<"$(...)"`：把狀態清單當成 grep 的輸入，避免 `| grep -q` 提早結束造成 SIGPIPE
- `--format 'table {{.Name}}\t{{.Status}}'`：列出各容器名稱與狀態

![安裝完成後登入 Harbor](./img/harbor-05-14-projects.png)

*畫面佐證：安裝完成後登入 Harbor*

## 15. 確認 Harbor 網路與發布的埠符合設定

```bash
docker network inspect harbor_harbor --format \
  '{{.Name}} bridge={{index .Options "com.docker.network.bridge.name"}}'
docker port nginx
```

- `harbor_harbor`：Harbor 網路，bridge 名稱應為 harbor0
- `docker port nginx`：proxy 容器（nginx）應只發布 443 與 9090
