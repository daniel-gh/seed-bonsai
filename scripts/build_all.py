"""一鍵：檢查 → 網站 → QR → 名牌 PDF。檢查有錯誤就停止。

用法：
  python scripts/build_all.py                 # 全部（含未審核，供預覽）
  python scripts/build_all.py --published-only  # 正式上線版：嚴格檢查，只輸出已審核
"""
import os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
pub = "--published-only" in sys.argv


def run(script, *args):
    print(f"\n=== {script} {' '.join(args)}")
    r = subprocess.run([sys.executable, os.path.join(HERE, script), *args])
    if r.returncode:
        sys.exit(f"{script} 失敗（代碼 {r.returncode}），已停止")


run("check.py", *(["--strict"] if pub else []))
run("build_site.py", *(["--published-only"] if pub else []))
run("make_qr.py")
run("make_labels.py", *(["--published-only"] if pub else []))
print("\n完成：site/（網站）、qr/（QR 圖）、labels/（名牌 PDF，見上方輸出的檔名）")
