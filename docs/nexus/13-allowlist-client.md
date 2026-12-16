---
title: "第 13 章 在乾淨的 client 驗證 Docker Hub 白名單"
sidebar_position: 13
---

# 第 13 章　在乾淨的 client 驗證 Docker Hub 白名單

:::info 執行位置
主機 `10.0.0.71`，身分 `ops`。本頁指令與 Nexus Repository 驗證時錄影執行的指令檔相同（`nexus/steps/13-allowlist-client.sh`）。
:::
:::caution 範例值
本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。
:::

## 1. 在 10.0.0.4 建立全新的帳號 pulltest，當作乾淨的 client

```bash
ssh -n 10.0.0.4 'if id pulltest >/dev/null 2>&1; then sudo loginctl disable-linger pulltest; sudo pkill -u pulltest; sleep 3; sudo userdel -r pulltest 2>/dev/null; fi
sudo useradd -m -s /bin/bash pulltest && sudo loginctl enable-linger pulltest
grep "^pulltest:" /etc/subuid
sudo -iu pulltest sh -c "echo home: \$(ls -A ~ | tr \"\n\" \" \"); XDG_RUNTIME_DIR=/run/user/\$(id -u) podman images --format x | wc -l | sed \"s/^/images: /\"; ls ~/.config/containers 2>&1 | sed -n 1p"'
```

- 新帳號沒有信任過 Root CA、沒有登入資訊、沒有任何 image，等同一台全新的 client
- `enable-linger`：讓 pulltest 有自己的 systemd user session，rootless podman 才能正常運作
- 帳號已存在（重跑時）先刪除再重建，確保每次都從乾淨狀態開始

## 2. 設定之後各步驟共用的變數與函式

```bash
R=harbor.example.internal/dockerhub
H=https://harbor.example.internal/api/v2.0
U=https://nexus.example.internal/service/rest/v1
C() { printf '%s\n' 'export XDG_RUNTIME_DIR=/run/user/$(id -u)' "$*" | ssh 10.0.0.4 'sudo -iu pulltest bash -s'; }
pull() { C podman rmi -i "$R/$1" >/dev/null 2>&1; OUT=$(C podman pull -q "$R/$1" 2>&1); RC=$?; echo "pull $1 → $(tail -n1 <<<"$OUT")"; return $RC; }
HA() { curl -s -K <(sudo cat /etc/harbor/secrets/admin-password | sed 's/^/user = "admin:/; s/$/"/') "$@"; }
NA() { curl -s -K <(ssh -n 10.0.0.72 "sudo su - nexus -c 'podman secret inspect --showsecret --format {{.SecretData}} nexus-admin'" 2>/dev/null | sed -n 's/^  password: //p' | base64 -d | sed 's/^/user = "admin:/; s/$/"/') "$@"; }
hclear() { HA -o /dev/null -X DELETE "$H/projects/dockerhub/repositories/${1//\//%252F}"; }
hcount() { HA "$H/projects/dockerhub/repositories/${1//\//%252F}/artifacts?page_size=100" | jq 'if type == "array" then length else 0 end'; }
nclear() { for id in $(NA "$U/search?repository=dockerhub-proxy&name=$1" | jq -r '.items[].id'); do NA -o /dev/null -X DELETE "$U/components/$id"; done; }
ncount() { NA "$U/search?repository=dockerhub-proxy&name=$1&version=$2" | jq '.items | length'; }
rule() { NA "$U/routing-rules/dockerhub-allowlist" | jq -c "$1" | NA -o /dev/null -w "allowlist update: HTTP %{http_code}\n" -H 'Content-Type: application/json' -X PUT -d @- "$U/routing-rules/dockerhub-allowlist"; }
cache() {
  for i in $(seq 1 18); do
    HC=$(hcount $1); NC=$(ncount $1 $2); [ "$((HC > 0))$((NC > 0))" = "$3" ] && break; sleep 5
  done
  echo "cached in Harbor: $HC artifacts, in Nexus: $NC components"; [ "$((HC > 0))$((NC > 0))" = "$3" ]
}
```

