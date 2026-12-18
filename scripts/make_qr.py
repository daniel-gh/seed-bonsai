"""為每種植物產生 QR code（SVG + PNG）到 qr/ 。
QR 內容 = config.json 的 base_url + p/<編號>/ 。
用法：python scripts/make_qr.py
"""
import glob, json, os, re
import segno

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "qr")


def load_plants():
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, "plants", "*.md"))):
        t = open(p, encoding="utf-8").read()
        out.append((re.search(r'^id:\s*"(.*)"', t, re.M).group(1),
                    re.search(r'^name:\s*"(.*)"', t, re.M).group(1)))
    return out


def qr_url(base, pid):
    return f"{base.rstrip('/')}/p/{pid}/"


def main():
    base = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))["base_url"]
    os.makedirs(OUT, exist_ok=True)
    for pid, name in load_plants():
        url = qr_url(base, pid)
        # 容錯等級 M：約可修復 15% 損毀，兼顧密度與磨損耐受
        q = segno.make(url, error="m", micro=False)
        q.save(os.path.join(OUT, f"{pid}.svg"), scale=10, border=4)
        q.save(os.path.join(OUT, f"{pid}.png"), scale=10, border=4)
        print(pid, name, url)


if __name__ == "__main__":
    main()
