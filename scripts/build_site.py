"""把 plants/*.md 建置成手機版靜態網站 site/。

- 網址以編號為準：site/p/005/（改植物名稱不會讓 QR 失效）。
- reviewed: false 的頁面會顯示「待審核」提醒，OCR 原文收在摺疊區。
- 只有 --published-only 時才排除未審核頁（正式上線前使用）。
- 連結皆為相對路徑，可放在 GitHub Pages 子路徑下。
用法：python scripts/build_site.py [--published-only]
"""
import glob, html, json, os, re, shutil, sys
from urllib.parse import quote

TAIWANFLORA = "https://tai2.ntu.edu.tw"  # 台灣植物資訊整合查詢系統

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLANTS, PHOTOS, SITE = (os.path.join(ROOT, d) for d in ("plants", "photos", "site"))
SITE_TITLE = "盆栽植物圖鑑"
PAGE_SIZE = 10  # 首頁每頁顯示幾種植物
e = html.escape

CSS = """
:root{--bg:#f6f8f3;--card:#fff;--text:#1f2a1f;--muted:#5d6b5d;--accent:#2f6b3a;--line:#dfe6da;--warn-bg:#fff4d6;--warn:#7a5b00}
@media (prefers-color-scheme:dark){:root{--bg:#141a14;--card:#1d261d;--text:#e6ede4;--muted:#9bab98;--accent:#7fc08a;--line:#2e3a2e;--warn-bg:#3a3213;--warn:#f0d98a}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);font:16px/1.7 system-ui,-apple-system,"Noto Sans TC","Microsoft JhengHei",sans-serif}
main{max-width:640px;margin:0 auto;padding:20px 16px 48px}
h1{font-size:1.9rem;line-height:1.3;margin:.2em 0 .1em}
h2{font-size:1.1rem;margin:1.6em 0 .4em;color:var(--accent)}
.sci{color:var(--muted);font-style:italic;margin:0}
.alias{color:var(--muted);margin:.3em 0 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:4px 16px;margin:16px 0}
.row{display:flex;gap:12px;padding:10px 0;border-bottom:1px solid var(--line)}
.row:last-child{border:0}.row b{flex:0 0 6.5em;color:var(--muted);font-weight:500}
.row span{min-width:0;overflow-wrap:anywhere}.row a{text-decoration:none}
.warn{background:var(--warn-bg);color:var(--warn);border-radius:10px;padding:10px 14px;font-size:.92rem;margin:14px 0}
img{max-width:100%;border-radius:12px;display:block;margin:12px 0}
details{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 16px;margin:16px 0}
summary{cursor:pointer;color:var(--muted)}
details pre{white-space:pre-wrap;font:inherit;font-size:.92rem;color:var(--muted)}
details.remind{border-color:var(--accent)}details.remind summary{color:var(--accent);font-weight:600}
details.remind pre{color:var(--text)}
a{color:var(--accent)}
ul.list{list-style:none;padding:0;margin:16px 0}
ul.list li{background:var(--card);border:1px solid var(--line);border-radius:12px;margin:10px 0}
ul.list a{display:block;padding:12px 16px;text-decoration:none;color:var(--text)}
ul.list small{display:block;color:var(--muted)}
.tag{font-size:.75rem;background:var(--warn-bg);color:var(--warn);border-radius:6px;padding:1px 6px;margin-left:6px;vertical-align:middle}
#q{width:100%;font:inherit;padding:12px 14px;margin:12px 0 4px;border:1px solid var(--line);border-radius:12px;background:var(--card);color:var(--text)}
#q:focus{outline:2px solid var(--accent);outline-offset:1px}
[hidden]{display:none!important}
.pager{display:flex;align-items:center;justify-content:space-between;gap:8px;margin:20px 0}
.pager a,.pager .off,.pager .cur{min-width:40px;min-height:40px;display:inline-flex;align-items:center;justify-content:center;padding:0 10px;border-radius:10px;text-decoration:none}
.pager a{background:var(--card);border:1px solid var(--line)}
.pager .off{color:var(--muted);opacity:.5}
.pager .cur{background:var(--accent);color:var(--bg)}
.pager .nums{display:flex;gap:6px;flex-wrap:wrap;justify-content:center}
footer{margin-top:32px;color:var(--muted);font-size:.85rem}
"""


