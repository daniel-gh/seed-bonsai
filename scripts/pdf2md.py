import sys, os, re
import glob, warnings
warnings.filterwarnings('ignore')
import fitz
import numpy as np
from rapidocr_onnxruntime import RapidOCR

ocr = RapidOCR()


def convert(pdf, out, maxp=None):
    doc = fitz.open(pdf)
    n = len(doc) if maxp is None else min(maxp, len(doc))
    title = os.path.splitext(os.path.basename(pdf))[0]
    parts = [f"# {title}\n", f"> 來源：{os.path.basename(pdf)}（OCR 轉換，共 {len(doc)} 頁）\n"]
    cjk = re.compile(r"[\u4e00-\u9fff]")
    for i in range(n):
        page = doc[i]
        txt = page.get_text().strip()
        if len(cjk.findall(txt)) < 10:
            pix = page.get_pixmap(dpi=200)
            img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)
            if pix.n == 4:
                img = img[:, :, :3]
            res, _ = ocr(img[:, :, ::-1] if pix.n >= 3 else img)
            rows = []
            for box, t, c in (res or []):
                y = (box[0][1] + box[2][1]) / 2
                h = abs(box[2][1] - box[0][1])
                rows.append([y, h, box[0][0], t])
            rows.sort(key=lambda r: r[0])
            lines, cur = [], []
            for r in rows:
                if cur and abs(r[0] - cur[-1][0]) > max(r[1], cur[-1][1]) * 0.5:
                    lines.append(cur); cur = []
                cur.append(r)
            if cur:
                lines.append(cur)
            txt = "\n\n".join(" ".join(x[3] for x in sorted(l, key=lambda r: r[2])) for l in lines)
        parts.append(f"## 第 {i+1} 頁\n\n{txt}\n")
        print(i + 1, "/", n, flush=True)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, "w", encoding="utf-8").write("\n".join(parts))


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    src_dir, dst_dir = os.path.join(root, "class-materials"), os.path.join(root, "knowledge")
    for pdf in sorted(glob.glob(os.path.join(src_dir, "*.pdf"))):
        out = os.path.join(dst_dir, os.path.splitext(os.path.basename(pdf))[0] + ".md")
        if os.path.exists(out):
            print("skip (exists):", os.path.basename(pdf)); continue
        print("converting:", os.path.basename(pdf), flush=True)
        convert(pdf, out)
