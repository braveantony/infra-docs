// @ts-check
const {themes: prismThemes} = require('prism-react-renderer');

/** @type {import('@docusaurus/types').Config} */
module.exports = {
  title: '內部平台建置與維運手冊',
  tagline: 'Step CA + Harbor + Nexus：自動續簽憑證、離線弱點掃描、Docker Hub 快取',
  url: 'https://braveantony.github.io',
  baseUrl: '/infra-docs/',
  organizationName: 'braveantony',
  projectName: 'infra-docs',
  trailingSlash: false,
  onBrokenLinks: 'throw',
  markdown: {mermaid: true, format: 'detect', hooks: {onBrokenMarkdownLinks: 'throw'}},
  themes: ['@docusaurus/theme-mermaid'],
  clientModules: [require.resolve('./src/clientModules/mermaidZoom.js')],
  i18n: {defaultLocale: 'zh-Hant', locales: ['zh-Hant']},
  presets: [
    ['classic', /** @type {import('@docusaurus/preset-classic').Options} */ ({
      docs: {routeBasePath: '/', sidebarPath: require.resolve('./sidebars.js')},
      blog: false,
      theme: {customCss: require.resolve('./src/css/custom.css')},
    })],
  ],
  themeConfig: /** @type {import('@docusaurus/preset-classic').ThemeConfig} */ ({
    navbar: {
      title: '內部平台建置與維運手冊',
      items: [
        {type: 'doc', docId: 'architecture', label: '架構', position: 'left'},
        {type: 'doc', docId: 'sop', label: '建置 SOP', position: 'left'},
        {type: 'doc', docId: 'checklists', label: '檢查清單', position: 'left'},
        {href: 'https://github.com/braveantony/infra-docs', label: 'GitHub', position: 'right'},
      ],
    },
    footer: {style: 'dark', copyright: '內容由實機驗證過的指令檔自動產生；主機名稱與 IP 為範例值。'},
    prism: {theme: prismThemes.github, darkTheme: prismThemes.dracula, additionalLanguages: ['bash', 'yaml', 'json', 'ini', 'nginx']},
    mermaid: {theme: {light: 'neutral', dark: 'dark'}, options: {themeVariables: {fontSize: '18px'}, flowchart: {useMaxWidth: true, nodeSpacing: 40, rankSpacing: 50, wrappingWidth: 400}}},
  }),
};
