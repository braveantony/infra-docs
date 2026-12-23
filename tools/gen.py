#!/usr/bin/env python3
"""由 Infra repo 中實際驗證過的指令檔與手冊產生 Docusaurus 文件，並遮蔽內部資訊。
用法: python3 -I tools/gen.py <Infra repo 路徑>"""
import datetime, hashlib, html, json, re, shutil, sys, pathlib

SRC = pathlib.Path(sys.argv[1])
OUT = pathlib.Path(__file__).resolve().parent.parent / "docs"
# 手寫的步驟補充說明（含圖）：notes/<元件>/<章檔名>/<步驟>.md（分段的章節用「段落序號.步驟編號」，例如 2.26.md），第一行 <!-- step: 步驟標題 --> 必須和步驟標題相同
NOTES = pathlib.Path(__file__).resolve().parent.parent / "notes"

# 遮蔽規則放在私有的 Infra repo（tools/docs-redact.json），公開 repo 不留內部名稱：
# sanitize 依序把內部網域、IP、帳號換成範例值（長的先換）；leak 是產生後仍出現就中止的樣式
_REDACT = json.loads((SRC / "tools" / "docs-redact.json").read_text(encoding="utf-8"))
SANITIZE = [tuple(x) for x in _REDACT["sanitize"]]
LEAK = re.compile(_REDACT["leak"], re.I)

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
        # 「#§ 段落名稱」把一章分成幾段，每段步驟編號從 1 開始；以 ("§", [名稱], "", []) 表示
        sec = re.match(r"^#§ (.*)$", lines[i])
        if sec:
            items.append(("§", [sec.group(1).strip()], "", []))
            i += 1
            continue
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
        if d.startswith("執行位置："):
            out.append("\n📍 **執行位置**：" + md_inline(d[len("執行位置："):]) + "\n")
            continue
        out.append(f"{m.group(1)}. {ui_step(m.group(2))}" if m else "\n" + md_inline(d) + "\n")
    flush()
    return "\n".join(out) + "\n"

# 不是實際值、而是說明要填什麼的英文字（例如 Docker Hub 的 token），不標
UI_PLACEHOLDERS = {"Docker Hub token"}

def ui_step(s):
    """網頁操作步驟：要輸入或選擇的實際值以粗體加底線標出。
    值是「輸入／選／保持」（不含「勾選」）後面到全形括號或逗號為止的文字；含中文的是說明（例如「admin 密碼」），不標。
    符號一律轉成 HTML 字元參照，正規表示式裡的 { } * 等字元原樣顯示，不會被當成 Markdown 語法"""
    m = re.match(r"^(.*?(?:輸入|(?<!勾)選|保持) )([^（，]+?)(\s*(?:[（，].*)?)$", s)
    if not m or re.search(r"[\u4e00-\u9fff]", m.group(2)) or m.group(2) in UI_PLACEHOLDERS:
        return md_inline(s)
    # 先遮蔽內部名稱再編碼：編碼後的「192&#46;168」不會再被 clean() 比對到
    lit = "".join(c if c.isalnum() or c == " " else f"&#{ord(c)};" for c in clean(m.group(2)))
    return md_inline(m.group(1)) + f"<u><strong>{lit}</strong></u>" + md_inline(m.group(3))

def md_inline(s):
    """參數說明：`反引號` 內保留原樣（行內程式碼），其餘依 MDX 規則跳脫"""
    # 網址後面緊接全形標點時，自動連結會把標點與後面的文字一起吃進連結，所以網址一律以行內程式碼呈現
    s = "".join(x if x.startswith("`") else re.sub(r"https?://[A-Za-z0-9._~:/?#@!$&'*+,;=%-]+", lambda m: f"`{m.group(0)}`", x)
                for x in re.split(r"(`[^`]*`)", s))
    parts = re.split(r"(`[^`]*`)", s)
    return "".join(x if x.startswith("`") and x.endswith("`") and len(x) > 1 else md_escape(x) for x in parts)

