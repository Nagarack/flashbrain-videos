"""Download one freely licensed picture per Wikipedia article listed in extras.json.

Only public domain, CC0 and CC BY (no share-alike, no non-commercial) files from Wikimedia Commons are kept.
Order of preference: the article's lead image, then Commons search results for the title.
Writes gen/images/<key>.jpg (1280 px wide max) and gen/images/credits.json, plus gen/images/sheet.jpg (contact sheet).
"""
import json, os, re, sys, time, urllib.parse, urllib.request
import cv2, numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "images"); os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "FlashBrainVideos/1.0 (https://github.com/Nagarack/flashbrain-videos; educational shorts)"}
OK = re.compile(r"^(public domain|pd|cc0|cc by \d(\.\d)?|cc-by-\d(\.\d)?|no restrictions)", re.I)
BAD = re.compile(r"(sa|nc|nd)\b|share", re.I)


def get(url, params):
    u = url + "?" + urllib.parse.urlencode(dict(params, format="json", formatversion=2))
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r:
                return json.load(r)
        except Exception as e:
            time.sleep(2 + attempt * 3)
    return {}


def info(fname):
    d = get("https://commons.wikimedia.org/w/api.php", dict(action="query", titles="File:" + fname, prop="imageinfo",
                                                            iiprop="url|extmetadata|size|mime", iiurlwidth=1280))
    pages = d.get("query", {}).get("pages", [])
    if not pages or "imageinfo" not in pages[0]: return None
    ii = pages[0]["imageinfo"][0]; md = ii.get("extmetadata", {})
    lic = re.sub("<[^>]+>", "", md.get("LicenseShortName", {}).get("value", "")).strip()
    if not OK.match(lic) or BAD.search(lic.replace("CC BY", "").replace("cc by", "")): return None
    if ii.get("mime") not in ("image/jpeg", "image/png") or ii.get("width", 0) < 600: return None
    artist = re.sub("<[^>]+>", "", md.get("Artist", {}).get("value", "")).strip() or "Unknown"
    return dict(file=fname, license=lic, artist=artist[:120], page=ii.get("descriptionurl"), thumb=ii.get("thumburl") or ii.get("url"))


def find(title):
    d = get("https://en.wikipedia.org/w/api.php", dict(action="query", titles=title, prop="pageimages", piprop="name", redirects=1))
    pages = d.get("query", {}).get("pages", [])
    cands = []
    if pages and pages[0].get("pageimage"): cands.append(pages[0]["pageimage"])
    s = get("https://commons.wikimedia.org/w/api.php", dict(action="query", list="search", srsearch=title + " filetype:bitmap",
                                                         srnamespace=6, srlimit=12))
    cands += [r["title"].split(":", 1)[1] for r in s.get("query", {}).get("search", [])]
    for c in cands:
        i = info(c)
        if i: return i
    return None


def key(title): return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def main():
    ex = json.load(open(os.path.join(HERE, "extras.json")))
    titles = sorted({t for k in ex for v in ex[k] for t in v["wiki"] if t})
    cp = os.path.join(OUT, "credits.json")
    credits = json.load(open(cp)) if os.path.exists(cp) else {}
    for t in titles:
        k = key(t); path = os.path.join(OUT, k + ".jpg")
        if t in credits and (credits[t] is None or os.path.exists(path)): continue
        i = find(t)
        if not i:
            print("no free image:", t); credits[t] = None; continue
        try:
            with urllib.request.urlopen(urllib.request.Request(i["thumb"], headers=UA), timeout=60) as r: data = r.read()
            im = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            if im.shape[1] > 1280: im = cv2.resize(im, (1280, int(im.shape[0] * 1280 / im.shape[1])), interpolation=cv2.INTER_AREA)
            cv2.imwrite(path, im, [cv2.IMWRITE_JPEG_QUALITY, 88])
            credits[t] = dict(i, key=k); print("ok", t, "->", i["file"], i["license"])
        except Exception as e:
            print("download failed:", t, e); credits[t] = None
        time.sleep(0.5)
    json.dump(credits, open(cp, "w"), ensure_ascii=False, indent=1)
    # contact sheet with titles, for a quick visual check
    tiles = []
    for t in titles:
        p = os.path.join(OUT, key(t) + ".jpg")
        tile = np.zeros((200, 300, 3), np.uint8)
        if credits.get(t) and os.path.exists(p):
            im = cv2.imread(p); h, w = im.shape[:2]; s = max(300 / w, 170 / h)
            im = cv2.resize(im, (int(w * s) + 1, int(h * s) + 1)); y0 = (im.shape[0] - 170) // 2; x0 = (im.shape[1] - 300) // 2
            tile[:170] = im[y0:y0 + 170, x0:x0 + 300]
        cv2.putText(tile, t[:34], (4, 192), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append(tile)
    while len(tiles) % 8: tiles.append(np.zeros((200, 300, 3), np.uint8))
    rows = [np.hstack(tiles[i:i + 8]) for i in range(0, len(tiles), 8)]
    for n in range(0, len(rows), 8):
        cv2.imwrite(os.path.join(OUT, f"sheet{n // 8}.jpg"), np.vstack(rows[n:n + 8]), [cv2.IMWRITE_JPEG_QUALITY, 70])
    print(sum(1 for t in titles if credits.get(t)), "/", len(titles), "titles have a free image")


if __name__ == "__main__":
    main()
