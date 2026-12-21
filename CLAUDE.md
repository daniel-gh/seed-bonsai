# 課程資料轉換規則

當使用者說「轉換課程資料」時：
1. 執行 `python scripts/pdf2md.py`（需先有 `pymupdf`、`rapidocr-onnxruntime`，缺少時用 `python -m pip install pymupdf rapidocr-onnxruntime`）。
2. 腳本會掃描 `./class-materials/*.pdf`，只轉換 `./knowledge/` 中尚無同名 `.md` 的新檔案（OCR，每頁一節「## 第 N 頁」）。
3. 完成後回報新增了哪些檔案、頁數，並提醒 OCR 可能有辨識錯誤。
- 不要修改或覆蓋既有的 `.md`（除非使用者明確要求重轉）。

# 植物名牌系統（QR code → 手機植物介紹頁）

專案目標：盆栽名牌（預設 4×1.8 cm＝40×18 mm，植物名稱＋QR code），掃描後開啟 GitHub Pages 上的植物介紹。
網址格式：`<base_url>p/<編號>/`，`base_url` 設定在 `config.json`（不要在此檔寫入實際網址或帳號）。

## 目錄
- `class-materials/` 課程 PDF（使用者放入）→ `knowledge/` OCR markdown
- `plants/NNN-名稱.md` 單一資料來源（frontmatter 欄位＋課程原文）。**編號 NNN 即 QR 網址，一旦印出不可更改或重用**
- `photos/` 植物照片，檔名為 `<編號>-<名牌上的植物名稱>.jpg`（如 `001-中國無憂樹.jpg`；名稱帶括號時只取括號前的主名稱，與名牌大字一致，例如 `002-毛柿.jpg`；第 2 張起 `<編號>-<名稱>-2.jpg`），填入 frontmatter 的 `photos`，第一張為主圖。命名規則集中在 `plantlib.photo_filename()`；`rename_photos.py` 可把舊命名批次改名並同步 `photos` 欄位。網站上的圖片網址已做 URL 編碼
- `site/`、`qr/`、`labels/` 皆為產出物，可隨時重建，不要手動編輯。`site/` 不納入 git（`.gitignore`），由 GitHub Actions 雲端建置；`class-materials/`、`knowledge/`、`qr/`、`labels/` 也不上傳
- `.github/workflows/pages.yml` 推送到 `main` 時自動以 `build_site.py --published-only` 建置並部署；`plants/retired_ids.txt` 記錄已作廢編號
- `審核待補清單.md` 為審核用暫存檔（不上傳）；目前 76 種（001–080，缺 42、43、45、66）皆已審核並上線
- `scripts/`：`pdf2md.py`、`draft_plants.py`、`extract_photos.py`、`rename_photos.py`、`review.py`、`plantlib.py`、`check.py`、`build_site.py`、`make_qr.py`、`make_labels.py`、`build_all.py`

## 流程
1. 新增課程 PDF → 使用者說「轉換課程資料」→ 依上方規則轉成 `knowledge/*.md`
2. `python scripts/draft_plants.py` 從 knowledge 草擬新物種到 `plants/`（只新增，不覆蓋既有，編號接續；同一次執行內重名也略過）。`--refresh [--dry-run]` 用最新解析器補強「未審核」植物的空白/截斷欄位，已審核的完全不動。資料卡欄位名常被 OCR 拆成兩行（「科/別」「熟/果」），解析器會先接回；科別要完整保留亞科（如柏科杉亞科）
2a. `python scripts/taiwanflora.py --fill`（可加 `--dry-run` 預覽）為尚無連結的植物補 `taiwanflora_url`：用名稱到「台灣植物資訊整合查詢系統」查，只在「中文名完全相同且唯一」時寫入該物種專屬頁網址；查無、多筆同名（如銀葉樹、梧桐）或網路失敗則留空，網站會退回「用名稱搜尋」連結。**只寫連結，絕不寫入或覆蓋 `scientific_name`**（站上只收台灣原生/歸化植物，約三成查無，使用者因此決定不自動填學名）。可重複執行，不覆蓋既有連結；用審核頁面可手動貼上正確的物種頁網址
2b. `python scripts/extract_photos.py` 自動從 PDF 擷取每種植物「資料卡頁左邊那張圖」作為主照片，存成 `photos/<編號>-<名稱>.jpg` 並填入 `photos`（已有照片的略過；`--force` 覆蓋）
3. 審核：`python scripts/review.py` 開啟本機審核頁面 http://127.0.0.1:8765 ——
   左：植物清單與進度；中：欄位表單（有疑似 OCR 錯誤會標黃）、照片管理（可拖曳上傳／移除）、原文編輯、「已審核」勾選；右：對照原 PDF 頁面。儲存直接寫回 `plants/*.md`
