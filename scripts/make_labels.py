"""產生可列印的名牌 PDF（A4：左側植物名稱、右側 QR code）到 labels/。預設每張 4x1.8 cm（40x18 mm）。

用法：
  python scripts/make_labels.py              # 全部植物
  python scripts/make_labels.py 005 012 3    # 只印指定編號
  python scripts/make_labels.py --size 40x25 # 改名牌尺寸（寬x高 mm），QR 與文字會依比例縮放
  python scripts/make_labels.py --test-sizes # 產生「尺寸測試頁」：同一頁放多種尺寸，印出來實測 QR 能否掃描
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
PAGE_W, PAGE_H = 210 * MM, 297 * MM
PAGE_MARGIN = 5 * MM  # 印表機不可列印邊界的保守估計（與原 50x30 排版相同：4 欄 x 9 列）
DEFAULT_SIZE = (40, 18)


class Layout:
    """依名牌尺寸（mm）推算版面。
    - QR 外框（含 4 格安靜區）= min(高×0.95, 寬×0.42)：寬度是主要限制，所以名牌「高度」縮小到
      約等於 QR 外框時，QR 與文字大小都不變，只是上下空白變少。
    - 字級依 min(max(高,25)/30, 寬/48) 縮放：高度低於 25 mm 時字不再跟著縮小。
    - 高度 < 23 mm 時不印編號（No.xxx）：QR 下方已沒有空間，左欄也放不下第三行。"""

    def __init__(self, w_mm, h_mm):
        self.w_mm, self.h_mm = w_mm, h_mm
        self.W, self.H = w_mm * MM, h_mm * MM
        k = min(max(h_mm, 25) / 30, w_mm / 48)
        self.k = k
        self.hide_tag = h_mm < 23
        self.qr = min(h_mm * 0.95, w_mm * 0.42) * MM       # 含安靜區的外框
        self.pad = 3 * MM * k                               # 文字左邊距
        self.gap = 1.5 * MM * k                             # QR 右邊距
        self.text_w = self.W - self.qr - self.pad - self.gap - 1 * MM * k
        self.sizes = [max(5, round(x * k, 1)) for x in (17, 16, 15, 14, 13, 12, 11, 10, 9)]
        self.sizes = sorted(set(self.sizes), reverse=True)
        self.small = max(4.5, 7.5 * k)                      # 別名、科別
        self.tag = max(4.5, 6 * k)                          # 編號
        # 加一點容差，避免 5.0 欄被浮點誤差算成 4 欄
        self.cols = int((PAGE_W - 2 * PAGE_MARGIN) / self.W + 1e-6)
        self.rows = int((PAGE_H - 2 * PAGE_MARGIN) / self.H + 1e-6)
        self.mx = (PAGE_W - self.cols * self.W) / 2
        self.my = (PAGE_H - self.rows * self.H) / 2


def parse_size(txt):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*[xX×*]\s*(\d+(?:\.\d+)?)", txt)
    if not m:
        sys.exit(f"尺寸格式應為 寬x高（mm），例如 40x25；收到：{txt}")
    return float(m.group(1)), float(m.group(2))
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


from plantlib import split_name  # noqa: E402  與照片檔名共用同一規則（括號前為名牌大字）


def draw_label(page, font, fname, x, y, meta, base, L):
    page.draw_rect(pymupdf.Rect(x, y, x + L.W, y + L.H), color=(0.6, 0.6, 0.6),
                   width=0.4, dashes="[2 2] 0")
    qy = y + (L.H - L.qr) / 2
    draw_qr(page, x + L.W - L.qr - L.gap, qy, L.qr, f"{base.rstrip('/')}/p/{meta['id']}/")
    text_w = L.text_w
    main, extra = split_name(meta["name"])
    size, lines = fit_lines(font, main, text_w, L.sizes)
    lh = size * 1.25
    infos = [extra] if extra else []
    # OCR 常吃掉學名的空格；沒有空格的視為亂碼，不印
    if " " in meta.get("scientific_name", "").strip():
        infos.append(meta["scientific_name"])
    if meta.get("family"):
        infos.append(meta["family"])
    small = L.small
    tag = f"No.{meta['id']}"
    # 以「墨水實際範圍」置中，上下留白才會對稱。
    # 實測此中文字型：字墨在基線上方約 0.83 倍字級、基線下方約 0.05 倍字級
    # （字型標示的 ascender/descender 為 1.08/0.25，是預留空間，不是墨水範圍，不能拿來置中）。
    INK_UP, INK_DOWN = 0.83, 0.05
    # 公式要與下面的繪圖迴圈完全一致：大字每行畫完都 ty += lh；有小字時再 += small*0.2，
    # 每行小字畫完 += small*1.35。最後一行的基線 = 第一行基線 + 這些位移（扣掉最後一次 += ）。
    if infos:
        last_base = lh * len(lines) + small * 0.2 + small * 1.35 * (len(infos) - 1)
        last_size = small
    else:
        last_base = lh * (len(lines) - 1)
        last_size = size
    block = size * INK_UP + last_base + last_size * INK_DOWN
    ty = y + (L.H - block) / 2 + size * INK_UP
    for ln in lines:
        page.insert_text((x + L.pad, ty), ln, fontname=fname, fontsize=size, color=(0, 0, 0))
        ty += lh
    ty += small * 0.2
    for t in infos:
        s2, ls = fit_lines(font, t, text_w, [small, small * 7 / 7.5, small * 6.5 / 7.5, small * 6 / 7.5])
        page.insert_text((x + L.pad, ty), ls[0], fontname=fname, fontsize=s2, color=(0.3, 0.3, 0.3))
        ty += small * 1.35
    if L.hide_tag:  # 矮名牌不印編號（編號仍在 QR 網址 /p/<編號>/ 內）
        return
    # 編號放在 QR 下方、與 QR 置中對齊（避免與左側文字重疊）
    tw = font.text_length(tag, fontsize=L.tag)
    qcx = x + L.W - L.qr / 2 - L.gap
    page.insert_text((qcx - tw / 2, y + L.H - 1.2 * MM * L.k), tag, fontname=fname,
                     fontsize=L.tag, color=(0.5, 0.5, 0.5))


def save_pdf(doc, name):
    out_dir = os.path.join(ROOT, "labels")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, name)
    try:
        doc.save(out)
    except Exception:
        # 檔案可能正被 PDF 閱讀器／IDE 開啟而無法覆寫 → 改存帶時間的備用檔名
        import time
        out = os.path.join(out_dir, f"{os.path.splitext(name)[0]}-{time.strftime('%H%M%S')}.pdf")
        doc.save(out)
        print(f"! {name} 無法覆寫（可能正開啟中），已改存備用檔名")
    return out


# 測試頁用的尺寸（寬x高 mm）。每種尺寸一區，印出來用手機實掃，決定要用哪一種
TEST_SIZES = [(40, 25), (40, 20), (40, 19), (40, 18)]
TEST_IDS = ["002", "013", "027", "071", "001"]  # 含 5 字名稱、含括號別名（最擠的情況），用來看文字是否塞得下


def make_test_page(plants, base, fpath, font):
    doc = pymupdf.open()
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    page.insert_font(fontname="cjk", fontfile=fpath)
    by_id = {m["id"]: m for m in plants}
    picks = [by_id[i] for i in TEST_IDS if i in by_id] or plants[:4]
    y = PAGE_MARGIN + 14 * MM
    page.insert_text((PAGE_MARGIN, PAGE_MARGIN + 4 * MM),
                     "名牌尺寸測試頁：請用「實際大小 100%」列印，再用手機掃每一張",
                     fontname="cjk", fontsize=11, color=(0, 0, 0))
    page.insert_text((PAGE_MARGIN, PAGE_MARGIN + 9 * MM),
                     "目標：貼在盆栽上、手機距離約 10–20 公分，每張都要能一次掃開。找出「還能穩定掃開的最小尺寸」。",
                     fontname="cjk", fontsize=8, color=(0.3, 0.3, 0.3))
    for w, h in TEST_SIZES:
        L = Layout(w, h)
        qr_body = L.qr / MM * 33 / 41
        page.insert_text((PAGE_MARGIN, y + 3 * MM),
                         f"{w}x{h} mm  （QR 圖案約 {qr_body:.1f} mm，每格約 {L.qr / MM / 41:.2f} mm）",
                         fontname="cjk", fontsize=9, color=(0, 0, 0.6))
        y += 5 * MM
        # 每個尺寸固定一整列、名牌緊鄰排列（與正式列印相同；虛線即裁切線）
        n = max(1, int((PAGE_W - 2 * PAGE_MARGIN) // L.W))
        x0 = (PAGE_W - n * L.W) / 2
        for k in range(n):
            draw_label(page, font, "cjk", x0 + k * L.W, y, picks[k % len(picks)], base, L)
        y += L.H + 7 * MM
    return doc


def main():
    args = sys.argv[1:]
    copies = 1
    if "--copies" in args:
        i = args.index("--copies")
        copies = int(args[i + 1])
        del args[i:i + 2]
    size = DEFAULT_SIZE
    if "--size" in args:
        i = args.index("--size")
        size = parse_size(args[i + 1])
        del args[i:i + 2]
    test_sizes = "--test-sizes" in args
    only_pub = "--published-only" in args
    ids = {a.zfill(3) for a in args if not a.startswith("--")}
    base = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))["base_url"]
    plants = [parse(p)[0] for p in sorted(glob.glob(os.path.join(ROOT, "plants", "*.md")))]
    fpath = find_font()
    font = pymupdf.Font(fontfile=fpath)
    if test_sizes:
        out = save_pdf(make_test_page(plants, base, fpath, font), "test-sizes.pdf")
        print(f"尺寸測試頁（{', '.join(f'{w}x{h}' for w, h in TEST_SIZES)} mm）-> {out}")
        return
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

    L = Layout(*size)
    doc = pymupdf.open()
    per = L.cols * L.rows
    for start in range(0, len(plants), per):
        page = doc.new_page(width=PAGE_W, height=PAGE_H)
        page.insert_font(fontname="cjk", fontfile=fpath)
        for k, meta in enumerate(plants[start:start + per]):
            r, c = divmod(k, L.cols)
            draw_label(page, font, "cjk", L.mx + c * L.W, L.my + r * L.H, meta, base, L)
    out = save_pdf(doc, "labels.pdf" if size == DEFAULT_SIZE else f"labels-{size[0]:g}x{size[1]:g}.pdf")
    print(f"{len(plants)} 張名牌（{size[0]:g}x{size[1]:g} mm，每頁 {per} 張）、{len(doc)} 頁 -> {out}")


if __name__ == "__main__":
    main()