- `C <指令>`：在乾淨的 client（10.0.0.4 的 pulltest）執行
- `pull <image>`：client 先刪除本機的 image，再經 Harbor 拉取，顯示最後一行結果
- `HA`、`NA`：以 Harbor、Nexus 的 admin 呼叫 API，準備各情境的快取狀態；密碼從 secret 讀入，不出現在畫面
- `hclear`／`nclear`：刪除 Harbor／Nexus 上這個 image 的快取
- `rule`：修改白名單（以 jq 改 matchers）
- `cache <image> <tag> <Harbor><Nexus>`：等到快取狀態符合情境（最多 90 秒）並顯示筆數；1 是有、0 是沒有，例如 `10` 是只有 Harbor 有
- Harbor 在拉取完成後才於背景寫入快取，所以要等待，不能拉完立刻檢查

## 3. client 從 Harbor 下載 Root CA，核對指紋後設為信任

```bash
FP=83:55:0A:D9:82:32:21:5A:7E:60:21:29:3B:6B:C2:C8:EF:5C:38:C5:C7:AC:39:27:B1:ED:2C:BF:71:DC:FE:B0
C "curl -sSk https://harbor.example.internal/api/v2.0/systeminfo/getcert -o /tmp/root_ca.crt
openssl x509 -in /tmp/root_ca.crt -noout -fingerprint -sha256 | grep '=$FP\$' \
  && install -D -m 0644 /tmp/root_ca.crt ~/.config/containers/certs.d/harbor.example.internal/ca.crt"
```

- 與 Harbor 第 11 章第 2 步相同

## 4. 沒有登入時拉取，Harbor 要求登入

```bash
! pull library/alpine:3.21 && grep -q unauthorized <<<"$OUT" \
  && echo "PASS: pulling without login is refused (unauthorized)"
```

## 5. 管理員交付 robot 密碼，client 以 robot 帳號登入

```bash
sudo cat /etc/harbor/secrets/robot-client-pull \
  | ssh 10.0.0.4 "sudo -iu pulltest sh -c 'umask 077; mkdir -p ~/harbor-client; cat > ~/harbor-client/robot-client-pull'"
C 'podman login --password-stdin -u "robot\$dockerhub+client-pull" harbor.example.internal < ~/harbor-client/robot-client-pull'
```

- 密碼經管線從 Harbor 主機送到 client 的 0600 檔案，不出現在畫面
- 與 Harbor 第 10 章第 6 步、第 11 章第 3 步相同

## 6. 白名單內、Harbor 與 Nexus 都沒有快取：拉得到

```bash
hclear library/alpine; nclear library/alpine
cache library/alpine 3.19 00 && pull library/alpine:3.19 && cache library/alpine 3.19 11 \
  && echo "PASS: allowed, cached nowhere: pulled from Docker Hub through Nexus and Harbor"
```

## 7. 白名單內、只有 Harbor 有快取：拉得到

```bash
pull library/alpine:3.20 >/dev/null; cache library/alpine 3.20 11 >/dev/null; nclear library/alpine
cache library/alpine 3.20 10 && pull library/alpine:3.20 \
  && echo "PASS: allowed, cached only in Harbor: pulled"
```

- Harbor 每次都先向 Nexus 確認，所以 Nexus 沒有快取時，會再向 Docker Hub 取得

## 8. 白名單內、只有 Nexus 有快取：拉得到

```bash
pull library/alpine:3.18 >/dev/null; cache library/alpine 3.18 11 >/dev/null; hclear library/alpine
cache library/alpine 3.18 01 && pull library/alpine:3.18 \
  && echo "PASS: allowed, cached only in Nexus: pulled"
```

## 9. 白名單內、Harbor 與 Nexus 都有快取：拉得到

```bash
pull library/alpine:3.21 >/dev/null
cache library/alpine 3.21 11 && pull library/alpine:3.21 \
  && echo "PASS: allowed, cached in both: pulled"
```

## 10. 白名單外、Harbor 與 Nexus 都沒有快取：not found

```bash
hclear library/redis; nclear library/redis
cache library/redis 7.4-alpine 00 && ! pull library/redis:7.4-alpine && grep -q "not found" <<<"$OUT" \
  && echo "PASS: not allowed, cached nowhere: not found"
```

## 11. 白名單外、只有 Harbor 有快取：not found

```bash
rule '.matchers += ["^/v2/library/nginx/.*"]'; pull library/nginx:1.27-alpine >/dev/null
cache library/nginx 1.27-alpine 11 >/dev/null; rule '.matchers -= ["^/v2/library/nginx/.*"]'; nclear library/nginx
cache library/nginx 1.27-alpine 10 && ! pull library/nginx:1.27-alpine && grep -q "not found" <<<"$OUT" \
  && echo "PASS: not allowed, cached only in Harbor: not found, the Harbor copy is not served"
```