4. `python scripts/build_all.py`（預覽，含未審核）；正式上線用 `--published-only`（嚴格檢查、只輸出已審核）
5. 名牌：`python scripts/make_labels.py` 產生預設 40×18（`labels/labels.pdf`，每頁 75 張）；`--size 寬x高` 改尺寸（存成 `labels-寬x高.pdf`）；`--test-sizes` 產生 `labels/test-sizes.pdf` 尺寸測試頁（同頁多種尺寸，印出用手機實掃）
6. 部署：`git add .` → `git commit` → `git push`，Actions 自動部署到 GitHub Pages（約 1–2 分鐘）。列印 `labels/labels.pdf`（列印選「實際大小 100%」）
   - 部署失敗時到 repo 的 Actions 看紅叉那步；若 `deploy-pages` 報「Fetching artifact metadata failed」是 GitHub 暫時性錯誤，按 Re-run all jobs 即可
   - 換圖後線上仍是舊圖：先確認 Actions 部署成功，再考慮瀏覽器快取（圖片快取 10 分鐘）；可用 curl 比對線上檔案 md5

## 規則
- 不要自行修改既有植物的 `id`、檔名編號；刪除植物也不要重用編號（已作廢編號記在 `plants/retired_ids.txt`，`draft_plants.py` 會避開；目前 42、43、45、66 為重複草稿已刪除）
- 不要把 `reviewed` 改為 `true`，除非使用者明確說該植物已審核（審核頁面的勾選由使用者自己操作）
- 新增課程 PDF 後，`extract_photos.py` 只會處理尚無照片的植物，不會動使用者已換過的照片
- 不要擅自 `git push`、部署或更改 `config.json` 的 `base_url`（會讓已印出的 QR 失效）；本機 commit 要先經使用者同意
- 學名：使用者決定整個系統都不要學名。審核頁面沒有學名欄位、`check.py` 不警告、網站（副標題與搜尋）和名牌都不輸出，也不自動查詢填入；`plants/*.md` 的 `scientific_name` 欄位保留不刪（目前只有 002 毛柿是使用者手填），不要再把學名加回任何輸出。改以 `taiwanflora_url` 外部查詢連結取代：植物頁的資料卡最後一列是「查詢學名」連結（有專屬頁就直連「台灣植物資訊整合查詢系統 ↗」，否則退回「（名稱搜尋）」），審核頁面可編輯該連結（只接受 https://tai2.ntu.edu.tw/ 開頭）並有「用名稱搜尋」快速連結
- 投影片頁尾：每頁底部有「台北市內湖社區大學我是綠手指種子盆栽DIY」＋頁碼，是 PDF 文字層裡**黑字壓黑底的隱形文字**（肉眼看不見，但會被抽出）。`pdf2md.py` 本來就是「文字層優先、抽不到中文才 OCR」（約 24–47% 的頁面有文字層）。頁尾規則集中在 `build_site.FOOTER_RE` / `strip_footer()`（`plantlib` 轉用；定義放 build_site 是為了避免循環匯入），草擬（`draft_plants.render`）與網站輸出都會去除；`plants/*.md` 原文已清除，不要再把頁尾加回去。`knowledge/*.md` 是原始轉換結果，保持原樣不改
- 已知 OCR 問題：科別偶爾缺漏；「發芽難易度」是學習階段等級（研究所/博士班/大學/學士班/大班/中學/中班/小學/幼幼班），照原文保留，不是 OCR 錯誤；有些資料卡難易度本來就空白（如黃荊、海埔姜）。`check.py` 會警告
- 同一植物在不同週重複出現時只保留編號較小的（已刪 042/043/045/066）；名牌 PDF 驗證 QR 請用 400 dpi 解碼（300 dpi 會漏掃）
- 若 `labels/labels.pdf` 被開啟中無法覆寫，腳本會改存 `labels-HHMMSS.pdf`
- 名牌尺寸：預設 40×18。QR 圖案固定約 13.5 mm（每格 0.41 mm），使用者實測 40×25 可掃；縮小的是上下空白，不是 QR。高度 < 23 mm 時不印 No.xxx（編號仍在 QR 網址內）；別名與科別維持上下兩行（使用者要求，不要併成一行）。不要為了縮小名牌而縮小 QR
- 名牌文字置中要以「墨水實際範圍」計算（此中文字型：基線上 0.83、基線下 0.05 倍字級），且公式必須與 `draw_label` 的繪圖迴圈位移一致，不可用字型的 ascender/descender
- 驗證名牌 QR 請用 600 dpi 以上解碼（pyzbar 在 300–500 dpi 常漏掃，非 QR 問題）；驗證張數要用實際名牌數，不要寫死分母
- 植物頁區塊順序：資料卡（含最後一列查詢連結）→ 重點提醒 → 課程資料原文（最後）→ 頁尾編號。原文區標題是「課程資料原文」；其中含「重點提醒」字樣的整頁（OCR 有時把標題排在頁尾，所以以整頁判斷；福木有 1/2/3 三頁會合併）會被抽出，在原文上方另成可展開收合的「重點提醒」區塊（預設收合），並過濾頁首/頁尾雜訊。此拆分只發生在 `build_site.py` 輸出時，`plants/*.md` 原文保持完整
