#!/usr/bin/env python3
"""由 Infra repo 中實際驗證過的指令檔與手冊產生 Docusaurus 文件，並遮蔽內部資訊。
用法: python3 -I tools/gen.py <Infra repo 路徑>"""
import json, re, shutil, sys, pathlib

SRC = pathlib.Path(sys.argv[1])
OUT = pathlib.Path(__file__).resolve().parent.parent / "docs"

# 遮蔽規則：內部網域、IP、帳號一律換成文件用的範例值（順序重要：長的先換）
SANITIZE = [
    (r"dockerhub\.snexus\.kubeantony\.com", "dockerhub.nexus.example.internal"),
    (r"snexus\.kubeantony\.com", "nexus.example.internal"),
    (r"sharbor\.kubeantony\.com", "harbor.example.internal"),
    (r"ca\.kubeantony\.com", "ca.example.internal"),
    (r"harbor-pull@kubeantony\.com", "harbor-pull@example.internal"),
    (r"kubeantony-root-ca", "internal-root-ca"),
    (r"kubeantony\.com", "example.internal"),
    (r"Kubeantony Internal CA", "Example Internal CA"),
    (r"kubeantony", "example"),
    (r"192\.168\.11\.", "10.0.0."),
    (r"\bbigred\b", "ops"),
    (r"braveantony", "your-org"),
]
LEAK = re.compile(r"kubeantony|192\.168\.11|bigred|braveantony|sreantony", re.I)

def clean(s):
    for a, b in SANITIZE:
        s = re.sub(a, b, s, flags=re.I)
    return s

COMPONENTS = [
    ("stepca", "Step CA", 1),
    ("harbor", "Harbor", 2),
    ("nexus", "Nexus Repository", 3),
]

def meta(lines):
    m = {}
    for l in lines:
        mm = re.match(r"^#@ (\w+): (.*)$", l)
        if mm:
            m[mm.group(1)] = mm.group(2)
    return m

def parse_steps(text):
    """回傳 [(編號, 說明, 指令)]；指令區塊遇到空行結束（heredoc 內的空行與 # 開頭行不算）"""
    lines = [l for l in text.splitlines() if not l.startswith("#@")]
    items, i = [], 0
    while i < len(lines):
        m = re.match(r"^# (\d+)\. (.*)$", lines[i])
        if not m:
            i += 1
            continue
        num, desc = m.group(1), [m.group(2)]
        i += 1
        while i < len(lines) and re.match(r"^#\s{2,}\S", lines[i]):
            desc.append(lines[i][1:].replace("    ", "", 1) if lines[i].startswith("#    ") else lines[i].lstrip("#").strip())
            i += 1
        code, here = [], None
        while i < len(lines):
            l = lines[i]
            if here is None and (l.strip() == "" or re.match(r"^# \d+\. ", l)):
                break
            code.append(l)
            if here is None:
                h = re.search(r"<<-?\s*'?\"?(\w+)'?\"?", l)
                if h and "<<<" not in l:
                    here = h.group(1)
            elif l.strip() == here:
                here = None
            i += 1
        # 指令下方的「#    - 參數：說明」是參數說明，另外排成清單，不放進程式碼區塊
        params = [re.sub(r"^#\s+- ", "", l) for l in code if re.match(r"^#\s+- ", l)]
        code = [l for l in code if not re.match(r"^#\s+- ", l)]
        items.append((num, desc, "\n".join(code).rstrip(), params))
    return items

def render_desc(lines):
    """說明的後續行：「步驟N：…」排成清單，縮排更深的指令行排成程式碼區塊，其餘為段落"""
    out, code = [], []
    def flush():
        if code:
            out.append("```bash\n" + "\n".join(code) + "\n```")
            code.clear()
    for raw in lines:
        if raw.startswith("  "):
            code.append(raw.strip())
            continue
        flush()
        d = raw.strip()
        m = re.match(r"^步驟(\d+)：(.*)$", d)
        out.append(f"{m.group(1)}. {md_escape(m.group(2))}" if m else "\n" + md_escape(d) + "\n")
    flush()
    return "\n".join(out) + "\n"

def md_inline(s):
    """參數說明：`反引號` 內保留原樣（行內程式碼），其餘依 MDX 規則跳脫"""
    # 網址後面緊接全形標點時，自動連結會把標點與後面的文字一起吃進連結，所以網址一律以行內程式碼呈現
    s = "".join(x if x.startswith("`") else re.sub(r"https?://[A-Za-z0-9._~:/?#@!$&'*+,;=%-]+", lambda m: f"`{m.group(0)}`", x)
                for x in re.split(r"(`[^`]*`)", s))
    parts = re.split(r"(`[^`]*`)", s)
    return "".join(x if x.startswith("`") and x.endswith("`") and len(x) > 1 else md_escape(x) for x in parts)

