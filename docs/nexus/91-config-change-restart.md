---
title: "附錄 B 修改 Nexus 主設定"
sidebar_position: 14
---

# 附錄 B　修改 Nexus 主設定

:::info 執行位置
主機 `10.0.0.72`，身分 `nexus`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/91-config-change-restart.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 修改前先備份 Nexus 主設定的 ConfigMap


主設定改完須重啟服務才生效


Nexus 主設定（nexus.properties、logback.xml）與啟動參數都不支援熱重載，必須重啟 Pod


```bash
export XDG_RUNTIME_DIR=/run/user/$(id -u)
cd ~/.config/containers/systemd
cp -p nexus-config.yaml nexus-config.yaml.$(date +%Y%m%d%H%M%S)
podman exec nexus-nexus grep -c '<maxHistory>30</maxHistory>' /nexus-data/etc/logback/logback.xml
```

- `export XDG_RUNTIME_DIR=/run/user/$(id -u)`：systemd user 環境變數，podman 與 systemctl --user 需要
- `cp -p nexus-config.yaml nexus-config.yaml.$(date +%Y%m%d%H%M%S)`：備份檔名加上時間，保留權限與時間戳記
- `podman exec nexus-nexus grep -c '<maxHistory>30</maxHistory>' ...`：確認 container 內目前是 30 天

## 2. 修改設定，並確認修改後仍是合法的設定檔

```bash
sed -i 's#<maxHistory>30</maxHistory>#<maxHistory>31</maxHistory>#' nexus-config.yaml
awk '/^  logback.xml: \|/{f=1;next} f{sub(/^    /,"");print}' nexus-config.yaml > logback.check
xmllint --noout logback.check && echo "logback.xml is well-formed"
rm -f logback.check
grep -c '<maxHistory>31</maxHistory>' nexus-config.yaml
```

- `sed -i 's#<maxHistory>30</maxHistory>#<maxHistory>31</maxHistory>#'`：範例，Nexus log 保留天數 30 改為 31
- `awk '/^  logback.xml: \|/{...}'`：取出 ConfigMap 內的 logback.xml，存成 logback.check
- `xmllint --noout`：Nexus 沒有設定檢查指令，這裡用 xmllint 檢查 logback.xml 是合法的 XML，不輸出內容
- `grep -c '<maxHistory>31</maxHistory>'`：確認 ConfigMap 已改成 31

## 3. 重啟服務，讓 Nexus 以新設定啟動

```bash
systemctl --user restart nexus.service
for i in $(seq 1 60); do
  curl -sf --cacert ~/root_ca.crt \
    -o /dev/null https://nexus.example.internal/service/rest/v1/status \
    && break
  sleep 5
done
systemctl --user is-active nexus.service
```

- `systemctl --user restart nexus.service`：Quadlet 重新執行 kube play，把 ConfigMap 內容寫進 volume
- `for i in $(seq 1 60) ... sleep 5`：每 5 秒檢查一次 Nexus 狀態 API，最多等 5 分鐘
- `is-active`：確認服務在執行中

## 4. 確認新設定已生效

```bash
podman exec nexus-nexus grep -c '<maxHistory>31</maxHistory>' /nexus-data/etc/logback/logback.xml
if podman exec nexus-nexus grep -q '<maxHistory>30</maxHistory>' \
  /nexus-data/etc/logback/logback.xml; then
  echo "FAIL: old value still present"
  exit 1
else
  echo "PASS: restart applied the new Nexus main config"
fi
```

- `grep -c '<maxHistory>31</maxHistory>'`：container 內的 logback.xml 已是 31 天
- `if podman exec nexus-nexus grep -q '<maxHistory>30</maxHistory>' ...`：舊的 30 天必須不見了，否則 FAIL 並中止

## 5. 還原成規格要求的設定

```bash
sed -i 's#<maxHistory>31</maxHistory>#<maxHistory>30</maxHistory>#' nexus-config.yaml
systemctl --user restart nexus.service
for i in $(seq 1 60); do
  curl -sf --cacert ~/root_ca.crt \
    -o /dev/null https://nexus.example.internal/service/rest/v1/status \
    && break
  sleep 5
done
podman exec nexus-nexus grep -c '<maxHistory>30</maxHistory>' /nexus-data/etc/logback/logback.xml
```

- `sed -i 's#<maxHistory>31</maxHistory>#<maxHistory>30</maxHistory>#'`：改回規格要求的 30 天，再重啟一次
- `for i in $(seq 1 60) ... sleep 5`：每 5 秒檢查一次 Nexus 狀態 API，最多等 5 分鐘
- `grep -c '<maxHistory>30</maxHistory>'`：確認 container 內已是 30 天
