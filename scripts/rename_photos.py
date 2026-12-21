"""把 photos/ 內的照片改成 <編號>-<植物名稱>.jpg，並同步更新 plants/*.md 的 photos 欄位。
- 只改名稱符合「舊規則」的檔案（<編號>.jpg、<編號>-N.jpg）；已是新名稱的略過，可重複執行。
- 改名後內容不變；網站與 QR 網址以編號為準，不受影響。
用法：python scripts/rename_photos.py [--dry-run]
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plantlib


def main():
    dry = "--dry-run" in sys.argv
    changed = 0
    for path, meta, body in plantlib.load_all():
        new_list, touched = [], False
        for i, old in enumerate(meta.get("photos", []), 1):
            new = plantlib.photo_filename(meta, i)
            if old == new:
                new_list.append(old); continue
            src, dst = os.path.join(plantlib.PHOTOS_DIR, old), os.path.join(plantlib.PHOTOS_DIR, new)
            if not os.path.exists(src):
                print(f"! {meta['id']} 找不到 {old}，略過"); new_list.append(old); continue
            if os.path.exists(dst):
                print(f"! {meta['id']} 目標已存在 {new}，略過"); new_list.append(old); continue
            print(f"{old} -> {new}")
            if not dry:
                os.rename(src, dst)
            new_list.append(new); touched = True
        if touched:
            meta["photos"] = new_list
            changed += 1
            if not dry:
                open(path, "w", encoding="utf-8").write(plantlib.dump(meta, body))
    print(f"{'將改名' if dry else '已改名'} {changed} 種植物的照片")


if __name__ == "__main__":
    main()
