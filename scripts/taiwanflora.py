"""產生「台灣植物資訊整合查詢系統」（https://tai2.ntu.edu.tw）的查詢連結，供使用者到外部查找學名。

使用者決定：不自動填學名（站上只收台灣原生/歸化植物，約三成查無），只提供連結。
本模組只寫入 `taiwanflora_url`；不會寫入或覆蓋 `scientific_name`。

- 搜尋網址格式：/search/1/<名稱>（1=找植物），回傳 HTML，結果卡片含物種頁連結、拉丁學名、中文名。
- 挑選規則：只採用「中文名與查詢名完全相同」的結果（搜「檳榔」也會出檳榔青、山檳榔，不能取第一筆）。
  臺/台視為相同。找不到時改用別名再查一次。
- 有多筆同名（如銀葉樹、梧桐各有 2 個學名）或查無時不自動判定，回傳候選供人工挑選。
- 此站只收台灣原生與歸化植物，外來栽培種常查無，屬正常。
用法：
  python scripts/taiwanflora.py 毛柿            # 查單一名稱
  python scripts/taiwanflora.py --fill [--dry-run]   # 批次補 plants/*.md 的 taiwanflora_url（只補空白；不寫學名）
"""
import html, os, re, sys, time, urllib.parse, urllib.request

BASE = "https://tai2.ntu.edu.tw"
UA = {"User-Agent": "Mozilla/5.0"}


def search_url(name):
    """用名稱搜尋的網址（查無時也可作為退路連結）。"""
    return f"{BASE}/search/1/{urllib.parse.quote(name)}"


def species_url(path):
    """搜尋結果裡的物種頁路徑（含空格，如 /species/508 001 12 0）轉成可用網址。"""
    return BASE + urllib.parse.quote(path, safe="/")


def _norm(s):
    return s.replace("臺", "台").replace(" ", "").replace("\u3000", "")


def fetch(name, retries=4, timeout=60):
    """取得搜尋結果 HTML；失敗回傳 None（網路問題，不等於查無）。"""
    for i in range(retries):
        try:
            req = urllib.request.Request(search_url(name), headers=UA)
            return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "ignore")
        except Exception:
            time.sleep(2 * (i + 1))
    return None


def parse_results(h):
    """回傳 [{path, sci, zh, family}]，已排除標本頁與重複項。"""
    out, seen = [], set()
    for m in re.finditer(r'<a href="(/species/[^"]+)"[^>]*>(.*?)</a>', h, re.S):
        path, blk = m.group(1), m.group(2)
        if re.search(r"/\d{6}$", path) or path in seen:  # 標本頁、重複
            continue
        sp = re.search(r'data-label="種名"><span class="plant-result-value">(.*?)</span></span>', blk, re.S)
        if not sp:
            continue
        zh = re.search(r'plant-result-chname">(.*?)</span>', blk, re.S)
        fam = re.search(r'data-label="科名"><span class="plant-result-value">(.*?)</span>', blk, re.S)
        seen.add(path)
        out.append({
            "path": path,
            "sci": " ".join(html.unescape(x).strip() for x in re.findall(r"<em>(.*?)</em>", sp.group(1))),
            "zh": html.unescape(zh.group(1)).strip() if zh else "",
            "family": html.unescape(re.sub(r"<[^>]+>", "", fam.group(1))).strip() if fam else "",
        })
    return out


def lookup(names):
    """依序用 names（主名稱、別名…）查詢，取第一個有「中文名完全相同」結果的名稱。

    回傳 dict：status = ok（唯一）/ multi（多筆同名）/ none（查無）/ error（網路失敗）；
    candidates = 同名候選 [{sci, zh, family, url}]；queried = 命中的查詢名稱；search = 退路搜尋網址。"""
    names = [n for n in names if n]
    if not names:
        return {"status": "none", "candidates": [], "queried": "", "search": ""}
    for n in names:
        h = fetch(n)
        if h is None:
            return {"status": "error", "candidates": [], "queried": n, "search": search_url(names[0])}
        hits = [r for r in parse_results(h) if _norm(r["zh"]) == _norm(n)]
        if hits:
            cands = [{"sci": r["sci"], "zh": r["zh"], "family": r["family"], "url": species_url(r["path"])} for r in hits]
            return {"status": "ok" if len(cands) == 1 else "multi", "candidates": cands,
                    "queried": n, "search": search_url(names[0])}
    return {"status": "none", "candidates": [], "queried": names[-1], "search": search_url(names[0])}


def names_for(meta):
    """查詢用名稱：名牌主名稱（去掉括號別名）優先，其次括號內別名與 aliases。"""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import plantlib
    main, extra = plantlib.split_name(meta["name"])
    out = []
    for n in [main, extra] + list(meta.get("aliases", [])):
        n = n.strip()
        if n and n not in out:
            out.append(n)
    return out


def link_for(meta):
    """決定要放進資料檔的連結：唯一命中 → 物種專屬頁；其餘（查無/多筆同名/網路失敗）→ 空字串，
    網站與審核頁面會退回「用名稱搜尋」連結（search_url），所以不會是死連結。"""
    r = lookup(names_for(meta))
    if r["status"] == "ok":
        return r["candidates"][0]["url"], r
    return "", r


def fill(dry=False):
    """批次補連結：只補還沒有 taiwanflora_url 的植物；不寫學名、不覆蓋既有連結。"""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import plantlib
    from concurrent.futures import ThreadPoolExecutor
    todo = [(p, m, b) for p, m, b in plantlib.load_all() if not m.get("taiwanflora_url")]
    with ThreadPoolExecutor(5) as ex:
        res = list(ex.map(lambda t: link_for(t[1]), todo))
    stat = {"ok": 0, "multi": 0, "none": 0, "error": 0}
    for (p, m, b), (url, r) in zip(todo, res):
        stat[r["status"]] += 1
        print(f"{m['id']} {m['name']}: {r['status']}" + (f"  {url}" if url else ""))
        if url and not dry:
            m["taiwanflora_url"] = url
            open(p, "w", encoding="utf-8").write(plantlib.dump(m, b))
    print(f"{'（預覽）' if dry else ''}唯一命中 {stat['ok']}｜多筆同名 {stat['multi']}｜查無 {stat['none']}｜網路失敗 {stat['error']}"
          "（後三者不寫連結，網站會退回名稱搜尋）")


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--fill" in args:
        fill("--dry-run" in args)
    elif args:
        r = lookup([a for a in args if not a.startswith("--")])
        print(r["status"], "｜命中查詢名稱：", r["queried"])
        for c in r["candidates"]:
            print("  ", c["sci"], c["zh"], c["url"])
        print("退路搜尋網址：", r["search"])
    else:
        print(__doc__)