def parse(path):
    t = open(path, encoding="utf-8").read()
    m = re.match(r"---\n(.*?)\n---\n(.*)", t, re.S)
    meta = {}
    for line in m.group(1).splitlines():
        k, _, v = line.partition(":")
        v = v.strip()
        if v.startswith("["):
            meta[k] = re.findall(r'"([^"]*)"', v) or [x.strip() for x in v.strip("[]").split(",") if x.strip()]
        elif v in ("true", "false"):
            meta[k] = v == "true"
        else:
            meta[k] = v.strip('"')
    body = re.sub(r"<!--.*?-->", "", m.group(2), flags=re.S).strip()
    return meta, body


def md_to_html(text):
    """極簡 markdown：### 標題、- 清單、空行分段。"""
    out, para, items = [], [], []
    def flush():
        nonlocal para, items
        if para: out.append("<p>" + "<br>".join(e(x) for x in para) + "</p>"); para = []
        if items: out.append("<ul>" + "".join(f"<li>{e(x)}</li>" for x in items) + "</ul>"); items = []
    for line in text.splitlines():
        s = line.strip()
        if not s: flush()
        elif s.startswith("### "): flush(); out.append(f"<h2>{e(s[4:])}</h2>")
        elif s.startswith("- "): items.append(s[2:])
        else: para.append(s)
    flush()
    return "\n".join(out)


SEARCH_JS = r"""
(function(){
var DATA=__DATA__;
var box=document.getElementById('q'),res=document.getElementById('results'),
    list=document.getElementById('list'),pager=document.getElementById('pager'),meta=document.getElementById('meta');
function norm(s){return (s||'').toLowerCase().replace(/臺/g,'台').replace(/[\s\-_.,、，。()（）]/g,'')
  .replace(/樹/g,'树').replace(/欖/g,'榄');}
DATA.forEach(function(d){d.n=norm(d.name);d.o=[d.alias,d.family,d.sci].map(norm);});
// 是否為子序列（字依序出現，中間可夾其他字）
function subseq(q,t){var i=0;for(var j=0;j<t.length&&i<q.length;j++){if(t[j]===q[i])i++;}return i===q.length;}
// 單字重疊比例
function overlap(q,t){var hit=0;for(var i=0;i<q.length;i++){if(t.indexOf(q[i])>=0)hit++;}return hit/q.length;}
function score(q,d){
  if(d.n===q)return 100;
  if(d.n.indexOf(q)===0)return 90;
  if(d.n.indexOf(q)>=0)return 80;
  for(var i=0;i<d.o.length;i++){if(d.o[i].indexOf(q)>=0)return 70;}
  if(subseq(q,d.n))return 60;
  var all=d.n+d.o[0];
  if(subseq(q,all))return 50;
  var r=Math.max(overlap(q,d.n),overlap(q,all));
  if(q.length>=2&&r>=0.6)return 20+r*20;   // 打錯字／漏字的容錯
  return 0;
}
function esc(s){return s.replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
function run(){
  var q=norm(box.value);
  if(!q){res.hidden=true;list.hidden=false;if(pager)pager.hidden=false;if(meta)meta.hidden=false;return;}
  var hits=DATA.map(function(d){return {d:d,s:score(q,d)};}).filter(function(x){return x.s>0;})
    .sort(function(a,b){return b.s-a.s||a.d.id.localeCompare(b.d.id);});
  list.hidden=true;if(pager)pager.hidden=true;if(meta)meta.hidden=true;res.hidden=false;
  if(!hits.length){res.innerHTML='<p class="alias">找不到「'+esc(box.value)+'」，換個關鍵字試試。</p>';return;}
  res.innerHTML='<p class="alias">找到 '+hits.length+' 種</p><ul class="list">'+hits.map(function(x){
    var d=x.d;return '<li><a href="'+d.href+'">'+esc(d.name)+(d.rev?'':'<span class="tag">待審核</span>')+
      '<small>'+esc(d.family)+(d.alias?'・'+esc(d.alias):'')+'</small></a></li>';}).join('')+'</ul>';
}
box.addEventListener('input',run);
box.addEventListener('keydown',function(e){if(e.key==='Enter')e.preventDefault();});
run();
})();
"""


def page(title, inner, depth, script=""):
    up = "../" * depth
    return f"""<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex">
<title>{e(title)}</title><link rel="stylesheet" href="{up}style.css"></head>
<body><main>{inner}</main>{script}</body></html>"""


