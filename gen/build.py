"""Plan, render and queue the voiced video batch.

  python gen/build.py render LANG      -> renders every video of LANG into videos2/LANG/ and writes videos2/LANG/manifest.json
  python gen/build.py queue            -> builds queue.json from both manifests (old queue kept in queue_old.json)
"""
import html, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
F = json.load(open(os.path.join(HERE, "formats.json")))
ACCOUNT = {"fr": "178788", "en": "178769"}
CHANNEL = {"fr": "Flash Brain France (FR)", "en": "Flash Brain Eng (EN)"}
TIME = {"fr": "18:30", "en": "20:00"}
# publication order for each channel: lists, true-or-false and stories interleaved, compilation 4th
ORDER_DARK = [(k, i) for i in range(10) for k in ("creepy", "mystery")]
ORDER_DCOMP = [("ccompil", 0), ("mcompil", 0)]
ORDER_SPORT = [(k, i) for i in range(10) for k in ("foot", "gaming")]
ORDER_SCOMP = [("fcompil", 0), ("gcompil", 0)]
ORDER_NEW = [("gaming", 10), ("creepy", 10), ("mystery", 10), ("story", 5), ("creepy", 11), ("list", 10)]
BATCH = os.environ.get("BATCH", "main")
ORDER = [("list", 0), ("vf", 0), ("story", 0), ("compil", 0), ("list", 1), ("vf", 1), ("list", 2), ("story", 1), ("list", 3), ("vf", 2),
         ("list", 4), ("story", 2), ("list", 5), ("vf", 3), ("list", 6), ("story", 3), ("list", 7), ("vf", 4), ("list", 8), ("story", 4), ("list", 9)]


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from names import nice


EXTRAS = json.load(open(os.path.join(HERE, "extras.json")))


def sources_block(lang, groups):
    """'Sources' + photo credits for the Wikipedia articles / Commons images used by a video."""
    cp = os.path.join(HERE, "images", "credits.json")
    credits = json.load(open(cp)) if os.path.exists(cp) else {}
    titles = []
    for kind, idx in groups:
        wl = (json.load(open(os.path.join(HERE, f"parody_{lang}.json")))[idx].get("src", []) if kind == "parody" else EXTRAS[kind][idx]["wiki"])
        for t in wl:
            if t and t not in titles: titles.append(t)
    fr = lang == "fr"
    out = ("\n\nSources et pour aller plus loin (Wikipédia, en anglais) : " if fr else "\n\nSources and further reading (Wikipedia): ") + ", ".join(titles[:12])
    cr = [] if any(k == "parody" for k, _ in groups) else [credits[t] for t in titles if credits.get(t)]
    if cr:
        out += ("\nPhotos (Wikimedia Commons) : " if fr else "\nPhotos (Wikimedia Commons): ") + "; ".join(html.unescape(f"{c['artist']} ({c['license']})") for c in cr[:12])
    return out + ("\n\nFlash Brain : un fait, un flash ! ⚡" if fr else "\n\nFlash Brain: one fact, one flash! ⚡")


