---
title: "附錄 B 附錄 B  修改 Nexus 主設定（ConfigMap），須重啟服務才生效"
sidebar_position: 12
---

# 附錄 B　附錄 B  修改 Nexus 主設定（ConfigMap），須重啟服務才生效

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/91-config-change-restart.sh`）。
:::

## 1. 設定環境變數，備份目前的 ConfigMap；Nexus 主設定（nexus.properties、logback.xml）與啟動參數都不支援熱重載，必須重啟 Pod

```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
cd ~/.config/containers/systemd
cp -p nexus-config.yaml nexus-config.yaml.$(date +%Y%m%d%H%M%S)
podman exec nexus-nexus grep -c '<maxHistory>30</maxHistory>' /nexus-data/etc/logback/logback.xml
```

## 2. 修改設定（範例：Nexus log 保留天數 30 改為 31），驗證：Nexus 沒有設定檢查指令，這裡用 xmllint 檢查 logback.xml 是合法的 XML

```bash
sed -i 's#<maxHistory>30</maxHistory>#<maxHistory>31</maxHistory>#' nexus-config.yaml
awk '/^  logback.xml: \|/{f=1;next} f{sub(/^    /,"");print}' nexus-config.yaml > logback.check
xmllint --noout logback.check && echo "logback.xml is well-formed"
rm -f logback.check
grep -c '<maxHistory>31</maxHistory>' nexus-config.yaml
```

## 3. 重啟服務：Quadlet 重新執行 kube play，把 ConfigMap 內容寫進 volume，Nexus 以新設定啟動；等待 Nexus 就緒

```bash
systemctl --user restart nexus.service
for i in $(seq 1 60); do curl -sf --cacert ~/root_ca.crt -o /dev/null https://nexus.example.internal/service/rest/v1/status && break; sleep 5; done
systemctl --user is-active nexus.service
```

## 4. 確認新設定生效：容器內的 logback.xml 已是 31 天，且舊的 30 天不見了

```bash
podman exec nexus-nexus grep -c '<maxHistory>31</maxHistory>' /nexus-data/etc/logback/logback.xml
if podman exec nexus-nexus grep -q '<maxHistory>30</maxHistory>' /nexus-data/etc/logback/logback.xml; then echo "FAIL: old value still present"; exit 1; else echo "PASS: restart applied the new Nexus main config"; fi
```

## 5. 還原成規格要求的 30 天並再重啟一次

```bash
sed -i 's#<maxHistory>31</maxHistory>#<maxHistory>30</maxHistory>#' nexus-config.yaml
systemctl --user restart nexus.service
for i in $(seq 1 60); do curl -sf --cacert ~/root_ca.crt -o /dev/null https://nexus.example.internal/service/rest/v1/status && break; sleep 5; done
podman exec nexus-nexus grep -c '<maxHistory>30</maxHistory>' /nexus-data/etc/logback/logback.xml
```