- 先暫時把 nginx 加入白名單拉一次讓兩邊都留下快取，再移出白名單並刪除 Nexus 的快取

## 12. 白名單外、只有 Nexus 有快取：not found

```bash
rule '.matchers += ["^/v2/library/nginx/.*"]'; pull library/nginx:1.27-alpine >/dev/null
cache library/nginx 1.27-alpine 11 >/dev/null; rule '.matchers -= ["^/v2/library/nginx/.*"]'; hclear library/nginx
cache library/nginx 1.27-alpine 01 && ! pull library/nginx:1.27-alpine && grep -q "not found" <<<"$OUT" \
  && echo "PASS: not allowed, cached only in Nexus: not found, the Nexus copy is not served"
```

## 13. 加入白名單後立即拉得到

```bash
rule '.matchers += ["^/v2/library/nginx/.*"]'
pull library/nginx:1.27-alpine && cache library/nginx 1.27-alpine 11 \
  && echo "PASS: added to the allowlist: pulled right away, no restart"
```

## 14. 移出白名單後立即被擋，即使 Harbor 與 Nexus 都有快取

```bash
rule '.matchers -= ["^/v2/library/nginx/.*"]'
cache library/nginx 1.27-alpine 11 && ! pull library/nginx:1.27-alpine && grep -q "not found" <<<"$OUT" \
  && echo "PASS: removed from the allowlist: not found right away, even though both hold a copy"
```

## 15. 只允許單一 tag：redhat/ubi10:10.3 拉得到

```bash
pull redhat/ubi10:10.3 && C podman run --rm $R/redhat/ubi10:10.3 cat /etc/redhat-release \
  && echo "PASS: the allowed tag redhat/ubi10:10.3 pulls and runs"
```

## 16. 只允許單一 tag：同一個 image 的其他 tag（latest）被擋

```bash
! pull redhat/ubi10:latest && grep -q "not found" <<<"$OUT" \
  && echo "PASS: redhat/ubi10:latest is not allowed: not found"
```

## 17. 白名單外的其他 image：redhat/ubi9 被擋

```bash
! pull redhat/ubi9:9.9 && grep -q "not found" <<<"$OUT" \
  && echo "PASS: redhat/ubi9 is not allowed: not found"
```

## 18. 省略 library/ 的寫法也拉得到

```bash
pull alpine:3.21 && echo "PASS: alpine:3.21 without library/ pulls"
```

## 19. 白名單內但 tag 不存在：也是 not found

```bash
! pull library/alpine:0.0-nonexistent && grep -q "not found" <<<"$OUT" \
  && echo "PASS: a nonexistent tag also gives not found; check the tag on Docker Hub before suspecting the allowlist"
```

## 20. 以 digest 拉取允許的 tag：拉得到

```bash
D103=$(curl -s https://hub.docker.com/v2/repositories/redhat/ubi10/tags/10.3 | jq -r .digest)
pull redhat/ubi10@$D103 && echo "PASS: redhat/ubi10@<digest of 10.3> pulls"
```

## 21. 已知限制：知道其他版本的 digest 時，同一個 image 的其他版本也拉得到

```bash
D102=$(curl -s https://hub.docker.com/v2/repositories/redhat/ubi10/tags/10.2 | jq -r .digest)
pull redhat/ubi10@$D102 && echo "PASS: known limitation confirmed: redhat/ubi10@<digest of 10.2> pulls"
```

- 白名單必須放行 `manifests/sha256:...`，拉取多平台 image 才會成功；Routing Rule 只看路徑，分不出 digest 屬於哪個 tag
- 需要嚴格限制版本時，改用 Harbor 一般專案，由管理員複製允許的 image

## 22. 清除 client 帳號，讓 10.0.0.4 回到原狀

```bash
C podman logout harbor.example.internal
ssh -n 10.0.0.4 'sudo loginctl disable-linger pulltest; sudo pkill -u pulltest; sleep 3; sudo userdel -r pulltest 2>/dev/null
! id pulltest 2>/dev/null && [ ! -d /home/pulltest ] && echo "PASS: pulltest and its home directory are removed from the client"'
```

- 白名單已在第 14 步還原；Harbor 與 Nexus 的快取依各自的保留政策清除
