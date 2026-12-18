"""從 knowledge/*.md 擷取各植物資料卡，產生 plants/NNN-名稱.md 草稿。

- 已存在的物種（以中文名判斷）不會被覆蓋，編號也不會變動（編號即 QR 網址的一部分）。
- 新草稿一律 reviewed: false，需人工審核。
用法：python scripts/draft_plants.py [--dry-run]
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
NAME_RE = re.compile(r"^種植植物\s*[:：]\s*(.+)$")
PAGE_RE = re.compile(r"^## 第 (\d+) 頁\s*$", re.M)


def split_pages(text):
    parts = PAGE_RE.split(text)
    return [(int(parts[i]), parts[i + 1].strip()) for i in range(1, len(parts), 2)]


def parse_card(body):
    """回傳 (名稱或None, 欄位dict)；欄位數 >=2 或有名稱才算資料卡。"""
    name, fields, last = None, {}, None
    for line in body.splitlines():
        line = line.strip()
        if m := NAME_RE.match(line):
            name, last = m.group(1).strip(), None
        elif m := FIELD_RE.match(line):
            key = FIELDS[re.sub(r"\s", "", m.group(1))]
            fields[key] = m.group(2).strip()
            last = key
        elif last == "aliases" and line:  # 別名換行延續
            fields[last] += line
        else:
            last = None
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
    for num, body in sp["body_pages"]:
        lines += [f"### 原第 {num} 頁", "", body, ""]
    return "\n".join(lines)


def main():
    dry = "--dry-run" in sys.argv
    os.makedirs(PLANTS, exist_ok=True)
    existing = {}
    for p in glob.glob(os.path.join(PLANTS, "*.md")):
        t = open(p, encoding="utf-8").read()
        if m := re.search(r'^name:\s*"(.*)"', t, re.M):
            existing[m.group(1)] = p
    nxt = 1 + max([int(os.path.basename(p)[:3]) for p in existing.values()] or [0])
    for path in sorted(glob.glob(os.path.join(KNOW, "*.md"))):
        for sp in species_from_file(path):
            if not sp["name"]:
                print(f"! 找不到名稱（頁 {sp['pages'][0]}，{sp['fields'].get('family','?')}）：{sp['source'][:12]}")
                continue
            if sp["name"] in existing:
                print("skip (exists):", sp["name"]); continue
            fn = os.path.join(PLANTS, f"{nxt:03d}-{slug_name(sp['name'])}.md")
            print(f"{'would write' if dry else 'write'}: {os.path.basename(fn)}  科別={sp['fields'].get('family','?')}  頁{sp['pages'][0]}-{sp['pages'][-1]}")
            if not dry:
                open(fn, "w", encoding="utf-8").write(render(nxt, sp))
            nxt += 1


if __name__ == "__main__":
    main()