# 課程投影片每頁底部有「台北市內湖社區大學我是綠手指種子盆栽DIY」＋頁碼：黑字壓黑底，肉眼看不見，
# 但存在於 PDF 文字層，會被抽取出來。OCR/抽取可能在任何位置斷行，所以逐字允許中間有空白或換行。
_FOOTER_TEXT = "台北市內湖社區大學我是綠手指種子盆栽DIY"
FOOTER_RE = re.compile(r"[ \t]*" + r"\s*".join(re.escape(c) for c in _FOOTER_TEXT)
                       + r"[ \t]*(?:\n[ \t]*\d{1,3}[ \t]*(?=\n|$))?", re.M)
_EMPTY_SECTION_RE = re.compile(r"(?m)^### 原第 \d+ 頁[ \t]*\n(?:[ \t]*\n)*(?=### 原第 |\Z)")


def strip_footer(text):
    """去掉投影片頁尾（含緊接的頁碼）與因此變空的「### 原第 N 頁」小節。"""
    out = FOOTER_RE.sub("", text)
    out = _EMPTY_SECTION_RE.sub("", out + "\n")
    return re.sub(r"\n{3,}", "\n\n", out).strip()


PAGE_SPLIT_RE = re.compile(r"(?m)^### 原第 (\d+) 頁[ \t]*$")
REMIND_RE = re.compile(r"重點提醒")
# 提醒頁裡對訪客沒意義的頁首/頁尾（社大名稱、DIY、頁碼）與標題行本身
NOISE_LINE_RE = re.compile(r"^\s*(重點提醒\d*|台北市內湖社區大學.*|DIY|\d{1,3})\s*$")


def split_body(body):
    """把課程原文拆成 (重點提醒, 其餘原文)。

    原文以「### 原第 N 頁」分頁。含「重點提醒」字樣的整頁都歸為提醒（OCR 有時把標題排在頁尾，
    所以不能用標題位置判斷）；同一植物有多頁（如福木 重點提醒1/2/3）時依頁序合併。
    提醒內容會去掉標題行與頁首/頁尾雜訊；其餘頁面維持原樣，不再重複顯示提醒。"""
    body = strip_footer(body)  # 保險：即使資料檔仍含投影片頁尾，網頁也不顯示
    parts = PAGE_SPLIT_RE.split(body)
    pre, pages = parts[0].strip(), list(zip(parts[1::2], parts[2::2]))
    if not pages:
        return "", body
    remind, rest = [], []
    for num, text in pages:
        if REMIND_RE.search(text):
            lines = [l.rstrip() for l in text.strip().splitlines() if not NOISE_LINE_RE.match(l)]
            if any(l.strip() for l in lines):
                remind.append("\n".join(lines).strip())
        else:
            rest.append(f"### 原第 {num} 頁\n\n{text.strip()}")
    return "\n\n".join(remind), "\n\n".join(([pre] if pre else []) + rest)


def lookup_row(meta):
    """資料卡最後一列：外部查詢連結（台灣植物資訊整合查詢系統）。
    有物種專屬頁就直接連過去；查無或多筆同名時退回「用名稱搜尋」，文字不同，讓使用者知道可能要自己挑。"""
    url = (meta.get("taiwanflora_url") or "").strip()
    if url.startswith(TAIWANFLORA + "/"):
        href, label = url, "台灣植物資訊整合查詢系統"
    else:
        main = re.sub(r"\s*[（(].*?[）)]\s*$", "", meta["name"])
        href = f"{TAIWANFLORA}/search/1/{quote(main)}"
        label = "台灣植物資訊整合查詢系統（名稱搜尋）"
    return (f'<div class="row"><b>查詢學名</b><span><a href="{e(href)}" target="_blank" '
            f'rel="noopener noreferrer">{label} ↗</a></span></div>')


def plant_page(meta, body):
    reviewed = meta.get("reviewed", False)
    rows = [("科別", "family"), ("採集月份", "collect_month"), ("熟果顏色", "ripe_color"),
            ("催芽方式", "germination"), ("種植方式", "planting"), ("發芽難易度", "difficulty"),
            ("種子可保存", "storable")]
    card = "".join(f'<div class="row"><b>{l}</b><span>{e(meta[k])}</span></div>' for l, k in rows if meta.get(k))
    parts = [f'<p><a href="../../">← 全部植物</a></p><h1>{e(meta["name"])}</h1>']
    # 學名不顯示（使用者決定）；資料檔的 scientific_name 欄位保留不刪
    if meta.get("aliases"): parts.append(f'<p class="alias">別名：{e("、".join(meta["aliases"]))}</p>')
    if not reviewed:
        parts.append('<div class="warn">⚠ 本頁內容尚待審核，資料可能有誤。</div>')
    for ph in meta.get("photos", []):
        parts.append(f'<img src="../../photos/{quote(ph)}" alt="{e(meta["name"])}" loading="lazy">')
    card += lookup_row(meta)  # 外部查詢連結作為資料卡的最後一列
    parts.append(f'<div class="card">{card}</div>')
    remind, body = split_body(body)
    if remind:
        parts.append(f'<details class="remind"><summary>重點提醒</summary><pre>{e(remind)}</pre></details>')
    if body:  # 課程資料原文放在所有內容區塊的最後（頁尾編號之前），展開時才不會把連結推到很下面
        label = "課程資料原文" if reviewed else "課程資料原文（OCR，未整理）"
        parts.append(f'<details><summary>{label}</summary><pre>{e(body)}</pre></details>')
    parts.append(f'<footer>編號 {e(meta["id"])}</footer>')
    return page(f'{meta["name"]}｜{SITE_TITLE}', "\n".join(parts), 2)


