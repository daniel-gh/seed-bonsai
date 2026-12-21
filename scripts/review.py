"""本機審核頁面：瀏覽器編輯 plants/*.md、對照 PDF 原頁、更換照片、標記已審核。

用法：python scripts/review.py [--port 8765]   然後開啟 http://127.0.0.1:8765
只綁定 127.0.0.1（僅本機可連），不會對外公開。按 Ctrl+C 結束。
"""
import io, json, os, re, sys, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pymupdf
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plantlib  # noqa: E402

ROOT = plantlib.ROOT
PORT = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8765
EDIT_FIELDS = ["name", "family", "collect_month", "ripe_color",
               "germination", "storable", "planting", "difficulty", "taiwanflora_url"]
TAIWANFLORA = "https://tai2.ntu.edu.tw/"  # 外部查詢連結只接受此網站
_docs = {}


def pdf_doc(stem):
    if stem not in _docs:
        _docs[stem] = pymupdf.open(os.path.join(ROOT, "class-materials", stem + ".pdf"))
    return _docs[stem]


def summary(p, m):
    return {"id": m["id"], "name": m["name"], "family": m.get("family", ""),
            "reviewed": bool(m.get("reviewed")), "warn": len(plantlib.field_warnings(m)),
            "photo": (m.get("photos") or [""])[0]}


def detail(pid):
    r = plantlib.find(pid)
    if not r:
        return None
    p, m, body = r
    stem = os.path.splitext(m.get("source", ""))[0]
    total = 0
    try:
        total = len(pdf_doc(stem))
    except Exception:
        pass
    sp = [int(x) for x in m.get("source_pages", [1, 1])]
    return {"id": pid, "meta": m, "body": body, "warnings": plantlib.field_warnings(m),
            "pdf": {"stem": stem, "first": sp[0], "last": sp[-1], "total": total}}


def save(pid, data):
    r = plantlib.find(pid)
    if not r:
        raise KeyError(pid)
    p, m, body = r
    for k in EDIT_FIELDS:
        if k in data:
            m[k] = str(data[k]).strip()
    url = m.get("taiwanflora_url", "")
    if url and not url.startswith(TAIWANFLORA):
        raise ValueError("外部查詢連結必須是 https://tai2.ntu.edu.tw/ 開頭的網址（或留空）")
    if not m.get("name"):
        raise ValueError("名稱不能空白")
    if "aliases" in data:
        m["aliases"] = [a.strip() for a in re.split(r"[、,，]", data["aliases"]) if a.strip()]
    if "photos" in data:
        m["photos"] = [f for f in data["photos"] if re.fullmatch(r"[\w.\-（）()]+", f)
                       and os.path.exists(os.path.join(plantlib.PHOTOS_DIR, f))]
    m["reviewed"] = bool(data.get("reviewed"))
    nbody = data.get("body", body)
    open(p, "w", encoding="utf-8").write(plantlib.dump(m, nbody))  # 檔名編號固定，不因改名而變
    return detail(pid)


def add_photo(pid, raw):
    r = plantlib.find(pid)
    if not r:
        raise KeyError(pid)
    im = Image.open(io.BytesIO(raw))
    im = im.convert("RGB")
    im.thumbnail((1400, 1400))
    os.makedirs(plantlib.PHOTOS_DIR, exist_ok=True)
    n = 1
    while os.path.exists(os.path.join(plantlib.PHOTOS_DIR, plantlib.photo_filename(r[1], n))):
        n += 1
    fn = plantlib.photo_filename(r[1], n)
    im.save(os.path.join(plantlib.PHOTOS_DIR, fn), "JPEG", quality=85)
    return fn


