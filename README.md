# infra-docs

Step CA + Harbor + Nexus 建置與維運手冊的 Docusaurus 網站，發布於 GitHub Pages。

- 手寫頁面：照 [astack](https://github.com/braveantony/agnet-skills) 的 `writing-documentation` skill 撰寫。
  - `docs/intro.md`（平台總覽）、`architecture.md`（架構）、`sop.md`（建置 SOP）、`checklists.md`（上線檢查清單）。
  - 各元件的 `overview.md`（總覽）、`operations.md`（維運）、`troubleshooting.md`（疑難排解），以及 `docs/harbor/client-trust.md`（Client 信任 Root CA）、`docs/nexus/about-allowlist-digest.md`、`docs/harbor/about-latest.md`（說明頁），`docs/nexus/verify-latest.md`（動手驗證的步驟；`<!-- run: … -->` 裡的指令與執行結果由 `tools/gen.py` 從步驟檔和錄影填入）。
  - `overview.md`、`operations.md`、`troubleshooting.md`、`client-trust.md` 的 front matter 有 `source_sha256`，記錄對應手冊段落的指紋。手冊改了，產生器會失敗，提醒同步更新。
- 自動產生的頁面：各元件的章節頁、附錄頁、`docs/verification.md`，由 `tools/gen.py` 從實機驗證過的指令檔產生，請勿手動修改。
- 左側選單：`sidebars.js` 手寫，每一頁都要列在裡面，漏掉時產生器會失敗。
- 圖片：放在各元件的 `img/`，沒有任何頁面引用的圖片會讓產生器失敗。

## 重新產生與建置

```bash
python3 -I tools/gen.py <Infra repo 路徑>   # 產生頁面，並遮蔽內部主機名稱、IP 與帳號；有殘留就失敗
                                         # 遮蔽規則在 Infra repo 的 tools/docs-redact.json，不放在這個公開 repo
npm ci && npm run build
```

推送到 `main` 後，GitHub Actions 會再檢查一次是否殘留內部識別資訊，然後建置並部署到 GitHub Pages。檢查用的樣式存在 repository secret `LEAK_PATTERN`；沒有設定時，部署會失敗。
