"""從 class-materials/*.pdf 擷取各植物資料卡頁「左邊那張圖」作為主照片。

- 資料卡頁 = plants/*.md 的 source_pages 第一頁（必要時往後找一頁）。
- 略過重複出現在多頁的圖（課程 logo）與太小的圖；其餘取最靠左的一張。
- 存成 photos/<編號>-<植物名稱>.jpg 並寫入 frontmatter 的 photos；已有照片的植物預設略過（--force 覆蓋）。
用法：python scripts/extract_photos.py [編號 ...] [--force]
"""
import collections, io, os, sys

import pymupdf
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plantlib  # noqa: E402

MIN_SIDE = 300
LOGO_PAGES = 4
MAX_SIDE = 1400


def to_pil(doc, img):
    xref, smask = img[0], img[1]
    pix = pymupdf.Pixmap(doc, xref)
    if smask:
        pix = pymupdf.Pixmap(pix, pymupdf.Pixmap(doc, smask))
    if pix.colorspace is not None and pix.colorspace.n not in (1, 3):
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    im = Image.open(io.BytesIO(pix.tobytes("png")))
    if im.mode in ("RGBA", "LA"):
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.getchannel("A"))
        im = bg
    return im.convert("RGB")


def logo_xrefs(doc):
    pages_of = collections.defaultdict(set)
    for i, page in enumerate(doc):
        for img in page.get_images(full=True):
            pages_of[img[0]].add(i)
    return {x for x, ps in pages_of.items() if len(ps) >= LOGO_PAGES}


def left_image(doc, page, logos):
    best = None
    for img in page.get_images(full=True):
        if img[0] in logos or img[2] < MIN_SIDE or img[3] < MIN_SIDE:
            continue
        for r in page.get_image_rects(img[0]):
            if best is None or r.x0 < best[0]:
                best = (r.x0, img)
    return best[1] if best else None


def extract(ids=None, force=False, log=print):
    done = 0
    docs = {}
    os.makedirs(plantlib.PHOTOS_DIR, exist_ok=True)
    for path, meta, body in plantlib.load_all():
        if ids and meta["id"] not in ids:
            continue
        if meta.get("photos") and not force:
            log(f"skip (已有照片): {meta['id']} {meta['name']}")
            continue
        stem = os.path.splitext(meta["source"])[0]
        pdf = os.path.join(plantlib.ROOT, "class-materials", stem + ".pdf")
        if not os.path.exists(pdf):
            log(f"! 找不到 PDF：{meta['source']}")
            continue
        if stem not in docs:
            d = pymupdf.open(pdf)
            docs[stem] = (d, logo_xrefs(d))
        doc, logos = docs[stem]
        a = int(meta["source_pages"][0])
        img = None
        for pn in (a, a + 1):
            if pn <= len(doc) and (img := left_image(doc, doc[pn - 1], logos)):
                break
        if not img:
            log(f"! {meta['id']} {meta['name']}: 資料卡頁（第 {a} 頁）找不到左側圖片，需手動上傳")
            continue
        im = to_pil(doc, img)
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        fn = plantlib.photo_filename(meta)
        im.save(os.path.join(plantlib.PHOTOS_DIR, fn), "JPEG", quality=85)
        meta["photos"] = [fn]
        open(path, "w", encoding="utf-8").write(plantlib.dump(meta, body))
        done += 1
        log(f"{meta['id']} {meta['name']}: 第 {a} 頁 {im.size[0]}x{im.size[1]} -> photos/{fn}")
    return done


if __name__ == "__main__":
    args = sys.argv[1:]
    ids = {a.zfill(3) for a in args if not a.startswith("--")}
    print(f"共擷取 {extract(ids or None, force='--force' in args)} 張照片")
