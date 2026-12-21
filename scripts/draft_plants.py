"""從 knowledge/*.md 擷取各植物資料卡，產生 plants/NNN-名稱.md 草稿。

- 已存在的物種（以中文名判斷）不會被覆蓋，編號也不會變動（編號即 QR 網址的一部分）。
- 新草稿一律 reviewed: false，需人工審核。
用法：python scripts/draft_plants.py [--dry-run]
      python scripts/draft_plants.py --refresh [--dry-run]   # 用最新解析器補強「未審核」植物的空白/截斷欄位
"""
import glob, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KNOW, PLANTS = os.path.join(ROOT, "knowledge"), os.path.join(ROOT, "plants")

FIELDS = {
    "科別": "family", "別名": "aliases", "採集月份": "collect_month", "熟果": "ripe_color",
    "催芽方式": "germination", "保存與否": "storable", "種植方式": "planting",
    "發芽難易度": "difficulty",
}
FIELD_RE = re.compile(r"^(科\s*別|別\s*名|採集月份|熟\s*果|催芽方式|保存與否|種植方式|發芽難易度)\s*[:：]\s*(.*)$")
# 資料卡上其他不收錄的欄位：只用來「截斷」前一個欄位的值，避免被當成斷行接上去
OTHER_RE = re.compile(r"^(俗\s*名|商品名|種子處理度|種植難易度)\s*[:：]\s*(.*)$")
LEGEND_RE = re.compile(r"^[（(]\s*研究所\s*/.*[）)]$")
NAME_RE = re.compile(r"^種植植物(?:介紹)?\s*[:：]\s*(.+)$")
PAGE_RE = re.compile(r"^## 第 (\d+) 頁\s*$", re.M)


def split_pages(text):
    parts = PAGE_RE.split(text)
    return [(int(parts[i]), parts[i + 1].strip()) for i in range(1, len(parts), 2)]


LABEL_FIX = [
    (re.compile(r"^[•・· \t]*" + r"\s*".join(lab) + r"(?=[ \t]*[:：])", re.M), lab)
    for lab in FIELDS
]
FOOTER_RE = re.compile(r"^(台北市內湖社區大學.*|DIY|\d{1,3})$")


def normalize_labels(body):
    """OCR 常把欄位名拆成兩行（「科」/「別：」、「熟」/「果：」），先接回去。"""
    for rx, lab in LABEL_FIX:
        body = rx.sub(lab, body)
    return body


def parse_card(body):
    """回傳 (名稱或None, 欄位dict)；欄位數 >=2 或有名稱才算資料卡。
    值被 OCR 斷成多行時（如「去殼去皮、泡水」/「、悶」），後續行直接接在前一個欄位值後面。"""
    name, fields, last = None, {}, None
    for line in normalize_labels(body).splitlines():
        line = line.strip().lstrip("•・· ").strip()
        if m := NAME_RE.match(line):
            name, last = m.group(1).strip(), None
        elif m := FIELD_RE.match(line):
            key = FIELDS[re.sub(r"\s", "", m.group(1))]
            fields[key] = m.group(2).strip()
            last = key
        elif m := OTHER_RE.match(line):
            if re.sub(r"\s", "", m.group(1)) == "種植難易度" and not fields.get("difficulty"):
                fields["difficulty"] = m.group(2).strip()
            last = None
        elif not line or LEGEND_RE.match(line):
            last = None
        elif FOOTER_RE.match(line):
            continue  # 頁尾（社大名稱、頁碼）不屬於欄位值
        elif last:
            fields[last] += line
    if fields.get("difficulty"):  # 同一行後面黏著的括號圖例（研究所/大學/…）去掉
        fields["difficulty"] = re.sub(r"\s*[（(]\s*(研究所|博士班)\s*/.*$", "", fields["difficulty"]).strip()
    return name, fields


def slug_name(name):
    return re.sub(r'[\\/:*?"<>|\s]', "", name)


def species_from_file(path):
    pages = split_pages(open(path, encoding="utf-8").read())
    out, cur = [], None
    for num, body in pages:
        name, fields = parse_card(body)
        is_card = bool(name) or len(fields) >= 2
        if is_card:
            if cur and not cur["body_pages"] and (cur["name"] is None or name is None):
                # 資料卡被拆成相鄰兩頁（名稱與欄位分開）→ 合併
                cur["name"] = cur["name"] or name
                cur["fields"].update(fields)
                cur["pages"].append(num)
                continue
            cur = {"name": name, "fields": fields, "pages": [num], "body_pages": [],
                   "source": os.path.basename(path)}
            out.append(cur)
        elif cur and body:
            cur["body_pages"].append((num, body))
            cur["pages"].append(num)
    return out


def sci_name(sp):
    for _, body in sp["body_pages"]:
        if m := re.search(r"學名\s*[:：]\s*(.+)", body):
            return m.group(1).strip()
    return ""