def md_escape(s):
    return s.replace("<", "&lt;").replace("{", "&#123;").replace("}", "&#125;")

def load_shots():
    """截圖清單：{(頁面, 步驟): [(檔案路徑, 說明)]}。同一個步驟取最新一次有拍到它的存證，
    例如 Nexus 第 10 章第 1–5 步來自實際照網頁點選的 nexus-10-gui 存證，其他步驟來自 capture 存證"""
    shots = {}
    for run in sorted((SRC / "ui-shots" / "evidence").glob("*/shots/manifest.json")):
        if (run.parent / "FAILED").exists():
            continue
        latest = {}
        for m in json.loads(run.read_text(encoding="utf-8")):
            latest.setdefault((m["doc"], str(m["step"])), []).append((run.parent / m["file"], m["caption"]))
        shots.update(latest)
    return shots

SHOTS = load_shots()

def step_page(path, chapter, pos, comp_title, local):
    t = path.read_text(encoding="utf-8")
    m = meta(t.splitlines())
    if m.get("host") == "local":
        m["host"] = local
    title = m.get("title", path.stem)
    label = f"第 {chapter} 章" if chapter.isdigit() else f"附錄 {chapter}"
    title = re.sub(r"^附錄 [A-Z]\s*", "", title)
    out = [f"---\ntitle: \"{label} {title}\"\nsidebar_position: {pos}\n---\n",
           f"# {label}　{md_escape(title)}\n",
           f":::info 執行位置\n主機 `{m.get('host','')}`，身分 `{m.get('user','')}`。"
           + (f"本章以網頁操作。編號步驟對應截圖上的紅框「步驟N」；截圖來自驗證時以無頭瀏覽器實際照本章步驟點選建立的錄影存證（`{m['ui']}`），"
              f"最後一步的指令與錄影執行的指令檔相同（`{path.parent.parent.name}/steps/{path.name}`）。\n:::\n" if m.get("ui") else
              f"本頁指令與 {comp_title} 驗證時錄影執行的指令檔相同（`{path.parent.parent.name}/steps/{path.name}`）。\n:::\n")
           # 公開版已把內部名稱換成範例值，照抄會找不到檔案或主機
           + ":::caution 範例值\n本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）"
             "都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。\n:::\n"]
    for num, desc, code, params in parse_steps(t):
        out.append(f"## {num}. {md_escape(desc[0])}\n")
        if len(desc) > 1:
            out.append(render_desc(desc[1:]))
        if code:
            out.append(f"```bash\n{code}\n```\n")
        if params:
            out.append("\n".join(f"- {md_inline(x)}" for x in params) + "\n")
        for img, cap in SHOTS.get((f"{path.parent.parent.name}/{path.stem}", num), []):
            dest = OUT / path.parent.parent.name / "img" / img.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(img, dest)
            out.append(f"![{md_escape(cap)}](./img/{img.name})\n\n*{'畫面' if m.get('ui') else '畫面佐證'}：{md_escape(cap)}*\n")
    return clean("\n".join(out))

def text_sections(text):
    """手冊的純文字段落：標題是上下兩行都是分隔線（---- 或 ====）的那一行，例如「一、架構」「附錄 B  維運」"""
    rule = re.compile(r"^(-{20,}|={20,})$")
    lines = [l for l in text.splitlines() if not l.startswith("#@")]
    secs, cur, body, k = [], None, [], 0
    while k < len(lines):
        l = lines[k]
        if k > 0 and rule.match(lines[k - 1]) and k + 1 < len(lines) and rule.match(lines[k + 1]) and l.strip():
            if cur is not None:
                secs.append((cur, body))
            cur, body = re.sub(r"^[一二三四五六七八九十]+、", "", l.strip()), []
            k += 2
            continue
        if not rule.match(l) and cur is not None:
            body.append(l)
        k += 1
    if cur is not None:
        secs.append((cur, body))
    return secs

def text_page(text, title, pos, intro=""):
    out = [f"---\ntitle: \"{title}\"\nsidebar_position: {pos}\n---\n", f"# {title}\n", intro]
    for name, body in text_sections(text):
        b = "\n".join(body).strip("\n")
        if b:
            out.append(f"## {md_escape(name)}\n\n```text\n{b}\n```\n")
    return clean("\n".join(out))