def md_escape(s):
    return s.replace("<", "&lt;").replace("{", "&#123;").replace("}", "&#125;")

# container、image 保持英文原文。存證裡舊截圖的說明不能改，產生頁面時才換
TERMS = [("映像檔", "image"), ("映像", "image"), ("容器", "container")]

def keep_terms(s):
    def word(ch):
        return bool(ch) and (ch.isalnum() or "\u4e00" <= ch <= "\u9fff")
    for a, b in TERMS:
        s = re.sub(a, lambda m: (" " if word(m.string[m.start() - 1:m.start()]) else "") + b
                   + (" " if word(m.string[m.end():m.end() + 1]) else ""), s)
    return s

def load_shots():
    """截圖清單：{(頁面, 步驟): [(檔案路徑, 說明)]}。同一個步驟取最新一次有拍到它的存證，
    例如 Nexus 第 10 章第 1–5 步來自實際照網頁點選的 nexus-10-gui 存證，其他步驟來自 capture 存證"""
    shots = {}
    for run in sorted((SRC / "ui-shots" / "evidence").glob("*/shots/manifest.json")):
        if (run.parent / "FAILED").exists():
            continue
        latest = {}
        for m in json.loads(run.read_text(encoding="utf-8")):
            latest.setdefault((m["doc"], str(m["step"])), []).append((run.parent / m["file"], keep_terms(m["caption"])))
        shots.update(latest)
    return shots

SHOTS = load_shots()

def summary(t):
    """章首的「#= 」區塊是驗證結果（結論與各情境），內容是 Markdown 原文"""
    lines = [re.sub(r"^#= ?", "", l) for l in t.splitlines() if l.startswith("#=")]
    return "\n:::tip 驗證結果\n" + "\n".join(lines) + "\n:::\n" if lines else ""

def run_output(run):
    """混合章節的實際執行結果：取該 run 腳本最近一次全部通過的錄影文字檔，回傳 (檔案, {步驟: [行]})。
    錄影裡每一步夾在「===== 第 N 步（…）」與「PASS: step N」之間；bash -v 讀 profile 印出的 which 函式不算結果"""
    name = pathlib.Path(run).stem
    def order(f):
        a = re.search(r"-a(\d+)\.txt$", f.name)
        return (f.parent.name, int(a.group(1)) if a else 1)
    runs = [f for f in (SRC / "ui-shots" / "evidence").glob(f"*/{name}*.txt")
            if re.fullmatch(rf"{re.escape(name)}(-a\d+)?\.txt", f.name) and "\nPASS: all " in f.read_text(encoding="utf-8")]
    if not runs:
        sys.exit(f"{run}: 找不到全部通過的錄影")
    f = max(runs, key=order)
    steps, cur, skip = {}, None, False
    for l in f.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^===== 步驟 ([\d.]+)：", l)
        if m:
            cur = m.group(1); steps[cur] = []
            continue
        if cur is None:
            continue
        if l.startswith(f"PASS: step {cur} "):
            cur = None
        elif l.startswith("which () {"):
            skip = True
        elif skip:
            skip = l != "}"
        else:
            steps[cur].append(l)
    return f, steps

def output_block(lines, code):
    """只放輸出，不重複指令（bash -v 印出的指令行去掉）；沒有任何輸出時只註明"""
    cmds = {c.strip() for c in code.splitlines()}
    body = [l for l in lines if l.strip() not in cmds]
    if not any(l.strip() for l in body):
        return "**執行結果**：指令沒有輸出，全部成功結束。\n"
    return "**執行結果**\n\n```output\n" + "\n".join(body).strip("\n") + "\n```\n"