def main():
    published_only = "--published-only" in sys.argv
    plants = [parse(p) for p in sorted(glob.glob(os.path.join(PLANTS, "*.md")))]
    if published_only:
        plants = [(m, b) for m, b in plants if m.get("reviewed")]
    if os.path.isdir(SITE): shutil.rmtree(SITE)
    os.makedirs(os.path.join(SITE, "p"))
    open(os.path.join(SITE, "style.css"), "w", encoding="utf-8").write(CSS)
    open(os.path.join(SITE, ".nojekyll"), "w").close()  # GitHub Pages：不經 Jekyll 處理
    if os.path.isdir(PHOTOS): shutil.copytree(PHOTOS, os.path.join(SITE, "photos"))
    ids = set()
    for meta, body in plants:
        assert meta["id"] not in ids, f"編號重複：{meta['id']}"; ids.add(meta["id"])
        d = os.path.join(SITE, "p", meta["id"]); os.makedirs(d)
        open(os.path.join(d, "index.html"), "w", encoding="utf-8").write(plant_page(meta, body))
    total = max(1, -(-len(plants) // PAGE_SIZE))
    for n in range(1, total + 1):
        chunk = plants[(n - 1) * PAGE_SIZE: n * PAGE_SIZE]
        # 第 1 頁在 site/index.html；其餘在 site/page/N/index.html
        depth = 0 if n == 1 else 2
        up = "../" * depth
        href = lambda k: up + ("" if k == 1 else f"page/{k}/")
        items = "".join(
            f'<li><a href="{up}p/{e(m["id"])}/">{e(m["name"])}'
            f'{"" if m.get("reviewed") else "<span class=tag>待審核</span>"}'
            f'<small>{e(m.get("family", ""))}</small></a></li>' for m, _ in chunk)
        nav = ""
        if total > 1:
            prev = f'<a href="{href(n-1)}">‹ 上一頁</a>' if n > 1 else '<span class="off">‹ 上一頁</span>'
            nxt = f'<a href="{href(n+1)}">下一頁 ›</a>' if n < total else '<span class="off">下一頁 ›</span>'
            nums = "".join(f'<b class="cur">{k}</b>' if k == n else f'<a href="{href(k)}">{k}</a>'
                           for k in range(1, total + 1))
            nav = f'<nav class="pager" id="pager">{prev}<span class="nums">{nums}</span>{nxt}</nav>'
        data = json.dumps([{"id": m["id"], "name": m["name"], "alias": "、".join(m.get("aliases", [])),
                            "family": m.get("family", ""), "sci": "",
                            "rev": bool(m.get("reviewed")), "href": f'{up}p/{m["id"]}/'}
                           for m, _ in plants], ensure_ascii=False).replace("</", "<\\/")
        script = "<script>" + SEARCH_JS.replace("__DATA__", data) + "</script>"
        head = (f'<h1>{SITE_TITLE}</h1>'
                f'<input id="q" type="search" placeholder="搜尋植物名稱、別名、科別…" autocomplete="off" '
                f'enterkeyhint="search" aria-label="搜尋植物">'
                f'<p class="alias" id="meta">共 {len(plants)} 種・第 {n}/{total} 頁</p>')
        index = f'{head}<ul class="list" id="list">{items}</ul>{nav}<div id="results" hidden></div>'
        out = SITE if n == 1 else os.path.join(SITE, "page", str(n))
        os.makedirs(out, exist_ok=True)
        open(os.path.join(out, "index.html"), "w", encoding="utf-8").write(page(SITE_TITLE, index, depth, script))
    print(f"built {len(plants)} plants, {total} index page(s) -> {SITE}")


if __name__ == "__main__":
    main()