def meta(lang, kind, idx):
    lists = json.load(open(os.path.join(HERE, f"lists_{lang}.json")))
    fr = lang == "fr"
    tags_base = ["faits surprenants", "le savais-tu", "culture générale"] if fr else ["fun facts", "did you know", "facts"]
    tail = ("\n\nVoix off : voix de synthèse.\n#lesavaistu #culturegenerale #faitsurprenant" if fr
            else "\n\nVoice-over: synthetic voice.\n#didyouknow #funfacts #facts")
    if kind == "list":
        s = lists[idx]; th = s["theme"].replace(" (2)", "").lower()
        title = (f"8 faits {th} que 99 % des gens ignorent" + (" (partie 2)" if "(2)" in s["theme"] else "") if fr
                 else f"8 facts {th} 99% of people don't know" + (" (part 2)" if "(2)" in s["theme"] else ""))
        desc = ("Lequel t'a le plus surpris ? Dis-le en commentaire 👇\nAbonne-toi pour un nouveau fait surprenant chaque jour !" if fr
                else "Which one surprised you most? Tell me in the comments 👇\nSubscribe for a new mind-blowing fact every day!")
        tags = tags_base + [th.replace("sur ", "").replace("de ", "").replace("about ", "")]
    elif kind == "parody":
        P = json.load(open(os.path.join(HERE, f"parody_{lang}.json")))[idx]
        title = P["title"]
        desc = (P["q"] + " Dis-le en commentaire 👇\nDes faits 100 % vrais, racontés avec humour par Flashy." if fr
                else P["q"] + " Tell me in the comments 👇\nReal facts, told with humor by Flashy.")
        tags = tags_base + (["humour", "parodie", "histoire drôle", "fun facts"] if fr else ["funny", "comedy", "funny facts", "history"])
    elif kind == "vf":
        v = F["vf"][lang][idx]; th = v["theme"].replace(" (2)", "").lower()
        p2 = (" (partie 2)" if fr else " (part 2)") if "(2)" in v["theme"] else ""
        title = f"Vrai ou faux : {th}{p2} 🤔 Tu fais combien ?" if fr else f"True or false: {th}{p2} 🤔 How many can you get?"
        nq = len(v["items"])
        desc = (f"{nq} idées reçues et vérités surprenantes. Dis-moi ton score en commentaire 👇" if fr
                else f"{nq} myths and surprising truths. Tell me your score in the comments 👇")
        tags = tags_base + (["vrai ou faux", "idées reçues", "quiz"] if fr else ["true or false", "myths", "quiz"])
    elif kind in ("foot", "gaming"):
        D = json.load(open(os.path.join(HERE, f"sport_{lang}.json")))
        s = D[kind][idx]; th = s["theme"].lower(); emo = "⚽" if kind == "foot" else "🎮"
        title = f"8 faits {th} que même les fans ne connaissent pas {emo}" if fr else f"8 facts {th} even fans don't know {emo}"
        desc = ("Tu en connaissais combien ? Dis-le en commentaire 👇\nAbonne-toi pour un nouveau fait chaque jour !" if fr
                else "How many did you know? Tell me in the comments 👇\nSubscribe for a new fact every day!")
        tags = tags_base + ((["football", "foot", "anecdotes foot"] if fr else ["football", "soccer", "football facts"]) if kind == "foot"
                            else (["jeux vidéo", "gaming", "anecdotes jeux vidéo"] if fr else ["gaming", "video games", "gaming facts"]))
    elif kind in ("fcompil", "gcompil"):
        kk = "foot" if kind == "fcompil" else "gaming"
        D = json.load(open(os.path.join(HERE, f"sport_{lang}.json")))
        durs = json.load(open(os.path.join(ROOT, "videos4", lang, f"{21 if kind == 'fcompil' else 22}-{kind}0.mp4.durs.json")))
        ch = ["0:00 Introduction" if fr else "0:00 Intro"]
        for ci, s in enumerate(D[kk][:10]):
            t = sum(durs[:1 + 9 * ci])
            ch.append(f"{int(t // 60)}:{int(t % 60):02d} " + (("Faits " if fr else "Facts ") + s["theme"].lower()))
        word = "foot" if kk == "foot" else "gaming"; emo = "⚽" if kk == "foot" else "🎮"
        title = f"80 faits {word} incroyables que même les fans ignorent {emo}" if fr else f"80 Incredible {word.capitalize()} Facts Even Fans Don't Know {emo}"
        intro = (f"80 faits {word} vérifiés, records et anecdotes : lequel t'a le plus surpris ? Dis-le en commentaire !" if fr
                 else f"80 verified {word} facts, records and stories: which one surprised you most? Tell me in the comments!")
        tags = tags_base + ([word, "compilation"] if fr else [word, "compilation", "facts"])
        src = sources_block(lang, [(kk, i) for i in range(10)])
        return dict(title=title, description=intro + ("\n\nChapitres :\n" if fr else "\n\nChapters:\n") + "\n".join(ch) + src + tail, tags=tags)
    elif kind == "creepy":
        D = json.load(open(os.path.join(HERE, f"dark_{lang}.json")))
        s = D["creepy"][idx]; th = s["theme"].lower()
        title = f"8 faits flippants {th} 😱" if fr else f"8 creepy facts {th} 😱"
        desc = ("Lequel t'a le plus fait flipper ? Dis-le en commentaire 👇\nAbonne-toi pour d'autres faits flippants !" if fr
                else "Which one creeped you out the most? Tell me in the comments 👇\nSubscribe for more creepy facts!")
        tags = tags_base + (["faits flippants", "frissons", "flippant"] if fr else ["creepy facts", "scary facts", "creepy"])
    elif kind == "mystery":
        D = json.load(open(os.path.join(HERE, f"dark_{lang}.json")))
        v = D["mystery"][idx]; title = (f"Mystère n°{idx + 1} : " if fr else f"Mystery #{idx + 1}: ") + nice(v["title"]) + " 🔍"
        desc = ("Un mystère jamais résolu, raconté en une minute. Et toi, tu as une théorie ? 👇" if fr
                else "An unsolved mystery, told in one minute. What's your theory? 👇")
        tags = tags_base + (["mystère", "mystère non résolu", "histoire vraie"] if fr else ["mystery", "unsolved mystery", "true story"])
    elif kind == "story":
        v = F["story"][lang][idx]
        title = (f"Histoire vraie n°{idx + 1} : " if fr else f"True story #{idx + 1}: ") + nice(v["title"])
        desc = ("Une histoire vraie incroyable, racontée en une minute. Tu la connaissais ? 👇" if fr
                else "An incredible true story, told in one minute. Did you know it? 👇")
        tags = tags_base + (["histoire vraie", "histoire"] if fr else ["true story", "history"])
    elif kind in ("ccompil", "mcompil"):
        D = json.load(open(os.path.join(HERE, f"dark_{lang}.json")))
        durs = json.load(open(os.path.join(ROOT, "videos3", lang, f"{21 if kind == 'ccompil' else 22}-{kind}0.mp4.durs.json")))
        ch = ["0:00 Introduction" if fr else "0:00 Intro"]
        for ci, s in enumerate(D["creepy" if kind == "ccompil" else "mystery"][:10]):
            t = sum(durs[:1 + 9 * ci])
            name = (("Faits flippants " if fr else "Creepy facts ") + s["theme"].lower()) if kind == "ccompil" else nice(s["title"])
            ch.append(f"{int(t // 60)}:{int(t % 60):02d} {name}")
        if kind == "ccompil":
            title = "80 faits flippants qui vont te donner des frissons 😱" if fr else "80 Creepy Facts That Will Give You Chills 😱"
            intro = ("80 faits réels et flippants : abysses, parasites, espace, lieux interdits, sommeil, médecine d'autrefois... Lequel t'a le plus fait flipper ? Dis-le en commentaire !"
                     if fr else "80 real and creepy facts: the deep ocean, parasites, space, forbidden places, sleep, old medicine... Which one creeped you out the most? Tell me in the comments!")
            tags = tags_base + (["faits flippants", "frissons", "compilation"] if fr else ["creepy facts", "scary facts", "compilation"])
        else:
            title = "10 mystères que personne n'a jamais résolus 🔍" if fr else "10 Mysteries No One Has Ever Solved 🔍"
            intro = ("Col Diatlov, Mary Celeste, signal Wow!, manuscrit de Voynich, D.B. Cooper... 10 mystères réels toujours sans réponse. Et toi, tu as une théorie ?"
                     if fr else "Dyatlov Pass, the Mary Celeste, the Wow! signal, the Voynich manuscript, D.B. Cooper... 10 real mysteries still unanswered. What's your theory?")
            tags = tags_base + (["mystère", "mystères non résolus", "compilation"] if fr else ["mystery", "unsolved mysteries", "compilation"])
        src = sources_block(lang, [("creepy" if kind == "ccompil" else "mystery", i) for i in range(10)])
        return dict(title=title, description=intro + ("\n\nChapitres :\n" if fr else "\n\nChapters:\n") + "\n".join(ch) + src + tail, tags=tags)
    else:
        lists_desc = open(os.path.join(HERE, f"compil_{lang}.txt")).read().strip()
        durs = json.load(open(os.path.join(ROOT, "videos2", lang, f"04-compil0.mp4.durs.json")))
        ch = ["0:00 Intro" if not fr else "0:00 Introduction"]
        for ci, s in enumerate(lists[:10]):
            t = sum(durs[:1 + 9 * ci]); th = s["theme"].replace(" (2)", " (bis)" if fr else " (part 2)").lower()
            ch.append(f"{int(t // 60)}:{int(t % 60):02d} {th[:1].upper() + th[1:]}")
        lists_desc += ("\n\nChapitres :\n" if fr else "\n\nChapters:\n") + "\n".join(ch)
        return dict(title="80 faits surprenants que 99 % des gens ignorent" if fr else "80 Surprising Facts 99% of People Don't Know",
                    description=lists_desc + sources_block(lang, [("list", i) for i in range(10)]) + tail, tags=tags_base + ["compilation"])
    if kind not in ("compil", "ccompil", "mcompil", "fcompil", "gcompil"):
        title = (title + " #shorts")[:100]
    return dict(title=title, description=desc + sources_block(lang, [(kind, idx)]) + tail, tags=tags)


