/** @type {import('@docusaurus/plugin-content-docs').SidebarsConfig} */
// 左側選單：最上層依讀者要做的事分類（認識平台、建置、維運、疑難排解、驗證與檢查），每一類底下再分元件。
// 選單名稱可以比頁面標題短（doc(id, 名稱)），例如省略元件名稱與「附錄 X」；頁面標題不變，內文提到的「附錄 E」仍找得到。
// 每一頁都必須出現在這裡；tools/gen.py 會檢查，漏掉的頁面會讓產生失敗。
const group = (label, items, collapsed = true) => ({type: 'category', label, collapsed, items});
const doc = (id, label) => ({type: 'doc', id, label});
// 建置底下的元件分類，點名稱進到該元件的總覽頁
const component = (label, id, items) => ({type: 'category', label, collapsed: true, link: {type: 'doc', id: `${id}/overview`}, items});

module.exports = {
  docs: [
    'intro',
    group('認識平台', [
      'architecture',
      doc('nexus/about-allowlist-digest', '關於白名單與 digest'),
      doc('harbor/about-latest', '關於 latest 與更新時間'),
    ], false),
    group('建置', [
      'sop',
      component('Step CA', 'stepca', ['stepca/account', 'stepca/init-ca', 'stepca/service']),
      component('Harbor', 'harbor', [
        'harbor/remove-podman', 'harbor/docker', 'harbor/step-client', 'harbor/first-cert', 'harbor/install-harbor',
        'harbor/trivy-db', 'harbor/service', 'harbor/auto-renew', 'harbor/proxy-cache', 'harbor/client-robot',
        'harbor/client-pull', 'harbor/trivy-auto-update',
        doc('harbor/proxy-cache-api', '以 API 建立 Proxy Cache 設定'),
      ]),
      component('Nexus Repository', 'nexus', [
        'nexus/account', 'nexus/host-prep', 'nexus/ca-token', 'nexus/pki', 'nexus/config', 'nexus/service',
        'nexus/admin', 'nexus/retention', 'nexus/repo', 'nexus/docker-proxy', 'nexus/trivy-db-proxy', 'nexus/allowlist',
        'nexus/allowlist-client',
        doc('nexus/docker-proxy-api', '以 API 建立 Docker Hub proxy 設定'),
        doc('nexus/allowlist-api', '以 API 設定 Docker Hub 白名單'),
      ]),
    ], false),
    group('維運', [
      group('Step CA', [doc('stepca/operations', '日常維運'), doc('stepca/config-change-restart', '修改 ca.json 並重啟'),
        doc('stepca/config-change-sighup', '修改 ca.json 不重啟'), doc('stepca/backup', '備份')]),
      group('Harbor', [doc('harbor/operations', '日常維運'), doc('harbor/client-trust', 'Client 信任 Root CA')]),
      group('Nexus Repository', [doc('nexus/operations', '日常維運'), doc('nexus/config-change-nginx', '修改 nginx 站台設定'),
        doc('nexus/config-change-restart', '修改 Nexus 主設定'), doc('nexus/backup', '備份'), doc('nexus/restore', '從備份還原')]),
    ], false),
    group('疑難排解', [
      doc('stepca/troubleshooting', 'Step CA'),
      doc('harbor/troubleshooting', 'Harbor'),
      doc('nexus/troubleshooting', 'Nexus Repository'),
    ], false),
    group('驗證與檢查', ['checklists', 'verification', doc('nexus/verify-latest', 'latest 更新時間的驗證過程')], false),
  ],
};
