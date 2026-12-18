"""產生可列印的名牌 PDF（A4，每張 5x3 cm：左側植物名稱、右側 QR code）到 labels/。

用法：
  python scripts/make_labels.py              # 全部植物
  python scripts/make_labels.py 005 012 3    # 只印指定編號
  python scripts/make_labels.py --published-only
  python scripts/make_labels.py --copies 2   # 每種印 2 張
列印請選「實際大小 / 100%」，不要「縮放至符合頁面」，否則尺寸會不準。
"""
import glob, json, os, re, sys
import pymupdf
import segno

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_site import parse  # 重用 frontmatter 解析

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MM = 72 / 25.4
LABEL_W, LABEL_H = 50 * MM, 30 * MM
PAGE_W, PAGE_H = 210 * MM, 297 * MM
COLS, ROWS = 4, 9
MARGIN_X = (PAGE_W - COLS * LABEL_W) / 2
MARGIN_Y = (PAGE_H - ROWS * LABEL_H) / 2
QR_SIZE = 21 * MM   # 含 4 格安靜區的外框大小
PAD = 3 * MM
FONT_CANDIDATES = ["msjhbd.ttc", "msjh.ttc", "NotoSansTC-VF.ttf", "kaiu.ttf"]


def find_font():
    for f in FONT_CANDIDATES:
        p = os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", f)
        if os.path.exists(p):
            return p
    sys.exit("找不到中文字型，請在 FONT_CANDIDATES 加入可用的字型檔")


def draw_qr(page, x, y, size, url):
    """以向量方塊繪製 QR；size 為「模組區 + 4 格安靜區」的總邊長。"""
    m = [[bool(c) for c in row] for row in segno.make(url, error="m", micro=False).matrix]
    n = len(m)
    cell = size / (n + 8)
    shape = page.new_shape()
    for r, row in enumerate(m):
        c = 0
        while c < n:  # 合併橫向連續黑格，減少繪製物件
            if row[c]:
                s = c
                while c < n and row[c]:
                    c += 1
                shape.draw_rect(pymupdf.Rect(x + (4 + s) * cell, y + (4 + r) * cell,
                                             x + (4 + c) * cell, y + (5 + r) * cell))
            else:
                c += 1
    shape.finish(color=None, fill=(0, 0, 0))
    shape.commit()


def fit_lines(font, text, width, sizes):
    """回傳 (size, lines)：先試單行由大到小，再試兩行平均拆分。"""
    for s in sizes:
        if font.text_length(text, fontsize=s) <= width:
            return s, [text]
    half = (len(text) + 1) // 2
    two = [text[:half], text[half:]]
    for s in sizes:
        if all(font.text_length(t, fontsize=s) <= width for t in two):
            return s, two
    return sizes[-1], two


def split_name(name):
    m = re.match(r"^(.*?)\s*[（(](.*?)[）)]\s*$", name)
    return (m.group(1), m.group(2)) if m else (name, "")


def draw_label(page, font, fname, x, y, meta, base):
    page.draw_rect(pymupdf.Rect(x, y, x + LABEL_W, y + LABEL_H), color=(0.6, 0.6, 0.6),
                   width=0.4, dashes="[2 2] 0")
    qy = y + (LABEL_H - QR_SIZE) / 2
    draw_qr(page, x + LABEL_W - QR_SIZE - 1.5 * MM, qy, QR_SIZE, f"{base.rstrip('/')}/p/{meta['id']}/")
    text_w = LABEL_W - QR_SIZE - PAD - 1.5 * MM - 1 * MM
    main, extra = split_name(meta["name"])
    size, lines = fit_lines(font, main, text_w, [17, 16, 15, 14, 13, 12, 11, 10, 9])
    lh = size * 1.25
    infos = [extra] if extra else []
    # OCR 常吃掉學名的空格；沒有空格的視為亂碼，不印
    if " " in meta.get("scientific_name", "").strip():
        infos.append(meta["scientific_name"])
    if meta.get("family"):
        infos.append(meta["family"])
    small = 7.5
    block = lh * len(lines) + (small * 1.35) * len(infos)
    ty = y + (LABEL_H - block) / 2 + size
    for ln in lines:
        page.insert_text((x + PAD, ty), ln, fontname=fname, fontsize=size, color=(0, 0, 0))
        ty += lh
    ty += small * 0.2
    for t in infos:
        s2, ls = fit_lines(font, t, text_w, [small, 7, 6.5, 6])
        page.insert_text((x + PAD, ty), ls[0], fontname=fname, fontsize=s2, color=(0.3, 0.3, 0.3))
        ty += small * 1.35
    # 編號放在 QR 下方、與 QR 置中對齊（避免與左側文字重疊）
    tag = f"No.{meta['id']}"
    tw = font.text_length(tag, fontsize=6)
    qcx = x + LABEL_W - QR_SIZE / 2 - 1.5 * MM
    page.insert_text((qcx - tw / 2, y + LABEL_H - 1.2 * MM), tag, fontname=fname,
                     fontsize=6, color=(0.5, 0.5, 0.5))


def main():
    args = sys.argv[1:]
    copies = 1
    if "--copies" in args:
        i = args.index("--copies")
        copies = int(args[i + 1])
        del args[i:i + 2]
    only_pub = "--published-only" in args
    ids = {a.zfill(3) for a in args if not a.startswith("--")}
    base = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))["base_url"]
    plants = [parse(p)[0] for p in sorted(glob.glob(os.path.join(ROOT, "plants", "*.md")))]
    if ids:
        missing = ids - {m["id"] for m in plants}
        if missing:
            sys.exit(f"找不到編號：{sorted(missing)}")
        plants = [m for m in plants if m["id"] in ids]
    if only_pub:
        plants = [m for m in plants if m.get("reviewed")]
    plants = [m for m in plants for _ in range(copies)]
    if not plants:
        sys.exit("沒有可列印的植物")

    fpath = find_font()
    font = pymupdf.Font(fontfile=fpath)
    doc = pymupdf.open()
    per = COLS * ROWS
    for start in range(0, len(plants), per):
        page = doc.new_page(width=PAGE_W, height=PAGE_H)
        page.insert_font(fontname="cjk", fontfile=fpath)
        for k, meta in enumerate(plants[start:start + per]):
            r, c = divmod(k, COLS)
            draw_label(page, font, "cjk", MARGIN_X + c * LABEL_W, MARGIN_Y + r * LABEL_H, meta, base)
    out_dir = os.path.join(ROOT, "labels")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "labels.pdf")
    try:
        doc.save(out)
    except Exception:
        # 檔案可能正被 PDF 閱讀器／IDE 開啟而無法覆寫 → 改存帶時間的備用檔名
        import time
        out = os.path.join(out_dir, f"labels-{time.strftime('%H%M%S')}.pdf")
        doc.save(out)
        print("! labels.pdf 無法覆寫（可能正開啟中），已改存備用檔名")
    print(f"{len(plants)} 張名牌、{len(doc)} 頁 -> {out}")


if __name__ == "__main__":
    main()