def fill_sop_chapters(docs):
    """把 sop.md 內 <!-- chapters:<元件>:<起>-<迄> --> 與 <!-- end chapters --> 之間換成章節清單；appendix 代表附錄與維運頁"""
    sop = docs / "sop.md"
    s = sop.read_text(encoding="utf-8")
    def title(f):
        m = re.search(r'^title: "?(.*?)"?$', f.read_text(encoding="utf-8"), re.M)
        return m.group(1)
    def block(m):
        comp, rng = m.group(1), m.group(2)
        d = docs / comp
        label = json.loads((d / "_category_.json").read_text(encoding="utf-8"))["label"]
        if rng == "appendix":
            files = sorted(f for f in d.glob("*.md") if re.match(r"9\d-", f.name)) + [d / "operations.md"]
        else:
            lo, hi = map(int, rng.split("-"))
            files = sorted(f for f in d.glob("[0-8]*.md") if lo <= int(f.name[:2]) <= hi)
        if not files:
            sys.exit(f"sop.md: {comp} {rng} 找不到章節")
        ind = "  " if rng == "appendix" else ""
        lines = [f"{ind}- [{title(f)}]({comp}/{f.name})" for f in files]
        head = f"- **{label}**：\n" if rng == "appendix" else ""
        return f"{m.group(0).split(chr(10))[0]}\n\n{head}" + "\n".join(lines) + "\n\n<!-- end chapters -->"
    s2 = re.sub(r"<!-- chapters:(\w+):([\w-]+) -->\n.*?<!-- end chapters -->", block, s, flags=re.S)
    sop.write_text(s2, encoding="utf-8")


def main():
    verify_rows = []
    for comp, comp_title, cpos in COMPONENTS:
        d = OUT / comp
        d.mkdir(parents=True, exist_ok=True)
        (d / "_category_.json").write_text(json.dumps(
            {"label": comp_title, "position": 10 + cpos, "link": {"type": "doc", "id": f"{comp}/overview"}},
            ensure_ascii=False, indent=2), encoding="utf-8")
        (d / "overview.md").write_text(text_page(
            (SRC / comp / "manual-head.txt").read_text(encoding="utf-8"), f"{comp_title} 總覽", 0,
            f"{comp_title} 的架構、檔案位置與前置條件。後續各章依序執行即可從零建置完成。\n"), encoding="utf-8")
        local = meta((SRC / comp / "manual-head.txt").read_text(encoding="utf-8").splitlines()).get("local", "local")
        pos = 1
        for p in sorted((SRC / comp / "steps").glob("[0-9]*.sh")):
            n = int(p.name[:2])
            chapter = str(n) if n < 90 else "ABCDEFGHIJ"[n - 90]
            (d / f"{p.stem}.md").write_text(step_page(p, chapter, pos, comp_title, local), encoding="utf-8")
            pos += 1
        (d / "operations.md").write_text(text_page(
            (SRC / comp / "manual-tail.txt").read_text(encoding="utf-8"), f"{comp_title} 維運與疑難排解", 99,
            f"{comp_title} 日常維運、驗證方式與常見問題。\n"), encoding="utf-8")
        for v in sorted((SRC / comp / "verify").glob("v*.sh")):
            m = meta(v.read_text(encoding="utf-8").splitlines())
            verify_rows.append((comp_title, v.name, m.get("title", ""), m.get("host", ""), m.get("user", "")))
    vt = ["---\ntitle: 驗證項目一覽\nsidebar_position: 40\n---\n", "# 驗證項目一覽\n",
          "每一份驗證腳本都在實機上以 asciinema 錄影執行，輸出轉成純文字保存；失敗後重跑會另存新檔，不覆蓋前次紀錄。"
          "下表由驗證腳本的標題自動產生。\n",
          "| 元件 | 腳本 | 驗證內容 | 主機 | 身分 |", "|---|---|---|---|---|"]
    for r in verify_rows:
        vt.append("| " + " | ".join(md_escape(x).replace("|", "\\|") for x in r) + " |")
    (OUT / "verification.md").write_text(clean("\n".join(vt)) + "\n", encoding="utf-8")
    bad = [str(p) for p in OUT.rglob("*.md*") if LEAK.search(p.read_text(encoding="utf-8"))]
    if bad:
        sys.exit("LEAK: internal identifiers remain in " + ", ".join(bad))
    fill_sop_chapters(OUT)
    print(f"generated {sum(1 for _ in OUT.rglob('*.md'))} pages and {sum(1 for _ in OUT.rglob('img/*.png'))} screenshots, no internal identifiers")

if __name__ == "__main__":
    main()