def step_page(path, chapter, pos, comp_title, local):
    t = path.read_text(encoding="utf-8")
    m = meta(t.splitlines())
    if m.get("host") == "local":
        m["host"] = local
    title = m.get("title", path.stem)
    label = f"第 {chapter} 章" if chapter.isdigit() else f"附錄 {chapter}"
    title = re.sub(r"^附錄 [A-Z]\s*", "", title)
    out = [f"---\ntitle: \"{label} {title}\"\nsidebar_position: {pos}\n---\n",
           f"# {label}　{md_escape(title)}\n" + summary(t),
           (f":::info 執行位置\n本章混合網頁操作與指令，每一步開頭的「執行位置」標出在哪台主機、用哪個帳號或在瀏覽器操作。"
            f"網頁步驟的編號對應截圖上的紅框「步驟N」；整章依序實際執行並錄影存證（`{m['run']}`），指令與本頁相同。\n:::\n" if m.get("run") else
           f":::info 執行位置\n主機 `{m.get('host','')}`，身分 `{m.get('user','')}`。"
           + (f"本章以網頁操作。編號步驟對應截圖上的紅框「步驟N」；截圖來自驗證時以無頭瀏覽器實際照本章步驟點選建立的錄影存證（`{m['ui']}`），"
              f"最後一步的指令與錄影執行的指令檔相同（`{path.parent.parent.name}/steps/{path.name}`）。\n:::\n" if m.get("ui") else
              f"本頁指令與 {comp_title} 驗證時錄影執行的指令檔相同（`{path.parent.parent.name}/steps/{path.name}`）。\n:::\n"))
           # 公開版已把內部名稱換成範例值，照抄會找不到檔案或主機
           + ":::caution 範例值\n本頁的主機名稱、IP，以及含內部名稱的檔名（例如 `example.internal`、`10.0.0.x`、`internal-root-ca.crt`）"
             "都是替換過的範例值。照做時請換成你環境的實際值，並在「執行位置」指定的主機上執行。\n:::\n"]
    rec, outputs = run_output(m["run"]) if m.get("run") else (None, {})
    if rec:
        out.append(f":::note 執行結果\n每個指令步驟下方的「執行結果」是錄影存證 `{rec.relative_to(SRC)}` 的原文，"
                   "只列輸出、不重複指令；網頁步驟的結果看截圖。\n:::\n")
    sec, h = 0, "##"
    for num, desc, code, params in parse_steps(t):
        if num == "§":
            sec, h = sec + 1, "###"
            out.append(f"## {md_escape(desc[0])}\n")
            continue
        # 分段的章節以「段落序號.步驟編號」對應錄影、截圖與補充說明，例如 2.4 是第二段的第 4 步
        key = f"{sec}.{num}" if sec else num
        out.append(f"{h} {num}. {md_escape(desc[0])}\n")
        if len(desc) > 1:
            out.append(render_desc(desc[1:]))
        if code:
            out.append(f"```bash\n{code}\n```\n")
        if params:
            out.append("\n".join(f"- {md_inline(x)}" for x in params) + "\n")
        if code and key in outputs:
            out.append(output_block(outputs[key], code))
        note = NOTES / path.parent.parent.name / path.stem / f"{key}.md"
        if note.exists():
            head, body = note.read_text(encoding="utf-8").split("\n", 1)
            if head != f"<!-- step: {desc[0]} -->":
                sys.exit(f"{note}: 第一行應為 <!-- step: {desc[0]} -->，步驟編號或標題已變更")
            out.append(body)
        for img, cap in SHOTS.get((f"{path.parent.parent.name}/{path.stem}", key), []):
            dest = OUT / path.parent.parent.name / "img" / img.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(img, dest)
            out.append(f"![{md_escape(cap)}](./img/{img.name})\n\n*{'畫面' if m.get('ui') else '畫面佐證'}：{md_escape(cap)}*\n")
    return clean("\n".join(out))

# 手寫頁與它對應的手冊來源；來源改了，手寫頁的 source_sha256 就對不上，產生器直接失敗
# 疑難排解頁是從維運頁拆出來的，一樣對應手冊結尾
HANDWRITTEN = {"overview.md": "manual-head.txt", "operations.md": "manual-tail.txt", "troubleshooting.md": "manual-tail.txt"}
# 只有某個元件才有的手寫頁
HANDWRITTEN_EXTRA = {"harbor": {"client-trust.md": "manual-tail.txt"}}

