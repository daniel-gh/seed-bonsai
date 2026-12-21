"""plants/*.md 的共用讀寫函式（供審核頁面、照片擷取等使用）。"""
import glob, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_site import parse  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLANTS_DIR = os.path.join(ROOT, "plants")
PHOTOS_DIR = os.path.join(ROOT, "photos")
CAND_DIR = os.path.join(ROOT, "photo-candidates")

KEY_ORDER = ["id", "name", "aliases", "scientific_name", "family", "collect_month", "ripe_color",
             "germination", "storable", "planting", "difficulty", "source", "source_pages",
             "photos", "photo_captions", "reviewed"]
SUSPECT_DIFFICULTY = set()  # 「大學」等為課程難易度等級，非 OCR 錯誤


def q(s):
    return '"' + str(s).replace('"', "'").replace("\n", " ").replace("\r", " ").strip() + '"'


def slug_name(name):
    return re.sub(r'[\\/:*?"<>|\s.]', "", name)


def split_name(name):
    """「毛柿（台灣黑檀）」→ ("毛柿", "台灣黑檀")。名牌大字與照片檔名都用括號前的主名稱。"""
    m = re.match(r"^(.*?)\s*[（(](.*?)[）)]\s*$", name)
    return (m.group(1), m.group(2)) if m else (name, "")


def photo_filename(meta, n=None):
    """照片檔名規則：<編號>-<名牌上的植物名稱>.jpg；同一種植物的第 2 張起為 <編號>-<名稱>-2.jpg。
    名稱與名牌大字相同（括號內別名不放進檔名）。"""
    base = f"{meta['id']}-{slug_name(split_name(meta['name'])[0])}"
    return f"{base}.jpg" if not n or n == 1 else f"{base}-{n}.jpg"


def dump(meta, body):
    keys = [k for k in KEY_ORDER if k in meta] + [k for k in meta if k not in KEY_ORDER]
    lines = ["---"]
    for k in keys:
        v = meta[k]
        if isinstance(v, bool):
            lines.append(f"{k}: {'true' if v else 'false'}")
        elif isinstance(v, list):
            items = [str(x) if k == "source_pages" and str(x).isdigit() else q(x) for x in v]
            lines.append(f"{k}: [{', '.join(items)}]")
        else:
            lines.append(f"{k}: {q(v)}")
    lines += ["---", ""]
    if not meta.get("reviewed"):
        lines += ["<!-- 以下為課程筆記 OCR 原文，請審核後改寫成給訪客看的介紹，並把 reviewed 改為 true -->", ""]
    return "\n".join(lines) + body.strip() + "\n"


def load_all():
    out = []
    for p in sorted(glob.glob(os.path.join(PLANTS_DIR, "*.md"))):
        meta, body = parse(p)
        out.append((p, meta, body))
    return out


def find(pid):
    for p, meta, body in load_all():
        if meta.get("id") == pid:
            return p, meta, body
    return None


def field_warnings(meta):
    w = {}
    if not meta.get("family"):
        w["family"] = "科別為空"
    sci = meta.get("scientific_name", "")
    if not sci:
        w["scientific_name"] = "學名為空，請補上"
    elif " " not in sci.strip():
        w["scientific_name"] = "學名疑似 OCR 亂碼（缺空格），請修正"
    if meta.get("difficulty") in SUSPECT_DIFFICULTY:
        w["difficulty"] = "疑似 OCR 把星號誤判成「大學」，請對照 PDF 修正"
    if not meta.get("photos"):
        w["photos"] = "尚無照片"
    return w
