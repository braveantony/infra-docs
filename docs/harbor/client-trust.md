---
title: "附錄 B Client 信任 Root CA"
source_sha256: 4b183f9bcfea
sidebar_position: 98
---

# 附錄 B　Client 信任 Root CA

:::caution 範例值
本頁的主機名稱、IP、檔名都是範例值，請換成你環境的實際值。
:::

Root CA 只要信任一次，之後 Harbor 憑證怎麼續簽，client 都不用再改。

## 取得 Root CA

任選一個來源：

- **Harbor API**：`https://harbor.example.internal/api/v2.0/systeminfo/getcert`，做法見[第 11 章第 2 步](./11-client-pull.md)。
- **Harbor 主機**：`/etc/pki/ca-trust/source/anchors/internal-root-ca.crt`。
- **Step CA**：`https://ca.example.internal:9000/roots.pem`。

例如從 Step CA 下載，並顯示指紋：

```bash
curl -sk https://ca.example.internal:9000/roots.pem -o internal-root-ca.crt
openssl x509 -in internal-root-ca.crt -noout -fingerprint -sha256
```

- `-k`：這時還不信任 Root CA，只能不驗證憑證下載，所以一定要核對指紋。
- 指紋以 CA 主機上顯示的為準；不同就不要使用這個檔案。

## 依工具或作業系統加入信任

只要做你使用的那一種。Firefox、Windows、macOS 的做法還沒有在實機驗證過。

### Docker

```bash
sudo mkdir -p /etc/docker/certs.d/harbor.example.internal
sudo cp internal-root-ca.crt /etc/docker/certs.d/harbor.example.internal/ca.crt
```

### rootless Podman

```bash
mkdir -p ~/.config/containers/certs.d/harbor.example.internal
cp internal-root-ca.crt ~/.config/containers/certs.d/harbor.example.internal/ca.crt
```

### RHEL、Rocky、Fedora

```bash
sudo cp internal-root-ca.crt /etc/pki/ca-trust/source/anchors/
sudo update-ca-trust
```

### Ubuntu、Debian

```bash
sudo cp internal-root-ca.crt /usr/local/share/ca-certificates/internal-root-ca.crt
sudo update-ca-certificates
```

### Linux 上的 Chrome、Chromium

憑證資料庫不存在時，先建立。已經有資料庫的不會動到：

```bash
mkdir -p ~/.pki/nssdb
[ -f ~/.pki/nssdb/cert9.db ] || certutil -d sql:$HOME/.pki/nssdb -N --empty-password
```

加入 Root CA：

```bash
certutil -d sql:$HOME/.pki/nssdb -A -t "C,," -n internal-root -i internal-root-ca.crt
```

- `certutil`：RHEL、Rocky 在 `nss-tools` 套件，Ubuntu、Debian 在 `libnss3-tools` 套件。

### Linux 上的 Firefox

設定 → 隱私權與安全性 → 憑證 → 檢視憑證 → 憑證機構 → 匯入，勾選「信任由此憑證機構來辨識網站」。

### Windows

以系統管理員開啟 PowerShell。Chrome 與 Edge 使用系統信任。

```powershell
Import-Certificate -FilePath .\internal-root-ca.crt `
  -CertStoreLocation Cert:\LocalMachine\Root
```

### macOS

Safari 與 Chrome 使用系統鑰匙圈。

```bash
sudo security add-trusted-cert -d -r trustRoot \
  -k /Library/Keychains/System.keychain internal-root-ca.crt
```
