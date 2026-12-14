---
title: "第 5 章 安裝 Harbor v2.15.5（離線網路，含 Trivy 離線模式與 metrics）"
sidebar_position: 5
---

# 第 5 章　安裝 Harbor v2.15.5（離線網路，含 Trivy 離線模式與 metrics）

:::info 執行位置
主機 `10.0.0.71`，身分 `root`。本頁指令與 Harbor 驗證時錄影執行的指令檔相同（`harbor/steps/05-install-harbor.sh`）。
:::

## 1. 下載 offline 安裝包到 /var/tmp

```bash
cd /var/tmp
curl -sSfLO https://github.com/goharbor/harbor/releases/download/v2.15.5/harbor-offline-installer-v2.15.5.tgz
```

## 2. 以 GitHub release 公布的 sha256 驗證安裝包完整性

```bash
echo "18f9d4c47ad603743591e814b6c32136532ba7670132a94f4d9661f0fe46882c  harbor-offline-installer-v2.15.5.tgz" | sha256sum -c -
```

## 3. 解壓縮到 /opt/harbor

```bash
tar -xzf harbor-offline-installer-v2.15.5.tgz -C /opt
ls /opt/harbor
```

## 4. 產生 Harbor admin 與資料庫的隨機密碼，存成只有 root 可讀的檔案（不顯示在畫面上）

```bash
install -d -m 0700 /etc/harbor/secrets
[ -s /etc/harbor/secrets/admin-password ] || (umask 077; printf 'Hb%s1\n' "$(openssl rand -hex 12)" > /etc/harbor/secrets/admin-password)
[ -s /etc/harbor/secrets/db-password ] || (umask 077; openssl rand -hex 16 > /etc/harbor/secrets/db-password)
ls -l /etc/harbor/secrets
```

## 5. 由範本建立 harbor.yml：主機名稱、只開 https、憑證路徑、密碼、資料目錄

```bash
cd /opt/harbor
cp harbor.yml.tmpl harbor.yml
sed -i 's|^hostname: .*|hostname: harbor.example.internal|' harbor.yml
sed -i '/^http:/,/^  port: 80/ s|^|#|' harbor.yml
sed -i 's|^  certificate: .*|  certificate: /etc/harbor/pki/harbor.crt|; s|^  private_key: .*|  private_key: /etc/harbor/pki/harbor.key|' harbor.yml
sed -i "s|^harbor_admin_password: .*|harbor_admin_password: $(cat /etc/harbor/secrets/admin-password)|" harbor.yml
sed -i "/^database:/,/^  password:/ s|^  password: .*|  password: $(cat /etc/harbor/secrets/db-password)|" harbor.yml
sed -i 's|^data_volume: .*|data_volume: /var/lib/harbor|' harbor.yml
```

## 6. 啟用 metrics（port 9090，路徑 /metrics）

```bash
sed -i 's|^# metric:|metric:|; s|^#   enabled: false|  enabled: true|; s|^#   port: 9090|  port: 9090|; s|^#   path: /metrics|  path: /metrics|' harbor.yml
```

## 7. Trivy 改為離線模式：不自動下載漏洞資料庫與 Java 資料庫，掃描時也不連網

```bash
sed -i 's|^  skip_update: false|  skip_update: true|; s|^  skip_java_db_update: false|  skip_java_db_update: true|; s|^  offline_scan: false|  offline_scan: true|' harbor.yml
sed -n '/^trivy:/,/^  timeout/p' harbor.yml | grep -v '^ *#'
```

## 8. 讓 Harbor 所有元件（core、jobservice、registry…）信任內部 Root CA：prepare 會把 storage_service.ca_bundle 指定的檔案注入各容器的信任清單，


第 9 章 Harbor 以 https 連 Nexus（Step CA 簽發的憑證）時才能驗證憑證；儲存後端仍是預設的本機檔案系統


```bash
grep -q '^storage_service:' harbor.yml || printf '\nstorage_service:\n  ca_bundle: /etc/pki/ca-trust/source/anchors/internal-root-ca.crt\n' >> harbor.yml
sed -n '/^storage_service:/,/ca_bundle/p' harbor.yml
```

## 9. harbor.yml 內含密碼，權限改為只有 root 可讀

```bash
chmod 0600 harbor.yml
```

## 10. 檢查修改結果（密碼欄位以 *** 遮蔽）

```bash
grep -nE '^(hostname|#http|#  port|https|  port|  certificate|  private_key|harbor_admin_password|data_volume|metric|  enabled|  path)' harbor.yml | sed -E 's/(harbor_admin_password: ).*/\1***/'
sed -n '/^database:/,/^  password:/p' harbor.yml | sed -E 's/(password: ).*/\1***/'
grep -A4 '^log:' harbor.yml
```

## 11. 用 docker-compose.override.yml 固定 Harbor 網路的 bridge 名稱為 harbor0，並重新定義對外埠：只開 443 與 IPv4 的 9090，不開 80


（Harbor 的 prepare 每次都會重寫 docker-compose.yml 並發布 80:8080，override 檔不會被覆寫；install.sh 執行 docker compose up 時會自動合併）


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

## 12. 在安裝前先設好 DOCKER-USER 規則（Docker 發布的埠與容器對外連線都不經過 firewalld zone 規則）：


(a) 只允許 10.0.0.0/24 從 ens18 存取 metrics 9090


(b) 離線：丟棄 Harbor 網路（harbor0）往外發起的新連線；外部連進 Harbor 的回應封包不受影響


```bash
firewall-cmd --permanent --direct --add-chain ipv4 filter DOCKER-USER
firewall-cmd --permanent --direct --add-rule ipv4 filter DOCKER-USER 0 -i ens18 -p tcp -m conntrack --ctorigdstport 9090 --ctdir ORIGINAL ! -s 10.0.0.0/24 -j DROP
firewall-cmd --permanent --direct --add-rule ipv4 filter DOCKER-USER 0 -i harbor0 ! -o harbor0 -m conntrack --ctstate NEW -j DROP
firewall-cmd --reload
firewall-cmd --direct --get-all-rules
```

## 13. 執行安裝（含 Trivy 弱點掃描）

```bash
./install.sh --with-trivy
```

## 14. 等待所有容器轉為 healthy（安裝後 nginx 與 jobservice 會因啟動順序短暫重啟，最多等 3 分鐘）

```bash
for i in $(seq 1 36); do grep -q -e Restarting -e starting <<<"$(docker compose ps --format '{{.Status}}')" || break; sleep 5; done
docker compose ps --format 'table {{.Name}}\t{{.Status}}'
```

![安裝完成後登入 Harbor](./img/harbor-05-14-projects.png)

*畫面佐證：安裝完成後登入 Harbor*

## 15. 確認 Harbor 網路的 bridge 為 harbor0，proxy 只發布 443 與 9090

```bash
docker network inspect harbor_harbor --format '{{.Name}} bridge={{index .Options "com.docker.network.bridge.name"}}'
docker port nginx
```