def render(lang):
    base_dir = {"dark": "videos3", "dcomp": "videos3", "sport": "videos4", "scomp": "videos4", "new": "videos5"}.get(BATCH, "videos2")
    out = os.path.join(ROOT, base_dir, lang); os.makedirs(out, exist_ok=True)
    jobs = []
    order_ = {"dark": ORDER_DARK, "dcomp": ORDER_DCOMP, "sport": ORDER_SPORT, "scomp": ORDER_SCOMP, "new": ORDER_NEW}.get(BATCH, ORDER)
    for n, (kind, idx) in enumerate(order_, start=20 if BATCH in ("dcomp", "scomp") else 0):
        voice = "male" if n % 2 == 0 else "female"
        name = f"{n + 1:02d}-{kind}{idx}.mp4"
        jobs.append((n, kind, idx, voice, os.path.join(out, name)))

    def run(j):
        n, kind, idx, voice, path = j
        r = subprocess.run([sys.executable, os.path.join(HERE, "render.py"), lang, kind, str(idx), voice, path], capture_output=True, text=True)
        print(r.stdout[-400:], r.stderr[-2000:], flush=True)
        return j, r.returncode

    if os.environ.get("SHARD"):
        k, n = map(int, os.environ["SHARD"].split("/"))
        order = [j for j in jobs if j[1] == "compil"] + [j for j in jobs if j[1] != "compil"]
        if BATCH in ("dark", "dcomp", "sport", "scomp", "new"):
            shards = [order[i::n] for i in range(n)]
        else:
            shards = [[order[0]]] + [[] for _ in range(n - 1)]
            for i, j in enumerate(order[1:]): shards[1 + i % (n - 1)].append(j)
        jobs = shards[k]
    if os.environ.get("LIMIT"):
        keep = int(os.environ["LIMIT"]); jobs = [j for j in jobs if j[0] in (0, 1, 2)][:keep]
    results = list(ThreadPoolExecutor(int(os.environ.get("JOBS", "2"))).map(run, sorted(jobs, key=lambda j: j[1] != "compil")))
    manifest = []
    for (n, kind, idx, voice, path), rc in sorted(results):
        if rc != 0 or not os.path.exists(path):
            raise SystemExit(f"render failed: {lang} {kind} {idx}")
        subprocess.run(["rm", "-rf", path + ".parts"])
        manifest.append(dict(order=n, kind=kind, idx=idx, voice=voice, file=os.path.relpath(path, ROOT),
                             **(meta(lang, kind, idx) if not os.environ.get("LIMIT") else {})))
    if not os.environ.get("LIMIT"):
        name = "manifest.json" if not os.environ.get("SHARD") else f"manifest_{'c' if BATCH in ('dcomp', 'scomp') else ''}part{os.environ['SHARD'].split('/')[0]}.json"
        json.dump(manifest, open(os.path.join(out, name), "w"), ensure_ascii=False, indent=1)