def check_handwritten(d, comp):
    for page, src in {**HANDWRITTEN, **HANDWRITTEN_EXTRA.get(comp, {})}.items():
        f = d / page
        want = hashlib.sha256((SRC / comp / src).read_bytes()).hexdigest()[:12]
        if not f.exists():
            sys.exit(f"缺少手寫頁 {f}（對應 {comp}/{src}，source_sha256: {want}）")
        m = re.search(r"^source_sha256: (\w+)$", f.read_text(encoding="utf-8"), re.M)
        if not m or m.group(1) != want:
            sys.exit(f"{comp}/{src} 已變更：請把變更同步到手寫頁 {f}，再把 front matter 的 source_sha256 改成 {want}")


def check_images():
    """docs/ 底下沒有任何頁面引用的圖片就失敗，避免舊截圖留在網站上"""
    used = {m for p in OUT.rglob("*.md") for m in re.findall(r"img/([\w.-]+\.png)", p.read_text(encoding="utf-8"))}
    unused = sorted(str(p.relative_to(OUT)) for p in OUT.rglob("img/*.png") if p.name not in used)
    if unused:
        sys.exit("沒有頁面引用的圖片，請刪除：" + ", ".join(unused))


def check_sidebar():
    """左側選單是手寫的（sidebars.js）：每一頁都要列在裡面，新章節忘了加就失敗，不會默默從選單消失。
    頁面 id 是「目錄/檔名去掉開頭編號」，例如 nexus/13-allowlist-client.md 是 nexus/allowlist-client；
    各元件的總覽頁由 component('名稱', '目錄', …) 當分類首頁"""
    side = (OUT.parent / "sidebars.js").read_text(encoding="utf-8")
    missing = []
    for f in sorted(OUT.rglob("*.md")):
        rel = f.relative_to(OUT)
        doc = "/".join([*rel.parts[:-1], re.sub(r"^\d+[-_.]", "", f.stem)])
        ok = f"'{doc}'" in side or (f.stem == "overview" and f"'{rel.parts[0]}', [" in side)
        if not ok:
            missing.append(doc)
    if missing:
        sys.exit("sidebars.js 沒有列出這些頁面，請加到適當的分組：" + "、".join(missing))

def fill_sop_chapters(docs):
    """把 sop.md 內 <!-- chapters:<元件>:<起>-<迄> --> 與 <!-- end chapters --> 之間換成章節清單"""
    sop = docs / "sop.md"
    s = sop.read_text(encoding="utf-8")
    def title(f):
        m = re.search(r'^title: "?(.*?)"?$', f.read_text(encoding="utf-8"), re.M)
        return m.group(1)
    def block(m):
        comp, rng = m.group(1), m.group(2)
        d = docs / comp
        lo, hi = map(int, rng.split("-"))
        files = sorted(f for f in d.glob("[0-8]*.md") if lo <= int(f.name[:2]) <= hi)
        if not files:
            sys.exit(f"sop.md: {comp} {rng} 找不到章節")
        lines = [f"- [{title(f)}]({comp}/{f.name})" for f in files]
        return f"{m.group(0).split(chr(10))[0]}\n\n" + "\n".join(lines) + "\n\n<!-- end chapters -->"
    s2 = re.sub(r"<!-- chapters:(\w+):([\w-]+) -->\n.*?<!-- end chapters -->", block, s, flags=re.S)
    sop.write_text(s2, encoding="utf-8")


