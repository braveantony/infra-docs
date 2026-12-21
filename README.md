# infra-docs

Step CA + Harbor + Nexus 建置與維運手冊的 Docusaurus 網站，發布於 GitHub Pages。

- `docs/intro.md`、`architecture.md`、`sop.md`、`checklists.md`：手寫頁面，分別依照 anthropics/knowledge-work-plugins 的
  `engineering/documentation`、`engineering/system-design`、`operations/process-doc`、`engineering/deploy-checklist` 技能撰寫。
- `docs/stepca/`、`docs/harbor/`、`docs/nexus/`、`docs/verification.md`：由 `tools/gen.py` 從實機驗證過的指令檔自動產生，請勿手動修改。例外：各元件的 `overview.md`（總覽）與 `operations.md`（維運與疑難排解）是手寫頁；front matter 的 `source_sha256` 記錄對應手冊段落的指紋，手冊改了產生器會失敗，提醒同步。

## 重新產生與建置

```bash
python3 -I tools/gen.py <Infra repo 路徑>   # 產生頁面，並遮蔽內部主機名稱、IP 與帳號；有殘留就失敗
                                         # 遮蔽規則在 Infra repo 的 tools/docs-redact.json，不放在這個公開 repo
npm ci && npm run build
```

推送到 `main` 後，GitHub Actions 會再檢查一次是否殘留內部識別資訊，然後建置並部署到 GitHub Pages。檢查用的樣式存在 repository secret `LEAK_PATTERN`；沒有設定時，部署會失敗。