def guess_family(sp):
    for _, body in sp["body_pages"]:
        if m := re.search(r"([\u4e00-\u9fff]{1,8}科)植物的特徵", body):
            return m.group(1)
    return ""


def render(idx, sp):
    f = sp["fields"]
    if not f.get("family"):
        f["family"] = guess_family(sp)
    q = lambda s: '"' + s.replace('"', "'") + '"'
    aliases = [a.strip() for a in re.split(r"[、,，]", f.get("aliases", "")) if a.strip()]
    lines = ["---", f'id: "{idx:03d}"', f"name: {q(sp['name'])}",
             "aliases: [" + ", ".join(q(a) for a in aliases) + "]",
             f"scientific_name: {q(sci_name(sp))}", f"family: {q(f.get('family', ''))}"]
    for k in ("collect_month", "ripe_color", "germination", "storable", "planting", "difficulty"):
        lines.append(f"{k}: {q(f.get(k, ''))}")
    lines += [f"source: {q(sp['source'])}", f"source_pages: [{sp['pages'][0]}, {sp['pages'][-1]}]",
              "photos: []", "reviewed: false", "---", "",
              "<!-- 以下為課程筆記 OCR 原文，請審核後改寫成給訪客看的介紹，並把 reviewed 改為 true -->", ""]
    import plantlib
    for num, body in sp["body_pages"]:
        body = plantlib.strip_footer(body)  # 投影片頁尾（黑字壓黑底的隱形文字）對訪客是雜訊
        if body:
            lines += [f"### 原第 {num} 頁", "", body, ""]
    return "\n".join(lines)


def refresh(dry):
    """用目前的解析器重新解析課程筆記，補強「未審核」植物的欄位。
    只在原欄位為空、或新值是原值的延伸（如「柏科」→「柏科杉亞科」）時才覆蓋；已審核的植物完全不動。"""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import plantlib as pl
    cur = {m["name"]: (p, m, b) for p, m, b in pl.load_all()}
    done = set()
    for path in sorted(glob.glob(os.path.join(KNOW, "*.md"))):
        for sp in species_from_file(path):
            hit = cur.get(sp["name"])
            if not hit or sp["name"] in done or hit[1].get("source") != sp["source"]:
                continue
            done.add(sp["name"])
            fpath, meta, body = hit
            if meta.get("reviewed"):
                continue
            changes = []
            for k, v in sp["fields"].items():
                if not v:
                    continue
                if k == "aliases":
                    new = [a.strip() for a in re.split(r"[、,，]", v) if a.strip()]
                    if not meta.get("aliases"):
                        meta["aliases"] = new; changes.append((k, "", v))
                    continue
                old = meta.get(k) or ""
                if v != old and (not old or v.startswith(old.rstrip("/(（"))):
                    meta[k] = v; changes.append((k, old, v))
            if changes:
                print(f"{meta['id']} {meta['name']}: " + "；".join(f"{k} {o!r}→{n!r}" for k, o, n in changes))
                if not dry:
                    open(fpath, "w", encoding="utf-8").write(pl.dump(meta, body))


def main():
    dry = "--dry-run" in sys.argv
    if "--refresh" in sys.argv:
        return refresh(dry)
    os.makedirs(PLANTS, exist_ok=True)
    existing = {}
    for p in glob.glob(os.path.join(PLANTS, "*.md")):
        t = open(p, encoding="utf-8").read()
        if m := re.search(r'^name:\s*"(.*)"', t, re.M):
            existing[m.group(1)] = p
    # 已作廢（刪除）的編號不可重用：記在 plants/retired_ids.txt（每行一個編號）
    retired = set()
    rp = os.path.join(PLANTS, "retired_ids.txt")
    if os.path.exists(rp):
        retired = {int(x) for x in open(rp, encoding="utf-8").read().split() if x.isdigit()}
    nxt = 1 + max([int(os.path.basename(p)[:3]) for p in existing.values()] + list(retired) or [0])
    for path in sorted(glob.glob(os.path.join(KNOW, "*.md"))):
        for sp in species_from_file(path):
            if not sp["name"]:
                print(f"! 找不到名稱（頁 {sp['pages'][0]}，{sp['fields'].get('family','?')}）：{sp['source'][:12]}")
                continue
            if sp["name"] in existing:
                print("skip (exists):", sp["name"]); continue
            existing[sp["name"]] = "(本次新增)"  # 同一次執行中重複出現的名稱也略過
            fn = os.path.join(PLANTS, f"{nxt:03d}-{slug_name(sp['name'])}.md")
            print(f"{'would write' if dry else 'write'}: {os.path.basename(fn)}  科別={sp['fields'].get('family','?')}  頁{sp['pages'][0]}-{sp['pages'][-1]}")
            if not dry:
                open(fn, "w", encoding="utf-8").write(render(nxt, sp))
            nxt += 1


if __name__ == "__main__":
    main()