def fill_recorded_steps(docs):
    """手寫頁裡的 <!-- run: <步驟檔> <步驟> --> 與 <!-- end run --> 之間，換成步驟檔的指令、參數說明，以及錄影裡的執行結果。
    步驟的寫法是「段落序號.步驟編號」，沒有分段的檔案只寫編號。含 echo "PASS 的行只給錄影自動核對用，不放上頁面。
    引用了某個步驟檔就要用到它的每一步，漏掉的話讀者照做會缺指令，所以直接失敗"""
    def steps(rel):
        text = (SRC / rel).read_text(encoding="utf-8")
        comp, stem = pathlib.Path(rel).parts[0], pathlib.Path(rel).stem
        def order(f):
            a = re.search(r"-a(\d+)$", f.stem)
            return (f.parent.name, int(a.group(1)) if a else 1)
        runs = [f for f in (SRC / comp / "evidence").glob(f"*/{stem}*.txt")
                if re.fullmatch(rf"{re.escape(stem)}(-a\d+)?", f.stem) and f.read_text(encoding="utf-8").rstrip().endswith("exit=0")]
        if not runs:
            sys.exit(f"{rel}: 找不到通過的錄影")
        rec, found, sec = max(runs, key=order).read_text(encoding="utf-8").splitlines(), {}, 0
        for num, desc, code, params in parse_steps(text):
            if num == "§":
                sec += 1
                continue
            head = f"# {num}. {desc[0]}"
            if head not in rec:
                sys.exit(f"{rel}: 錄影裡沒有「{head}」，步驟檔改過，請重新錄影")
            # 錄影以 bash -v 印出指令，去掉步驟檔裡有的行，剩下的就是輸出
            body, src = rec[rec.index(head) + 1:], set(text.splitlines())
            end = next((i for i, l in enumerate(body) if re.match(r"^(# \d+\. |#§ |: __STEP_COMPLETE__)", l)), len(body))
            if any(l and l not in body[:end] for l in code.splitlines()):
                sys.exit(f"{rel}: 「{head}」的指令和錄影不同，請重新錄影")
            out = [l for l in body[:end] if l not in src and not l.startswith("PASS") and not re.match(r"^#    - ", l)]
            code = "\n".join(l for l in code.splitlines() if 'echo "PASS' not in l)
            block = f"```bash\n{code}\n```\n"
            if params:
                block += "\n" + "\n".join(f"- {md_inline(x)}" for x in params) + "\n"
            found[f"{sec}.{num}" if sec else num] = clean(block + "\n" + output_block(out, code))
        return found
    for f in sorted(docs.rglob("*.md")):
        s, files, used = f.read_text(encoding="utf-8"), {}, set()
        def block(m):
            rel, key = m.group(1), m.group(2)
            if rel not in files:
                files[rel] = steps(rel)
            if key not in files[rel]:
                sys.exit(f"{f}: {rel} 沒有步驟 {key}")
            used.add((rel, key))
            return f"<!-- run: {rel} {key} -->\n\n{files[rel][key]}\n<!-- end run -->"
        s2 = re.sub(r"<!-- run: (\S+) (\S+) -->\n.*?<!-- end run -->", block, s, flags=re.S)
        missing = [f"{rel} {k}" for rel, found in files.items() for k in found if (rel, k) not in used]
        if missing:
            sys.exit(f"{f}: 沒有用到這些步驟：" + "、".join(missing))
        if s2 != s:
            f.write_text(s2, encoding="utf-8")


# 依標題開頭分類：準備與收尾、修補紀錄；其餘是驗證本身
PREP = ("驗證工具", "驗證準備", "驗證前置", "驗證結束", "刪除", "從零重跑", "還原演練收尾")
FIX = ("修正", "修補")


def last_pass(comp, stem):
    """最近一次通過的日期（台灣時間）：所有錄影中結尾為 exit=0 的最新 RUN_ID；沒有就回傳空字串"""
    runs = []
    for txt in (SRC / comp / "evidence").glob(f"*/{stem}*.txt"):
        if re.fullmatch(rf"{re.escape(stem)}(-a\d+)?", txt.stem) and txt.read_text(encoding="utf-8").rstrip().endswith("exit=0"):
            runs.append(txt.parent.name)
    if not runs:
        return ""
    t = datetime.datetime.strptime(max(runs), "%Y%m%dT%H%M%SZ") + datetime.timedelta(hours=8)
    return t.strftime("%Y-%m-%d")