def queue():
    old = os.path.join(ROOT, "queue.json")
    if os.path.exists(old):
        os.replace(old, os.path.join(ROOT, "queue_old.json"))
    for lang in ("fr", "en"):
        d = os.path.join(ROOT, "videos2", lang); parts = sorted(f for f in os.listdir(d) if f.startswith("manifest_part"))
        if parts:
            merged = sorted(sum((json.load(open(os.path.join(d, f))) for f in parts), []), key=lambda m: m["order"])
            json.dump(merged, open(os.path.join(d, "manifest.json"), "w"), ensure_ascii=False, indent=1)
            for f in parts: os.remove(os.path.join(d, f))
    items = []
    mans = {lang: {e["order"]: e for e in json.load(open(os.path.join(ROOT, "videos2", lang, "manifest.json")))} for lang in ("fr", "en")}
    for n in range(len(ORDER)):
        for lang in ("fr", "en"):
            m = mans[lang].get(n)
            if m is None:
                print("missing (will be added later):", lang, ORDER[n]); continue
            items.append(dict(file=m["file"], account=ACCOUNT[lang], channel=CHANNEL[lang], publish_time_paris=TIME[lang], status="pending",
                              params=dict(video_url="https://raw.githubusercontent.com/Nagarack/flashbrain-videos/main/" + m["file"],
                                          title=m["title"], description=m["description"], tags=m["tags"], category_id="27",
                                          made_for_kids=False, privacy_status="private")))
    json.dump(dict(done=[], queue=items), open(old, "w"), ensure_ascii=False, indent=1)
    print(len(items), "videos queued")


