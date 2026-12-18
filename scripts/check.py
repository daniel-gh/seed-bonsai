"""建置前的資料檢查。錯誤（ERROR）會讓指令以非 0 結束；警告（WARN）只提醒。

用法：python scripts/check.py [--strict]
  --strict：把「未審核」也視為錯誤（正式上線前使用）
"""
import glob, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_site import parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQUIRED = ["id", "name", "family"]
SUSPECT_DIFFICULTY = set()  # 「大學」等是課程用的難易度等級（研究所/大學/中學/小學/幼幼班），不是 OCR 錯誤


def main():
    strict = "--strict" in sys.argv
    errors, warns = [], []
    err = lambda p, m: errors.append(f"[ERROR] {p}: {m}")
    warn = lambda p, m: warns.append(f"[WARN]  {p}: {m}")

    cfg_path = os.path.join(ROOT, "config.json")
    try:
        base = json.load(open(cfg_path, encoding="utf-8"))["base_url"]
        if not re.match(r"^https://[^/]+/.*/$|^https://[^/]+/$", base):
            err("config.json", f"base_url 需為 https 且以 / 結尾：{base}")
    except Exception as ex:
        err("config.json", f"無法讀取 base_url（{ex}）")

    files = sorted(glob.glob(os.path.join(ROOT, "plants", "*.md")))
    if not files:
        err("plants/", "沒有任何植物檔")
    ids, names = {}, {}
    for f in files:
        fn = os.path.basename(f)
        try:
            meta, body = parse(f)
        except Exception as ex:
            err(fn, f"frontmatter 解析失敗（{ex}）"); continue
        for k in REQUIRED:
            if not meta.get(k):
                (warn if k == "family" else err)(fn, f"缺少欄位 {k}")
        pid = meta.get("id", "")
        if pid and not re.fullmatch(r"\d{3}", pid):
            err(fn, f"id 需為 3 位數字：{pid}")
        if pid and not fn.startswith(pid + "-"):
            err(fn, f"檔名開頭應為 {pid}-（id 與檔名不一致）")
        if pid in ids:
            err(fn, f"id 與 {ids[pid]} 重複")
        ids[pid] = fn
        nm = meta.get("name", "")
        if nm in names:
            err(fn, f"名稱與 {names[nm]} 重複")
        names[nm] = fn
        for ph in meta.get("photos", []):
            if not os.path.exists(os.path.join(ROOT, "photos", ph)):
                err(fn, f"找不到照片 photos/{ph}")
        sci = meta.get("scientific_name", "")
        if not sci:
            warn(fn, "學名為空")
        elif " " not in sci.strip():
            warn(fn, f"學名疑似 OCR 亂碼（無空格）：{sci}")
        if meta.get("difficulty") in SUSPECT_DIFFICULTY:
            warn(fn, f"發芽難易度「{meta['difficulty']}」疑似 OCR 誤判")
        if not meta.get("reviewed"):
            (err if strict else warn)(fn, "尚未審核（reviewed: false）")

    # QR 與設定是否同步：qr/ 缺檔
    for pid, fn in ids.items():
        if pid and not os.path.exists(os.path.join(ROOT, "qr", f"{pid}.svg")):
            warn(fn, "尚未產生 QR（python scripts/make_qr.py）")

    for line in warns + errors:
        print(line)
    unrev = sum(1 for f in files if not parse(f)[0].get("reviewed"))
    print(f"\n植物 {len(files)} 種（未審核 {unrev}）｜錯誤 {len(errors)}｜警告 {len(warns)}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