def verification_page(rows):
    out = ["---\ntitle: 驗證項目一覽\nsidebar_position: 40\n---\n", "# 驗證項目一覽\n",
           "這頁列出每個元件實際驗證過哪些行為、在哪台主機執行，以及最近一次通過的日期。"
           "每份驗證腳本都在實機上以 asciinema 錄影執行，失敗後重跑會另存新檔，失敗紀錄也保留。"
           "清單由驗證腳本的標題與錄影紀錄自動產生。\n"]
    for comp in dict.fromkeys(r[0] for r in rows):
        out.append(f"## {comp}\n")
        groups = {"驗證": [], "準備與收尾": [], "修補紀錄": []}
        for _, script, title, host, user, passed in (r for r in rows if r[0] == comp):
            kind = "修補紀錄" if title.startswith(FIX) else "準備與收尾" if title.startswith(PREP) else "驗證"
            text = re.sub(r"^驗證[：:]\s*", "", title) if kind == "驗證" else title
            status = f"最近一次通過 {passed}" if passed else "**沒有通過的紀錄**"
            groups[kind].append(f"- {md_escape(text)}\n  - {status}，在 {host} 以 {user} 執行：`{script}`")
        for kind, items in groups.items():
            if items:
                out.append(f"### {kind}\n")
                out.append("\n".join(items) + "\n")
    return "\n".join(out)


def main():
    verify_rows = []
    for comp, comp_title, cpos in COMPONENTS:
        d = OUT / comp
        d.mkdir(parents=True, exist_ok=True)
        (d / "_category_.json").write_text(json.dumps(
            {"label": comp_title, "position": 10 + cpos, "link": {"type": "doc", "id": f"{comp}/overview"}},
            ensure_ascii=False, indent=2), encoding="utf-8")
        check_handwritten(d, comp)
        local = meta((SRC / comp / "manual-head.txt").read_text(encoding="utf-8").splitlines()).get("local", "local")
        pos = 1
        for p in sorted((SRC / comp / "steps").glob("[0-9]*.sh")):
            n = int(p.name[:2])
            chapter = str(n) if n < 90 else "ABCDEFGHIJ"[n - 90]
            (d / f"{p.stem}.md").write_text(step_page(p, chapter, pos, comp_title, local), encoding="utf-8")
            pos += 1
        for v in sorted((SRC / comp / "verify").glob("v*.sh")):
            m = meta(v.read_text(encoding="utf-8").splitlines())
            host = m.get("host", "")
            # host: local 代表在執行錄影的主機上跑，也就是 Harbor 主機
            runner = meta((SRC / "harbor" / "manual-head.txt").read_text(encoding="utf-8").splitlines())["local"]
            verify_rows.append((comp_title, v.name, m.get("title", ""), runner if host == "local" else host,
                                m.get("user", ""), last_pass(comp, v.stem)))
    (OUT / "verification.md").write_text(clean(verification_page(verify_rows)) + "\n", encoding="utf-8")
    fill_recorded_steps(OUT)
    # 以解碼 HTML 字元參照後的內容檢查，編碼過的內部名稱也抓得到
    bad = [str(p) for p in OUT.rglob("*.md*") if LEAK.search(html.unescape(p.read_text(encoding="utf-8")))]
    if bad:
        sys.exit("LEAK: internal identifiers remain in " + ", ".join(bad))
    fill_sop_chapters(OUT)
    check_sidebar()
    check_images()
    print(f"generated {sum(1 for _ in OUT.rglob('*.md'))} pages and {sum(1 for _ in OUT.rglob('img/*.png'))} screenshots, no internal identifiers")

if __name__ == "__main__":
    main()