def mix():
    """Insert the dark batch (videos3) into queue.json: Shorts alternate with the pending videos of each channel,
    long compilations are spread evenly through the channel's queue."""
    q = json.load(open(os.path.join(ROOT, "queue.json")))
    mans = []
    for lang in ("fr", "en"):
      for vd in ("videos3", "videos4"):
        d = os.path.join(ROOT, vd, lang)
        if not os.path.isdir(d): continue
        for pre, target in (("manifest_part", "manifest.json"), ("manifest_cpart", "manifest_compil.json")):
            parts = sorted(f for f in os.listdir(d) if f.startswith(pre))
            if parts:
                old = json.load(open(os.path.join(d, target))) if os.path.exists(os.path.join(d, target)) else []
                merged = sorted(old + sum((json.load(open(os.path.join(d, f))) for f in parts), []), key=lambda m: m["order"])
                json.dump(merged, open(os.path.join(d, target), "w"), ensure_ascii=False, indent=1)
                for f in parts: os.remove(os.path.join(d, f))
    have = {i["file"] for i in q["queue"] + q["done"]}
    out = []
    for lang in ("fr", "en"):
        acc = ACCOUNT[lang]
        old = [i for i in q["queue"] if i["account"] == acc]
        first = [i for i in old if i["file"].startswith("videos2/") and "compil" in i["file"]]
        old = [i for i in old if i not in first]
        for c in first:
            c["publish_time_paris"] = TIME[lang]; old.insert(min(3, len(old)), c)
        shorts, longs = [], []
        for fn in [os.path.join(vd, lang, f) for vd in ("videos3", "videos4") for f in ("manifest.json", "manifest_compil.json")]:
            p = os.path.join(ROOT, fn)
            if not os.path.exists(p): continue
            for m in json.load(open(p)):
                if m["file"] in have: continue
                it = dict(file=m["file"], account=acc, channel=CHANNEL[lang], publish_time_paris=TIME[lang], status="pending",
                          params=dict(video_url="https://raw.githubusercontent.com/Nagarack/flashbrain-videos/main/" + m["file"],
                                      title=m["title"], description=m["description"], tags=m["tags"], category_id="27",
                                      made_for_kids=False, privacy_status="private"))
                (longs if "compil" in m["kind"] else shorts).append(it)
        seq = []
        for k in range(max(len(old), len(shorts))):
            if k < len(old): seq.append(old[k])
            if k < len(shorts): seq.append(shorts[k])
        for k, it in enumerate(longs):
            seq.insert(round((k + 1) * len(seq) / (len(longs) + 1)), it)
        out.append(seq)
    q["queue"] = [x for pair in zip(*out) for x in pair] + out[0][len(out[1]):] + out[1][len(out[0]):]
    json.dump(q, open(os.path.join(ROOT, "queue.json"), "w"), ensure_ascii=False, indent=1)
    print(len(q["queue"]), "videos queued")


def refresh():
    """After a full re-render: rebuild the manifests from the shard parts and refresh the metadata of every pending queue item."""
    for base in ("videos2", "videos3", "videos4"):
        for lang in ("fr", "en"):
            d = os.path.join(ROOT, base, lang)
            if not os.path.isdir(d): continue
            for pre, target in (("manifest_part", "manifest.json"), ("manifest_cpart", "manifest_compil.json")):
                parts = sorted(f for f in os.listdir(d) if f.startswith(pre))
                if not parts: continue
                merged = sorted(sum((json.load(open(os.path.join(d, f))) for f in parts), []), key=lambda m: m["order"])
                if base == "videos2" and target == "manifest.json" and os.path.exists(os.path.join(d, target)):
                    keep = {m["file"]: m for m in json.load(open(os.path.join(d, target)))}
                    keep.update({m["file"]: m for m in merged}); merged = sorted(keep.values(), key=lambda m: m["order"])
                json.dump(merged, open(os.path.join(d, target), "w"), ensure_ascii=False, indent=1)
                for f in parts: os.remove(os.path.join(d, f))
    byfile = {}
    for base in ("videos2", "videos3", "videos4"):
        for lang in ("fr", "en"):
            for fn in ("manifest.json", "manifest_compil.json"):
                p = os.path.join(ROOT, base, lang, fn)
                if os.path.exists(p):
                    for m in json.load(open(p)): byfile[m["file"]] = m
    q = json.load(open(os.path.join(ROOT, "queue.json"))); n = 0
    for it in q["queue"]:
        m = byfile.get(it["file"])
        if not m or it["status"] != "pending": continue
        it["params"].update(title=m["title"], description=m["description"], tags=m["tags"]); n += 1
    json.dump(q, open(os.path.join(ROOT, "queue.json"), "w"), ensure_ascii=False, indent=1)
    print(n, "queue items refreshed")


if __name__ == "__main__":
    {"render": lambda: render(sys.argv[2]), "queue": queue, "mix": mix, "refresh": refresh}[sys.argv[1]]()