PAGE = r"""<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>植物審核</title>
<style>
:root{--bg:#f4f6f2;--card:#fff;--text:#1f2a1f;--muted:#667;--accent:#2f6b3a;--line:#dde4d8;--warn:#fff1c7;--warnt:#7a5b00;--bad:#b3261e}
@media(prefers-color-scheme:dark){:root{--bg:#141a14;--card:#1d261d;--text:#e6ede4;--muted:#9bab98;--accent:#7fc08a;--line:#2e3a2e;--warn:#3a3213;--warnt:#f0d98a;--bad:#ff8a80}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:15px/1.6 system-ui,"Microsoft JhengHei",sans-serif}
#app{display:grid;grid-template-columns:260px minmax(340px,1fr) minmax(320px,1fr);height:100vh}
section{overflow:auto;padding:12px;border-right:1px solid var(--line)}
h2{font-size:1rem;margin:.2em 0 .6em;color:var(--accent)}
#filter{width:100%;padding:8px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--text);margin-bottom:8px}
.item{display:flex;gap:8px;align-items:center;padding:6px 8px;border-radius:8px;cursor:pointer;border:1px solid transparent}
.item:hover{background:var(--card)}.item.sel{background:var(--card);border-color:var(--accent)}
.item img{width:36px;height:36px;object-fit:cover;border-radius:6px;background:var(--line)}
.item small{color:var(--muted);display:block}.ok{color:var(--accent)}.todo{color:var(--warnt)}
label{display:block;margin:10px 0 2px;color:var(--muted);font-size:.85rem}
input[type=text],textarea{width:100%;padding:8px;border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--text);font:inherit}
input.warn,textarea.warn{background:var(--warn);border-color:var(--warnt)}
.hint{color:var(--warnt);font-size:.8rem;margin-top:2px}
.ext{margin:12px 0 4px;font-size:.88rem}.ext a{color:var(--accent)}
textarea{min-height:240px;font-size:.85rem}
.photos{display:flex;gap:8px;flex-wrap:wrap}.ph{position:relative}.ph img{height:110px;border-radius:8px;display:block}
.ph button{position:absolute;top:2px;right:2px;border:0;background:#000a;color:#fff;border-radius:50%;width:22px;height:22px;cursor:pointer}
button.pri{background:var(--accent);color:var(--bg);border:0;border-radius:8px;padding:10px 18px;font:inherit;cursor:pointer}
button.sec{background:var(--card);color:var(--text);border:1px solid var(--line);border-radius:8px;padding:6px 12px;cursor:pointer;font:inherit}
.bar{position:sticky;bottom:-12px;background:var(--bg);padding:10px 0;display:flex;gap:10px;align-items:center;border-top:1px solid var(--line);margin-top:14px}
#msg{color:var(--accent)}#msg.err{color:var(--bad)}
.pdfnav{display:flex;gap:8px;align-items:center;margin-bottom:8px;flex-wrap:wrap}
#pdfimg{width:100%;border:1px solid var(--line);border-radius:8px;background:#fff}
#drop{border:2px dashed var(--line);border-radius:8px;padding:10px;color:var(--muted);text-align:center;margin-top:8px}
#drop.over{border-color:var(--accent);background:var(--card)}
@media(max-width:1000px){#app{grid-template-columns:1fr;height:auto}section{border:0}}
</style></head><body><div id="app">
<section><h2>植物清單 <span id="count"></span></h2><input id="filter" placeholder="篩選名稱…" type="search"><div id="list"></div></section>
<section id="edit"><p style="color:var(--muted)">請從左側選擇一種植物。</p></section>
<section id="ref"></section></div>
<script>
const $=s=>document.querySelector(s);let plants=[],cur=null,dirty=false,pdfPage=1;
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function api(u,o){const r=await fetch(u,o);const j=await r.json();if(!r.ok)throw new Error(j.error||r.status);return j}
async function loadList(){plants=await api('/api/plants');renderList()}
function renderList(){const f=$('#filter').value.trim();const L=plants.filter(p=>!f||p.name.includes(f)||p.id.includes(f)||p.family.includes(f));
 const done=plants.filter(p=>p.reviewed).length;$('#count').textContent=`（已審核 ${done}/${plants.length}）`;
 $('#list').innerHTML=L.map(p=>`<div class="item ${cur&&cur.id===p.id?'sel':''}" data-id="${p.id}">
 ${p.photo?`<img src="/photos/${encodeURIComponent(p.photo)}">`:'<img>'}<div>${esc(p.id)} ${esc(p.name)}
 <small>${esc(p.family)} ・ ${p.reviewed?'<span class=ok>✓ 已審核</span>':'<span class=todo>待審核'+(p.warn?`（${p.warn} 項提醒）`:'')+'</span>'}</small></div></div>`).join('');
 document.querySelectorAll('.item').forEach(e=>e.onclick=()=>open(e.dataset.id))}
async function open(id){if(dirty&&!confirm('尚未儲存，確定離開？'))return;cur=await api('/api/plant/'+id);dirty=false;pdfPage=cur.pdf.first;renderEdit();renderRef();renderList()}
const F=[['name','名稱'],['aliases','別名（用、分隔）'],['family','科別'],['collect_month','採集月份'],['ripe_color','熟果顏色'],['germination','催芽方式'],['storable','種子可保存'],['planting','種植方式'],['difficulty','發芽難易度'],['taiwanflora_url','台灣植物資訊整合查詢系統連結（留空則網站改用名稱搜尋）']];
function mainName(n){return n.replace(/\s*[（(].*?[）)]\s*$/,'')}
function lookupLinks(m){const s='https://tai2.ntu.edu.tw/search/1/'+encodeURIComponent(mainName(m.name));
 const d=m.taiwanflora_url?`<a href="${esc(m.taiwanflora_url)}" target="_blank" rel="noopener noreferrer">🔗 開啟物種頁</a> ・ `:'';
 return `${d}<a href="${esc(s)}" target="_blank" rel="noopener noreferrer">🔍 用名稱搜尋（多筆同名時在這裡挑，再把物種頁網址貼到上方欄位）</a>`}
function renderEdit(){const m=cur.meta,w=cur.warnings;
 $('#edit').innerHTML=`<h2>${esc(m.id)} ${esc(m.name)}</h2>`+F.map(([k,l])=>{const v=k==='aliases'?(m.aliases||[]).join('、'):m[k]||'';
 return `<label>${l}</label><input type=text data-k="${k}" class="${w[k]?'warn':''}" value="${esc(v)}">${w[k]?`<div class=hint>⚠ ${esc(w[k])}</div>`:''}`}).join('')+
 `<div class="ext">${lookupLinks(m)}</div>
 <label>照片（第一張為主圖）</label><div class="photos" id="photos"></div>
 <div id="drop">拖曳圖片到這裡，或 <input type=file id="file" accept="image/*" multiple></div>
 <label>課程原文（可修正 OCR 錯字）</label><textarea id="body">${esc(cur.body)}</textarea>
 <div class="bar"><label style="margin:0;display:flex;gap:6px;align-items:center;color:var(--text)"><input type=checkbox id="rev" ${m.reviewed?'checked':''}> 已審核</label>
 <button class="pri" id="save">儲存</button><span id="msg"></span></div>`;
 renderPhotos();document.querySelectorAll('#edit input[type=text],#body,#rev').forEach(e=>e.oninput=()=>{dirty=true;$('#msg').textContent=''});
 $('#save').onclick=doSave;$('#file').onchange=e=>upload(e.target.files);
 const d=$('#drop');d.ondragover=e=>{e.preventDefault();d.classList.add('over')};d.ondragleave=()=>d.classList.remove('over');
 d.ondrop=e=>{e.preventDefault();d.classList.remove('over');upload(e.dataTransfer.files)}}
function renderPhotos(){$('#photos').innerHTML=(cur.meta.photos||[]).map((f,i)=>`<div class=ph><img src="/photos/${encodeURIComponent(f)}?t=${Date.now()}"><button data-i="${i}" title="移除">×</button></div>`).join('')||'<span style="color:var(--muted)">尚無照片</span>';
 document.querySelectorAll('.ph button').forEach(b=>b.onclick=()=>{cur.meta.photos.splice(+b.dataset.i,1);dirty=true;renderPhotos()})}
async function upload(files){for(const f of files){try{const r=await api('/api/plant/'+cur.id+'/photo',{method:'POST',body:f});cur.meta.photos=[...(cur.meta.photos||[]),r.file];dirty=true;renderPhotos()}catch(e){msg(e.message,1)}}}
function msg(t,err){const m=$('#msg');m.textContent=t;m.className=err?'err':''}
async function doSave(){const data={photos:cur.meta.photos||[],body:$('#body').value,reviewed:$('#rev').checked};
 document.querySelectorAll('#edit input[data-k]').forEach(e=>data[e.dataset.k]=e.value);
 try{cur=await api('/api/plant/'+cur.id,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});dirty=false;renderEdit();msg('已儲存 ✓');await loadList()}catch(e){msg(e.message,1)}}
function renderRef(){const p=cur.pdf;
 $('#ref').innerHTML=`<h2>對照原 PDF</h2><div style="color:var(--muted);font-size:.85rem">${esc(p.stem)}<br>此植物約在第 ${p.first}–${p.last} 頁（共 ${p.total} 頁）</div>
 <div class="pdfnav"><button class=sec id="pp">‹</button><input type=text id="pn" size=4 value="${pdfPage}"> / ${p.total}<button class=sec id="np">›</button><button class=sec id="g1">跳到資料卡頁</button></div>
 <img id="pdfimg">`;
 const go=n=>{pdfPage=Math.max(1,Math.min(p.total,+n||1));$('#pn').value=pdfPage;$('#pdfimg').src=`/api/pdfpage/${cur.id}/${pdfPage}`};
 $('#pp').onclick=()=>go(pdfPage-1);$('#np').onclick=()=>go(pdfPage+1);$('#g1').onclick=()=>go(p.first);$('#pn').onchange=e=>go(e.target.value);go(pdfPage)}
$('#filter').oninput=renderList;window.onbeforeunload=e=>dirty?'':undefined;loadList();
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False)
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text") or ctype == "application/json" else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def local_only(self):
        # 防止網頁從其他網站對本機服務發請求（DNS rebinding / CSRF）
        host = self.headers.get("Host", "").split(":")[0]
        origin = self.headers.get("Origin")
        if host not in ("127.0.0.1", "localhost"):
            return False
        if origin and urllib.parse.urlparse(origin).hostname not in ("127.0.0.1", "localhost"):
            return False
        return True

    def route(self, method):
        if not self.local_only():
            return self.send(403, {"error": "forbidden"})
        path = urllib.parse.unquote(urllib.parse.urlparse(self.path).path)
        try:
            if method == "GET":
                if path == "/":
                    return self.send(200, PAGE, "text/html")
                if path == "/api/plants":
                    return self.send(200, [summary(p, m) for p, m, _ in plantlib.load_all()])
                if m := re.fullmatch(r"/api/plant/(\d{3})", path):
                    d = detail(m.group(1))
                    return self.send(200, d) if d else self.send(404, {"error": "not found"})
                if m := re.fullmatch(r"/photos/([\w.\-（）()]+)", path):
                    fp = os.path.join(plantlib.PHOTOS_DIR, m.group(1))
                    if not os.path.isfile(fp):
                        return self.send(404, {"error": "not found"})
                    return self.send(200, open(fp, "rb").read(), "image/jpeg")
                if m := re.fullmatch(r"/api/pdfpage/(\d{3})/(\d+)", path):
                    d = detail(m.group(1))
                    n = int(m.group(2))
                    if not d or not (1 <= n <= d["pdf"]["total"]):
                        return self.send(404, {"error": "not found"})
                    pix = pdf_doc(d["pdf"]["stem"])[n - 1].get_pixmap(dpi=90)
                    return self.send(200, pix.tobytes("png"), "image/png")
            if method == "POST":
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(length)
                if m := re.fullmatch(r"/api/plant/(\d{3})", path):
                    return self.send(200, save(m.group(1), json.loads(raw)))
                if m := re.fullmatch(r"/api/plant/(\d{3})/photo", path):
                    return self.send(200, {"file": add_photo(m.group(1), raw)})
            self.send(404, {"error": "not found"})
        except KeyError:
            self.send(404, {"error": "not found"})
        except Exception as ex:
            self.send(400, {"error": str(ex)})

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"審核頁面：http://127.0.0.1:{PORT}  （Ctrl+C 結束）")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
