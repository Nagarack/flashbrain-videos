"""Flash Brain video renderer: list / compilation / true-or-false / story videos with voice-over.

usage: python render.py LANG KIND IDX VOICE OUT.mp4 [--stills] [--vertical|--horizontal]
  KIND: list | compil | vf | story      VOICE: male | female      TTS engine: env TTS=auto|dummy
"""
import sys, os, subprocess, math, random, json, re, tempfile, wave
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
LANG, KIND, IDX, VOICE, OUTFILE = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5]
STILLS = "--stills" in sys.argv
HORIZ = "--horizontal" in sys.argv or KIND in ("compil", "ccompil", "mcompil", "fcompil", "gcompil")
W, H = (1920, 1080) if HORIZ else (1080, 1920)
FPS = 30
S = min(W, H) / 1080
VERT = H > W
WRAP = W * (0.86 if VERT else 0.62)
OUT = OUTFILE + ".parts"

BLACK = os.path.join(HERE, "fonts", "Poppins-Bold.ttf")
FSC = [1.0]
def font(px): return ImageFont.truetype(BLACK, int(px * S * (1.15 if VERT else 1) * FSC[0]))

TX = dict(fr=dict(facts="FAITS ", sub="que 99 % des gens ignorent", wait="Reste jusqu'au n°", big="FAITS SURPRENANTS", topics="10 thèmes, 80 faits",
                  chap="CHAPITRE", q="Lequel t'a le plus surpris ?", com="Dis-le en commentaire", sub2="Abonne-toi pour la suite",
                  vf="VRAI OU FAUX ?", true="VRAI !", false="FAUX !", score="Compte tes points !", vfq="Combien de bonnes réponses ?",
                  story="HISTOIRE VRAIE", storyq="Tu connaissais cette histoire ?", num="Numéro", sub3="Abonne-toi pour plus d'histoires vraies",
                  creepy="FAITS FLIPPANTS ", csub="qui vont te donner des frissons", cwait="Reste jusqu'au n°", cdare="... si tu oses",
                  cq="Lequel t'a le plus fait flipper ?", myst="MYSTÈRE NON RÉSOLU", mq="Et toi, tu as une théorie ?", msub="Abonne-toi pour d'autres mystères",
                  take="MON AVIS", theory="MA THÉORIE", src="Sources en description", slogan="Flash Brain : un fait, un flash !", no="N°"),
          en=dict(facts="FACTS ", sub="99% of people don't know", wait="Wait for #", big="SURPRISING FACTS", topics="10 topics, 80 facts",
                  chap="CHAPTER", q="Which one surprised you most?", com="Tell me in the comments", sub2="Subscribe for more",
                  vf="TRUE OR FALSE?", true="TRUE!", false="FALSE!", score="Keep score!", vfq="How many did you get right?",
                  story="TRUE STORY", storyq="Did you know this story?", num="Number", sub3="Subscribe for more true stories",
                  creepy="CREEPY FACTS ", csub="that will give you chills", cwait="Stay for #", cdare="... if you dare",
                  cq="Which one creeped you out most?", myst="UNSOLVED MYSTERY", mq="What's your theory?", msub="Subscribe for more mysteries",
                  take="MY TAKE", theory="MY THEORY", src="Sources in the description", slogan="Flash Brain: one fact, one flash!", no="#"))[LANG]
PAL = [(255,214,10),(255,120,60),(90,160,255),(0,220,170),(255,80,140),(170,110,255),(150,230,80)]
STYLES = ["neon", "paper", "pop"]
LISTS = json.load(open(os.path.join(HERE, f"lists_{LANG}.json")))
FORMATS = json.load(open(os.path.join(HERE, "formats.json")))
DARK = json.load(open(os.path.join(HERE, f"dark_{LANG}.json")))
SPORT = json.load(open(os.path.join(HERE, f"sport_{LANG}.json")))
EXTRAS = json.load(open(os.path.join(HERE, "extras.json")))
_CRED = os.path.join(HERE, "images", "credits.json")
CREDITS = json.load(open(_CRED)) if os.path.exists(_CRED) and not os.environ.get("NO_IMAGES") else {}
def img_of(title):
    c = CREDITS.get(title) if title else None
    p = os.path.join(HERE, "images", c["key"] + ".jpg") if c else None
    return p if p and os.path.exists(p) else None

from names import nice

def facts_of(SER, k0=0, wiki=None, down=False):
    base = tuple(SER["color"]); off = [p for p in PAL if p != base]; out = []
    items = list(enumerate(SER["facts"]))
    if down: items = items[::-1]
    nf = len(items)
    for pos, (i, (ti, bo, ki)) in enumerate(items):
        num = nf - pos if down else pos + 1
        say = f"{TX['num']} {num}. {nice(ti)} {bo}. {ki}."
        out.append(dict(kind="fact", n=num, color=off[(i + k0) % len(off)], title=ti, body=bo, kicker=ki, say=say, mind=4.0,
                        img=img_of(wiki[i]) if wiki else None))
    return out

def take_scene(kind, idx, color, theory=False):
    t = EXTRAS[kind][idx]["take"][LANG]
    return dict(kind="line", n=0, of=0, label=TX["theory"] if theory else TX["take"], color=color, text=t, say=t, mind=3.0)

HOOKS = dict(
    fr=[("{n} faits {th} que 99 pour cent des gens ignorent. Reste jusqu'au numéro {n} !", "Reste jusqu'au n°{n}"),
        ("Je parie que tu ne connais pas le numéro {n}. Voici {n} faits {th}.", "Tu connais le n°{n} ?"),
        ("Le dernier va te surprendre. {n} faits {th}, c'est parti !", "Le dernier va te surprendre")],
    en=[("{n} facts {th} that 99 percent of people don't know. Wait for number {n}!", "Wait for #{n}"),
        ("I bet you don't know number {n}. Here are {n} facts {th}.", "Do you know #{n}?"),
        ("The last one will surprise you. {n} facts {th}, let's go!", "The last one will surprise you")])[LANG]

def outro(color, say, lines, mind=3.5):
    return dict(kind="outro", color=color, say=say + " " + TX["slogan"].replace(":", ",").replace(" :", ","), lines=lines, mind=mind)

if KIND == "list":
    SER = LISTS[IDX]; base = tuple(SER["color"]); WK = EXTRAS["list"][IDX]["wiki"]; DOWN = IDX % 3 == 1
    F = facts_of(SER, len(SER["slug"]), WK, DOWN); n = len(F)
    th = SER["theme"].replace(" (2)", "").lower()
    hs, hl = HOOKS[IDX % 3]; last_n = 1 if DOWN else n
    hook_say = hs.format(n=n, th=th).replace(f"numéro {n} !", f"numéro {last_n} !").replace(f"number {n}!", f"number {last_n}!")
    SCENES = ([dict(kind="hook", color=base, big=str(n), line=TX["facts"] + SER["theme"], last=hl.format(n=last_n), say=hook_say, mind=3.0, img=img_of(WK[0]))] + F +
              [take_scene("list", IDX, base)] +
              [outro(base, f"{TX['q']} {TX['com']}, et abonne-toi pour la suite !" if LANG == "fr" else f"{TX['q']} {TX['com']}, and subscribe for more!",
                     [TX["q"], TX["com"], TX["sub2"]])])
    STYLE = STYLES[(IDX + (1 if LANG == "en" else 0)) % 3]
    MIN_TOTAL = 62
elif KIND == "compil":
    SCENES = [dict(kind="hook", color=(255,196,0), big="80", line=TX["big"], last=TX["topics"], mind=4.0,
                   say="80 faits surprenants que 99 pour cent des gens ignorent. C'est parti !" if LANG == "fr" else "80 surprising facts that 99 percent of people don't know. Let's go!")]
    for ci, SER in enumerate(LISTS[:10]):
        th = SER["theme"].replace(" (2)", " (BIS)" if LANG == "fr" else " (PART 2)")
        SCENES.append(dict(kind="chapter", color=tuple(SER["color"]), num=ci + 1, theme=th, mind=2.5,
                           say=f"{TX['chap'].capitalize()} {ci + 1} : {TX['facts'].strip().lower()} {th.lower()}."))
        SCENES += facts_of(SER, ci, EXTRAS["list"][ci]["wiki"])
        for s_ in SCENES[-9:]: s_["style"] = STYLES[(ci + (1 if LANG == "en" else 0)) % 3]
    SCENES.append(outro((0,220,170), f"{TX['q']} {TX['com']} !", [TX["q"], TX["com"], TX["sub2"]], mind=24.0))
    STYLE = "neon"; MIN_TOTAL = 481
elif KIND == "vf":
    V = FORMATS["vf"][LANG][IDX]; base = tuple(V["color"]); off = [p for p in PAL if p != base]
    SCENES = [dict(kind="hook", color=base, big=str(len(V["items"])), line=f"VRAI OU FAUX\u00a0: {V['theme']}" if LANG == "fr" else f"TRUE OR FALSE: {V['theme']}",
                   sub="Teste ta culture générale !" if LANG == "fr" else "Test your general knowledge!",
                   last=TX["score"], mind=3.0,
                   say=(f"Vrai ou faux, spécial {V['theme'].replace(' (2)', '').lower()}. Compte tes points !" if LANG == "fr"
                        else f"True or false, {V['theme'].replace(' (2)', '').lower()} edition. Keep score!"))]
    WK = EXTRAS["vf"][IDX]["wiki"]; SCENES[0]["img"] = img_of(WK[0])
    for i, (st, ok, ex) in enumerate(V["items"]):
        c = off[i % len(off)]
        SCENES.append(dict(kind="vfq", n=i + 1, of=len(V["items"]), color=c, text=st, say=st, mind=3.0, countdown=3.0))
        SCENES.append(dict(kind="vfa", n=i + 1, of=len(V["items"]), color=c, ok=ok, text=st, expl=ex, say=f"{TX['true'] if ok else TX['false']} {ex}", mind=3.0, img=img_of(WK[i])))
    SCENES.append(take_scene("vf", IDX, base))
    SCENES.append(outro(base, f"{TX['vfq']} {TX['com']} !", [TX["vfq"], TX["com"], TX["sub2"]]))
    STYLE = STYLES[(IDX + 2 + (1 if LANG == "en" else 0)) % 3]; MIN_TOTAL = 62
elif KIND == "story":
    V = FORMATS["story"][LANG][IDX]; base = tuple(V["color"]); off = [p for p in PAL if p != base]; WK = EXTRAS["story"][IDX]["wiki"]
    SCENES = [dict(kind="stitle", color=base, title=V["title"], label=f"{TX['story']} {TX['no']}{IDX + 1}", say=nice(V["title"]) + ".", mind=3.5, img=img_of(WK[0]))]
    cur = img_of(WK[0])
    for i, l in enumerate(V["lines"]):
        cur = img_of(WK[i]) or cur
        SCENES.append(dict(kind="line", n=i + 1, of=len(V["lines"]), color=off[i % len(off)] if i % 3 == 2 else base, text=l, say=l, mind=2.5, img=cur))
    SCENES.append(take_scene("story", IDX, base))
    SCENES.append(outro(base, f"{TX['storyq']} {TX['sub3']} !", [TX["storyq"], TX["com"], TX["sub3"]]))
    STYLE = "dark" if V.get("slug") == "vrai-dracula" else STYLES[(IDX + 1 + (1 if LANG == "en" else 0)) % 3]; MIN_TOTAL = 61
elif KIND == "ccompil":
    fr = LANG == "fr"
    SCENES = [dict(kind="hook", color=(225,38,38), big="80", line="FAITS FLIPPANTS" if fr else "CREEPY FACTS", sub=TX["csub"], last=TX["topics"], mind=4.0,
                   say="80 faits flippants qui vont te donner des frissons. Installe-toi... si tu oses." if fr else "80 creepy facts that will give you chills. Get comfortable... if you dare.")]
    for ci, SER in enumerate(DARK["creepy"][:10]):
        SCENES.append(dict(kind="chapter", color=tuple(SER["color"]), num=ci + 1, theme=SER["theme"], ctext=TX["creepy"] + SER["theme"], mind=2.5,
                           say=f"{TX['chap'].capitalize()} {ci + 1} : {TX['creepy'].strip().lower()} {SER['theme'].lower()}."))
        SCENES += facts_of(SER, ci, EXTRAS["creepy"][ci]["wiki"])
    SCENES.append(outro((225,38,38), f"{TX['cq']} {TX['com']} !", [TX["cq"], TX["com"], TX["sub2"]], mind=20.0))
    STYLE = "dark"; MIN_TOTAL = 481
elif KIND == "mcompil":
    fr = LANG == "fr"
    SCENES = [dict(kind="hook", color=(225,38,38), big="10", line="MYSTÈRES JAMAIS RÉSOLUS" if fr else "UNSOLVED MYSTERIES",
                   sub="que personne n'a jamais expliqués" if fr else "that no one has ever explained", last="Et toi, tu as une théorie ?" if fr else "What's your theory?", mind=4.0,
                   say="10 mystères que personne n'a jamais résolus. Écoute bien, et dis-moi ta théorie." if fr else "10 mysteries that no one has ever solved. Listen closely, and tell me your theory.")]
    for ci, V in enumerate(DARK["mystery"][:10]):
        SCENES.append(dict(kind="chapter", color=tuple(V["color"]), num=ci + 1, theme=V["title"], ctext=V["title"], label=f"{'MYSTÈRE' if fr else 'MYSTERY'} {ci + 1}", mind=3.0,
                           say=f"{'Mystère' if fr else 'Mystery'} {ci + 1} : {nice(V['title'])}."))
        WK = EXTRAS["mystery"][ci]["wiki"]; cur = img_of(WK[0]); SCENES[-1]["img"] = cur
        for i, l in enumerate(V["lines"]):
            cur = img_of(WK[i]) or cur
            SCENES.append(dict(kind="line", n=i + 1, of=len(V["lines"]), color=tuple(V["color"]), text=l, say=l, mind=2.5, img=cur))
    SCENES.append(outro((225,38,38), f"{TX['mq']} {TX['com']}, et {TX['msub'].lower()}.", [TX["mq"], TX["com"], TX["msub"]], mind=20.0))
    STYLE = "dark"; MIN_TOTAL = 481
elif KIND in ("foot", "gaming"):
    SER = SPORT[KIND][IDX]; base = tuple(SER["color"]); WK = EXTRAS[KIND][IDX]["wiki"]; DOWN = IDX % 2 == 1
    F = facts_of(SER, len(SER["slug"]), WK, DOWN); n = len(F); last_n = 1 if DOWN else n
    th = SER["theme"].lower(); fr = LANG == "fr"
    hooks = ([f"{n} faits {th} que même les fans ne connaissent pas. Reste jusqu'au numéro {last_n} !",
              f"Tu crois tout savoir ? Voici {n} faits {th}. Le numéro {last_n} va te surprendre."] if fr else
             [f"{n} facts {th} that even fans don't know. Stay for number {last_n}!",
              f"Think you know it all? Here are {n} facts {th}. Number {last_n} will surprise you."])
    lab = ("FAITS " if fr else "FACTS ") + SER["theme"]
    q = ("Tu en connaissais combien ?" if fr else "How many did you know?")
    SCENES = ([dict(kind="hook", color=base, big=str(n), line=lab, sub=("que même les fans ne connaissent pas" if fr else "even fans don't know"),
                    last=(f"Reste jusqu'au n°{last_n}" if fr else f"Stay for #{last_n}"), say=hooks[IDX % 2], mind=3.0, img=img_of(WK[0]))] + F +
              [take_scene(KIND, IDX, base)] +
              [outro(base, f"{q} {TX['com']}, et abonne-toi pour la suite." if fr else f"{q} {TX['com']}, and subscribe for more.", [q, TX["com"], TX["sub2"]])])
    STYLE = "pitch" if KIND == "foot" else "arcade"; MIN_TOTAL = 62
elif KIND in ("fcompil", "gcompil"):
    kk = "foot" if KIND == "fcompil" else "gaming"; fr = LANG == "fr"
    word = ("FOOT" if kk == "foot" else "GAMING")
    SCENES = [dict(kind="hook", color=(0, 200, 120) if kk == "foot" else (170, 110, 255), big="80", line=(f"FAITS {word} INCROYABLES" if fr else f"INCREDIBLE {word} FACTS"),
                   sub=("que même les fans ne connaissent pas" if fr else "even fans don't know"), last=TX["topics"], mind=4.0,
                   say=(f"80 faits {word.lower()} incroyables que même les fans ne connaissent pas. Installe-toi, c'est parti !" if fr
                        else f"80 incredible {word.lower()} facts that even fans don't know. Get comfortable, let's go!"))]
    for ci, SER in enumerate(SPORT[kk][:10]):
        SCENES.append(dict(kind="chapter", color=tuple(SER["color"]), num=ci + 1, theme=SER["theme"], ctext=("FAITS " if fr else "FACTS ") + SER["theme"], mind=2.5,
                           say=f"{TX['chap'].capitalize()} {ci + 1} : {('faits ' if fr else 'facts ')}{SER['theme'].lower()}."))
        SCENES += facts_of(SER, ci, EXTRAS[kk][ci]["wiki"])
    q = ("Tu en connaissais combien ?" if fr else "How many did you know?")
    SCENES.append(outro((0, 200, 120) if kk == "foot" else (170, 110, 255), f"{q} {TX['com']} !", [q, TX["com"], TX["sub2"]], mind=20.0))
    STYLE = "pitch" if kk == "foot" else "arcade"; MIN_TOTAL = 481
elif KIND == "creepy":
    SER = DARK["creepy"][IDX]; base = tuple(SER["color"]); WK = EXTRAS["creepy"][IDX]["wiki"]; DOWN = IDX % 2 == 1
    F = facts_of(SER, len(SER["slug"]), WK, DOWN); n = len(F); last_n = 1 if DOWN else n
    th = SER["theme"].lower()
    hook_say = (f"{n} faits flippants {th}. Reste jusqu'au numéro {last_n}... si tu oses." if LANG == "fr"
                else f"{n} creepy facts {th}. Stay for number {last_n}... if you dare.")
    SCENES = ([dict(kind="hook", color=base, big=str(n), line=TX["creepy"] + SER["theme"], sub=TX["csub"], last=TX["cwait"] + str(last_n) + TX["cdare"], say=hook_say, mind=3.0, img=img_of(WK[0]))] + F +
              [take_scene("creepy", IDX, base)] +
              [outro(base, f"{TX['cq']} {TX['com']}, et abonne-toi pour la suite." if LANG == "fr" else f"{TX['cq']} {TX['com']}, and subscribe for more.",
                     [TX["cq"], TX["com"], TX["sub2"]])])
    STYLE = "dark"; MIN_TOTAL = 62
elif KIND == "mystery":
    V = DARK["mystery"][IDX]; base = tuple(V["color"])
    WK = EXTRAS["mystery"][IDX]["wiki"]; cur = img_of(WK[0])
    SCENES = [dict(kind="stitle", color=base, title=V["title"], label=f"{'MYSTÈRE' if LANG == 'fr' else 'MYSTERY'} {TX['no']}{IDX + 1}", say=nice(V["title"]) + ".", mind=3.5, img=cur)]
    for i, l in enumerate(V["lines"]):
        cur = img_of(WK[i]) or cur
        SCENES.append(dict(kind="line", n=i + 1, of=len(V["lines"]), color=base, text=l, say=l, mind=2.5, img=cur))
    SCENES.append(take_scene("mystery", IDX, base, theory=True))
    SCENES.append(outro(base, f"{TX['mq']} {TX['com']}, et {TX['msub'].lower()}." if LANG == "fr" else f"{TX['mq']} {TX['com']}, and {TX['msub'].lower()}.",
                        [TX["mq"], TX["com"], TX["msub"]]))
    STYLE = "dark"; MIN_TOTAL = 61
elif KIND == "parody":
    PARODY = json.load(open(os.path.join(HERE, f"parody_{LANG}.json")))
    V = PARODY[IDX]; base = tuple(V["color"]); SCENES = []
    for bi, b in enumerate(V["beats"]):
        SCENES.append(dict(kind="gag", n=bi, color=PAL[(bi + IDX) % len(PAL)] if bi else base, cap=b["cap"], emo=b["emo"], anim=b.get("anim", "pop"),
                           face=b.get("face", "smile"), sfx=b.get("sfx"), say=b["say"], mind=2.6, style="pop"))
    q = V.get("q") or ("Tu le savais ? Dis-le en commentaire" if LANG == "fr" else "Did you know? Tell me in the comments")
    SCENES.append(outro(base, f"{q}, et abonne-toi pour la suite !" if LANG == "fr" else f"{q}, and subscribe for more!", [q, TX["com"], TX["sub2"]]))
    STYLE = "pop"; MIN_TOTAL = 62
for s_ in SCENES: s_.setdefault("style", STYLE)

# ---------------- voice-over ----------------
def tts_text(t):
    t = t.replace("\u00a0", " ").replace("«", "").replace("»", "").replace("\"", "").replace("“", "").replace("”", "")
    t = re.sub(r"(\d) (\d{3})", r"\1\2", t); t = re.sub(r"(\d) (\d{3})", r"\1\2", t)
    t = re.sub(r"(\d),(\d{3})", r"\1\2", t)
    if LANG == "fr":
        rep = [("km/h", "kilomètres heure"), ("km²", "kilomètres carrés"), ("°C", " degrés"), ("°", " degrés"), ("%", " pour cent"),
               (" cm", " centimètres"), (" km", " kilomètres"), (" kg", " kilos"), (" Mo", " mégaoctets"), ("XIXe", "dix-neuvième"),
               ("n°", "numéro "), ("180e", "180ème"), (" m ", " mètres "), ("1,69 m", "1 mètre 69"), ("2,5", "2 virgule 5"), ("3,8", "3 virgule 8"),
               ("99,8", "99 virgule 8"), ("17,1", "17 virgule 1"), ("16,7", "16 virgule 7")]
    else:
        rep = [("km/h", "kilometers per hour"), ("km²", "square kilometers"), ("°C", " degrees Celsius"), ("°", " degrees"), ("%", " percent"),
               ("(1.5 in)", ", or 1.5 inches,"), ("(2 in)", ", or 2 inches,"), ("(20 ft)", ", or 20 feet,"), ("(14 miles)", ", or 14 miles,"),
               ("(8 lbs)", ", or 8 pounds,"), ("(1,000 mph)", ", or 1000 miles per hour,"), ("(1000 mph)", ", or 1000 miles per hour,"),
               ("(5'7)", ", or five foot seven,"), (" cm", " centimeters"), (" km", " kilometers"), (" kg", " kilograms"), (" MB", " megabytes"),
               ("#", "number "), ("a.m.", "a m"), (" m ", " meters "), ("1.69 m", "1.69 meters")]
    for a, b in rep: t = t.replace(a, b)
    t = t.replace("(", ", ").replace(")", ",").replace(" ,", ",")
    return re.sub(r"\s+", " ", t).strip()

_PIPES = {}
def synth(text, path):
    """Write a mono 24 kHz wav for text; returns seconds."""
    mode = os.environ.get("TTS", "auto")
    if mode == "dummy":
        sec = 0.36 * len(text.split()) + 0.3
        a = np.zeros(int(24000 * sec), np.float32)
    elif LANG == "fr" and os.environ.get("FR_TTS") == "chatterbox":
        import torchaudio
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        if "cb" not in _PIPES: _PIPES["cb"] = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
        m = _PIPES["cb"]
        ref = os.environ.get("FR_REF_MALE") if VOICE == "male" else os.environ.get("FR_REF_FEMALE")
        pitch = float(os.environ.get("FR_PITCH_MALE" if VOICE == "male" else "FR_PITCH_FEMALE", "1.0"))
        parts = [p for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
        a = []
        for ptxt in parts:
            wav = m.generate(ptxt, language_id="fr", audio_prompt_path=ref) if ref else m.generate(ptxt, language_id="fr")
            raw = path + ".cb.wav"; torchaudio.save(raw, wav, m.sr)
            af = ["-af", f"rubberband=pitch={pitch}"] if abs(pitch - 1) > 1e-3 else []
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, *af, "-ar", "24000", "-ac", "1", raw + ".24.wav"], check=True)
            with wave.open(raw + ".24.wav") as wf: seg = np.frombuffer(wf.readframes(wf.getnframes()), np.int16).astype(np.float32) / 32767
            nz = np.where(np.abs(seg) > 0.01)[0]
            if len(nz): seg = seg[max(0, nz[0] - 1200):nz[-1] + 2400]
            a.append(seg); a.append(np.zeros(int(24000 * 0.18), np.float32))
        a = np.concatenate(a) if a else np.zeros(2400, np.float32)
    elif LANG == "fr" and VOICE == "male":
        from piper import PiperVoice
        if "piper" not in _PIPES:
            _PIPES["piper"] = PiperVoice.load(os.environ.get("PIPER_FR_MALE", os.path.join(HERE, "models", "fr_FR-tom-medium.onnx")))
        v = _PIPES["piper"]; tmp = path + ".raw.wav"
        with wave.open(tmp, "wb") as wf:
            if hasattr(v, "synthesize_wav"):
                from piper import SynthesisConfig
                v.synthesize_wav(text, wf, syn_config=SynthesisConfig(length_scale=0.92))
            else:
                v.synthesize(text, wf, length_scale=0.92)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp, "-ar", "24000", "-ac", "1", path], check=True)
        with wave.open(path) as wf: return wf.getnframes() / 24000
    else:
        from kokoro import KPipeline
        code = "f" if LANG == "fr" else "a"
        if code not in _PIPES: _PIPES[code] = KPipeline(lang_code=code)
        voice = "ff_siwis" if LANG == "fr" else {"male": "am_michael", "female": "af_heart"}[VOICE]
        chunks = [np.asarray(a, np.float32) for _, _, a in _PIPES[code](text, voice=voice, speed=1.08 if LANG == "en" else 1.02)]
        a = np.concatenate(chunks) if chunks else np.zeros(2400, np.float32)
    a = np.clip(a, -1, 1)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(24000); wf.writeframes((a * 32767).astype(np.int16).tobytes())
    return len(a) / 24000

os.makedirs(OUT, exist_ok=True)
# Teaser hook: open on a strong fact instead of the title card (first seconds decide retention).
if KIND in ("list", "creepy", "foot", "gaming") and os.environ.get("TEASER", "1") == "1":
    _facts = [s for s in SCENES if s["kind"] == "fact"]
    if len(_facts) >= 3 and SCENES[0]["kind"] == "hook":
        _t = _facts[-2]; _h = SCENES[0]; _n = len(_facts); _scary = KIND == "creepy"
        _th = SER["theme"].replace(" (2)", "").lower()
        for _a, _b in (("gta", "GTA"), ("paris", "Paris"), ("france", "France"), ("coupe du monde", "Coupe du monde"), ("world cup", "World Cup"), ("ligue des champions", "Ligue des champions"), ("champions league", "Champions League")): _th = re.sub(r"\b" + _a + r"\b", _b, _th)
        _lab = ("faits flippants " if _scary else "faits ") if LANG == "fr" else ("creepy facts " if _scary else "facts ")
        _h.update(line=_t["title"], sub=_t["body"], big="!?",
                  last=(f"+ {_n - 1} autres {_lab}{_th}" if LANG == "fr" else f"+ {_n - 1} more {_lab}{_th}"),
                  say=f"{nice(_t['title'])} {_t['body']}. " + ((("Et ce n'est même pas le plus flippant." if _scary else "Et ce n'est même pas le plus fou.") + f" Voici {_n} {_lab}{_th} !") if LANG == "fr"
                       else (("And that's not even the creepiest." if _scary else "And that's not even the craziest.") + f" Here are {_n} {_lab}{_th}!")),
                  img=_t.get("img") or _h.get("img"))

PAD = {"gag": 0.35, "take": 0.6, "hook": 0.6, "fact": 0.7, "chapter": 0.4, "vfq": 0.3, "vfa": 0.8, "stitle": 0.7, "line": 0.5, "outro": 1.0}
for si, sc in enumerate(SCENES):
    sc["vpath"] = f"{OUT}/v{si}.wav"; sc["vlen"] = synth(tts_text(sc["say"]), sc["vpath"])
    sc["dur"] = round(max(sc["mind"], 0.15 + sc["vlen"] + PAD[sc["kind"]] + sc.get("countdown", 0)), 2)
    if sc["kind"] in ("fact", "line", "vfa", "vfq", "hook", "stitle"):
        sc["pace"] = max(0.8, min(3.0, (sc["vlen"] * 0.8) / {"fact": 2.4, "line": 1.6, "vfa": 1.4, "vfq": 1.4, "hook": 2.2, "stitle": 1.6}[sc["kind"]]))
tot = sum(s["dur"] for s in SCENES)
if tot < MIN_TOTAL:
    body = [s for s in SCENES if s["kind"] in ("fact", "line", "vfa")] or SCENES
    for s in body: s["dur"] = round(s["dur"] + (MIN_TOTAL - tot) / len(body), 2)
TOTAL = sum(s["dur"] for s in SCENES)

def ease_out(t): t = max(0, min(1, t)); return 1 - (1 - t) ** 3
def ease_back(t):
    t = max(0, min(1, t)); c = 1.7
    return 1 + (c + 1) * (t - 1) ** 3 + c * (t - 1) ** 2

def text_img(txt, f, fill, stroke=0):
    box = f.getbbox(txt, stroke_width=stroke)
    w, h = box[2] - box[0] + 8, f.getmetrics()[0] + f.getmetrics()[1] + 8
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((4 - box[0], 4), txt, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
    return np.array(im)

def wrap(words, f, maxw):
    lines, cur = [], []
    for w in words:
        test = " ".join(cur + [w])
        if cur and f.getlength(test) > maxw:
            lines.append(cur); cur = [w]
        else:
            cur.append(w)
    if cur: lines.append(cur)
    return lines

class Block:
    """Words laid out centered, each pre-rendered; appear one by one."""
    def __init__(self, text, f, fill, y, maxw, stroke=0):
        self.items = []
        for p in (" ?", " !", " :", " ;", " %", " »"): text = text.replace(p, "\u00a0" + p[1:])
        while f.size > 20 and max(f.getlength(w) for w in text.split(" ")) > maxw:
            f = f.font_variant(size=int(f.size * 0.92))
        sp = f.getlength(" ")
        lh = int(f.size * 1.18)
        lines = wrap(text.split(" "), f, maxw)
        for li, line in enumerate(lines):
            imgs = [text_img(w, f, fill, stroke) for w in line]
            tw = sum(i.shape[1] - 8 for i in imgs) + sp * (len(imgs) - 1)
            x = (W - tw) / 2
            for im in imgs:
                self.items.append((im, int(x) - 4, int(y + li * lh)))
                x += im.shape[1] - 8 + sp
        self.height = len(lines) * lh

def blit(frame, im, x, y, alpha=1.0, scale=1.0):
    if alpha <= 0.01: return
    if scale != 1.0:
        h0, w0 = im.shape[:2]
        nw, nh = max(1, int(w0 * scale)), max(1, int(h0 * scale))
        im = cv2.resize(im, (nw, nh), interpolation=cv2.INTER_LINEAR)
        x += (w0 - nw) // 2; y += (h0 - nh) // 2
    h, w = im.shape[:2]
    x0, y0 = max(0, x), max(0, y); x1, y1 = min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0: return
    src = im[y0 - y:y1 - y, x0 - x:x1 - x]
    a = (src[:, :, 3:4].astype(np.uint16) * int(alpha * 256)) >> 8
    dst = frame[y0:y1, x0:x1]
    dst[:] = ((src[:, :, :3].astype(np.uint16) * a + dst.astype(np.uint16) * (255 - a)) // 255).astype(np.uint8)

DEEP = [(38,20,96),(122,22,64),(8,72,92),(96,34,12),(18,66,36),(70,16,100)]
def deep(color): return DEEP[sum(color) % len(DEEP)]
def ST(sc):
    s = sc.get("style", "neon"); col = sc["color"]
    if s == "paper":
        acc = tuple(int(v * 0.72) for v in col)
        return dict(name=s, fg=(30,30,40), sub=(95,95,112), acc=acc, stroke=False, track=(215,208,190), fade=(244,239,227), badge_fg=(255,255,255), badge_bg=acc)
    if s == "pop":
        return dict(name=s, fg=(255,255,255), sub=(235,235,245), acc=tuple(min(255, int(v * 0.5 + 128)) for v in col), stroke=True, track=(255,255,255,), fade=deep(col), badge_fg=deep(col), badge_bg=(255,255,255))
    if s == "pitch":
        acc = tuple(min(255, int(0.4 * v + 0.6 * r)) for v, r in zip(col, (255, 230, 60)))
        return dict(name=s, fg=(255,255,255), sub=(215,235,215), acc=acc, stroke=True, track=(20,70,35), fade=(6,40,18), badge_fg=None, badge_bg=None)
    if s == "arcade":
        acc = tuple(min(255, int(0.5 * v + 0.5 * r)) for v, r in zip(col, (0, 255, 230)))
        return dict(name=s, fg=(255,255,255), sub=(200,190,235), acc=acc, stroke=True, track=(50,30,80), fade=(8,4,20), badge_fg=None, badge_bg=None)
    if s == "dark":
        acc = tuple(int(0.15 * v + 0.85 * r) for v, r in zip(col, (225, 38, 38)))
        return dict(name=s, fg=(236,230,224), sub=(165,155,155), acc=acc, stroke=True, track=(45,38,40), fade=(0,0,0), badge_fg=None, badge_bg=None)
    return dict(name=s, fg=(255,255,255), sub=(190,190,210), acc=col, stroke=True, track=(60,60,75), fade=(0,0,0), badge_fg=None, badge_bg=None)

def background(color, style="neon"):
    if style == "pitch":
        # mown grass stripes, field markings (center circle + halfway line), vignette
        stripe = int(H / 9)
        bg = np.zeros((H, W, 3), np.uint8)
        for k in range(0, H, stripe):
            c = (34, 128, 58) if (k // stripe) % 2 == 0 else (28, 112, 50)
            bg[k:k + stripe] = c
        noise = (np.random.default_rng(3).integers(0, 14, (H // 4, W // 4)).astype(np.uint8))
        n4 = cv2.resize(noise, (W, H), interpolation=cv2.INTER_LINEAR)
        bg = cv2.subtract(bg, cv2.merge([n4, n4, n4]))
        lw = max(3, int(5 * S)); col = (205, 225, 205)
        cv2.line(bg, (0, H // 2), (W, H // 2), col, lw, cv2.LINE_AA)
        cv2.circle(bg, (W // 2, H // 2), int(min(W, H) * 0.24), col, lw, cv2.LINE_AA)
        cv2.circle(bg, (W // 2, H // 2), max(4, int(9 * S)), col, -1, cv2.LINE_AA)
        cv2.rectangle(bg, (int(W * 0.04), int(H * 0.03)), (int(W * 0.96), int(H * 0.97)), col, lw, cv2.LINE_AA)
        bg = cv2.addWeighted(bg, 0.55, np.zeros_like(bg), 0.45, 0)
        vx = np.linspace(-1, 1, W)[None, :]; vy = np.linspace(-1, 1, H)[:, None]
        vig = np.clip(1 - 0.45 * (vx ** 2 + vy ** 2), 0.35, 1)[:, :, None]
        return np.clip(bg * vig, 0, 255).astype(np.uint8)
    if style == "arcade":
        # synthwave grid floor + sun glow + scanlines
        yy = np.linspace(0, 1, H)[:, None, None]
        bg = (np.array([24, 8, 44]) * (1 - yy) + np.array([6, 2, 16]) * yy) * np.ones((1, W, 1))
        bg = bg.astype(np.uint8)
        hz = int(H * 0.62); col = (150, 40, 125)
        for k in range(1, 18):
            y = hz + int((H - hz) * (k / 17) ** 2.2)
            cv2.line(bg, (0, y), (W, y), col, max(1, int(2 * S)), cv2.LINE_AA)
        for k in range(-12, 13):
            cv2.line(bg, (W // 2 + int(k * W * 0.02), hz), (W // 2 + int(k * W * 0.22), H), col, max(1, int(2 * S)), cv2.LINE_AA)
        glow = np.zeros((H // 4, W // 4, 3), np.float32)
        cv2.circle(glow, (W // 8, hz // 4), int(min(W, H) / 4 * 0.3), (255, 120, 40), -1)
        glow = cv2.GaussianBlur(glow, (0, 0), min(W, H) / 4 * 0.12)
        bg = np.clip(bg.astype(np.float32) + cv2.resize(glow, (W, H)) * 0.55, 0, 255).astype(np.uint8)
        bg[::4] = (bg[::4].astype(np.float32) * 0.78).astype(np.uint8)
        return bg
    if style == "paper":
        yy = np.linspace(0, 1, H)[:, None, None]
        bg = (np.array([250,246,236]) * (1 - yy) + np.array([236,229,212]) * yy) * np.ones((1, W, 1))
        small = np.zeros((H // 4, W // 4, 3), np.float32)
        cv2.circle(small, (int(W / 4 * 0.85), int(H / 4 * 0.88)), int(min(W, H) / 4 * 0.55), (1, 1, 1), -1)
        cv2.circle(small, (int(W / 4 * 0.1), int(H / 4 * 0.12)), int(min(W, H) / 4 * 0.35), (1, 1, 1), -1)
        small = cv2.GaussianBlur(small, (0, 0), min(W, H) / 4 * 0.12)
        m = cv2.resize(small, (W, H)) * 0.22
        bg = bg * (1 - m) + np.array(color, np.float32) * m
        return np.clip(bg, 0, 255).astype(np.uint8)
    if style == "pop":
        d = np.array(deep(color), np.float32)
        yy = np.linspace(0, 1, H)[:, None, None]
        bg = (d * 1.25 * (1 - yy) + d * 0.6 * yy) * np.ones((1, W, 1))
        # diagonal stripes
        xx = np.arange(W)[None, :] + np.arange(H)[:, None]
        stripe = ((xx // int(90 * S)) % 2 == 0)[:, :, None] * 10.0
        return np.clip(bg + stripe, 0, 255).astype(np.uint8)
    if style == "dark":
        yy = np.linspace(0, 1, H)[:, None, None]
        bg = (np.array([16, 12, 14]) * (1 - yy) + np.array([4, 3, 5]) * yy) * np.ones((1, W, 1))
        small = np.zeros((H // 4, W // 4, 3), np.float32)
        cv2.circle(small, (W // 8, int(H // 4 * 0.55)), int(min(W, H) / 4 * 0.5), (120, 14, 18), -1)
        small = cv2.GaussianBlur(small, (0, 0), min(W, H) / 4 * 0.22)
        bg = bg + cv2.resize(small, (W, H)) * 0.35
        # vignette
        vx = np.linspace(-1, 1, W)[None, :]; vy = np.linspace(-1, 1, H)[:, None]
        vig = np.clip(1 - 0.55 * (vx ** 2 + vy ** 2), 0.25, 1)[:, :, None]
        return np.clip(bg * vig, 0, 255).astype(np.uint8)
    return background_neon(color)

_FOG = {}
def fog(frame, t):
    """slow drifting fog: a quarter-size noise texture scrolled sideways, added at low strength."""
    if "tex" not in _FOG:
        rng = np.random.default_rng(7); w, h = W // 4, H // 4
        n = np.zeros((h, w * 2), np.float32)
        for sc_, amp in ((70, 1.0), (32, 0.45)):
            m = rng.random((h // sc_ + 2, (2 * w) // sc_ + 2)).astype(np.float32)
            n += cv2.resize(m, (2 * w, h), interpolation=cv2.INTER_CUBIC) * amp
        n = cv2.GaussianBlur(n, (0, 0), 6); n = (n - n.min()) / (n.max() - n.min())
        n = np.clip((n - 0.35) * 1.6, 0, 1) * 20
        n = np.concatenate([n, n[:, :1]], 1)
        _FOG["tex"] = n; _FOG["w"] = w
    w = _FOG["w"]; off = int(t * 6) % w
    layer = cv2.resize(_FOG["tex"][:, off:off + w], (W, H), interpolation=cv2.INTER_LINEAR).astype(np.uint8)
    cv2.add(frame, cv2.merge([layer, layer, layer]), dst=frame)

def background_neon(color):
    yy = np.linspace(0, 1, H)[:, None, None]
    top = np.array([18, 14, 34]); bot = np.array([6, 6, 14])
    bg = (top * (1 - yy) + bot * yy) * np.ones((1, W, 1))
    small = np.zeros((H // 4, W // 4, 3), np.float32)
    c = np.array(color, np.float32)
    cv2.circle(small, (W // 8, int(H // 4 * 0.42)), int(min(W, H) / 4 * 0.45), c.tolist(), -1)
    small = cv2.GaussianBlur(small, (0, 0), min(W, H) / 4 * 0.18)
    glow = cv2.resize(small, (W, H)) * 0.32
    return np.clip(bg + glow, 0, 255).astype(np.uint8)

random.seed(4)
PARTS = [(random.random(), random.random(), random.uniform(0.02, 0.06), random.uniform(1.5, 4)) for _ in range(40)]

def particles(frame, t, color, style="neon"):
    if style == "pitch":
        for k, (px, py, sp, r) in enumerate(PARTS[:16]):
            y = ((py - t * sp * 0.25) % 1.0) * H; x = px * W + math.sin(t * 0.8 + k) * 20 * S
            cv2.circle(frame, (int(x), int(y)), max(2, int(r * 1.2 * S)), (235, 245, 235), -1, lineType=cv2.LINE_AA)
        return
    if style == "arcade":
        for k, (px, py, sp, r) in enumerate(PARTS[:22]):
            y = ((py + t * sp * 0.5) % 1.0) * H * 0.6; x = px * W
            s_ = max(3, int(r * 1.5 * S)); c = (0, 255, 230) if k % 2 else (255, 230, 60)
            if int(t * 3 + k) % 4: cv2.rectangle(frame, (int(x), int(y)), (int(x) + s_, int(y) + s_), c, -1)
        return
    if style == "paper":
        for k, (px, py, sp, r) in enumerate(PARTS[:22]):
            y = ((py + t * sp * 0.6) % 1.0) * H; x = px * W + math.sin(t + k) * 15 * S
            a = t * (1 + k % 3) + k; rr = r * 4 * S
            pts = np.array([[x + rr * math.cos(a + j * math.pi / 2), y + rr * math.sin(a + j * math.pi / 2)] for j in range(4)], np.int32)
            c = tuple(int(v * 0.35 + 165) for v in (PAL[k % len(PAL)] if 'PAL' in globals() else color))
            cv2.fillPoly(frame, [pts], c, lineType=cv2.LINE_AA)
        return
    if style == "dark":
        fog(frame, t)
        for k, (px, py, sp, r) in enumerate(PARTS[:30]):
            y = ((py + t * sp * 0.35) % 1.0) * H; x = px * W + math.sin(t * 0.5 + k) * 25 * S
            cv2.circle(frame, (int(x), int(y)), max(1, int(r * 0.6 * S)), (70, 62, 60), -1, lineType=cv2.LINE_AA)
        return
    if style == "pop":
        d = deep(color)
        for k in range(5):
            cx = int(W * (0.15 + 0.7 * ((k * 0.37) % 1))); cy = int(H * (0.15 + 0.7 * ((k * 0.61) % 1)))
            r = int((120 + 60 * k) * S * (1 + 0.08 * math.sin(t * 1.3 + k)))
            c = tuple(min(255, int(v * 1.6 + 30)) for v in d)
            cv2.ellipse(frame, (cx, cy), (r, r), (t * 20 + k * 40) % 360, 0, 250, c, max(2, int(6 * S)), lineType=cv2.LINE_AA)
        return
    for px, py, sp, r in PARTS:
        y = ((py - t * sp) % 1.0) * H
        x = px * W + math.sin(t * 0.8 + py * 9) * 20 * S
        c = tuple(int(v * 0.55) for v in color)
        cv2.circle(frame, (int(x), int(y)), int(r * S), c, -1, lineType=cv2.LINE_AA)

def progress(frame, gt, color, track=(60, 60, 75)):
    bh = int(12 * S); m = int(40 * S)
    y = int(70 * S) if VERT else int(30 * S)
    cv2.rectangle(frame, (m, y), (W - m, y + bh), track, -1)
    cv2.rectangle(frame, (m, y), (m + int((W - 2 * m) * gt / TOTAL), y + bh), color, -1)

def build(sc):
    FSC[0] = 0.78 if (sc.get("img") and VERT) else 1.0
    T = ST(sc); col = T["acc"]; rgba = col + (255,)
    FG = T["fg"] + (255,); SUB = T["sub"] + (255,); SK = 1 if T["stroke"] else 0
    L = {}
    if sc["kind"] == "hook":
        big = font(330 if VERT else 300)
        L["n"] = text_img(sc["big"], big, rgba, int(10 * S) * SK)
        L["a"] = Block(sc["line"], font(110 if VERT else 96), FG, 0, WRAP, int(5 * S) * SK)
        L["b"] = Block(sc.get("sub", TX["sub"]).replace("99 %", "99\u00a0%"), font(64 if VERT else 56), SUB, 0, WRAP)
        L["c"] = Block(sc["last"], font(58 if VERT else 50), rgba, 0, WRAP)
        hs = [L["n"].shape[0], L["a"].height, L["b"].height, L["c"].height]
        gap = int(30 * S); total = sum(hs) + gap * 3
        y = (H - total) // 2
        L["ny"] = y; y += hs[0] + gap
        for k, h in zip("abc", hs[1:]):
            for i, (im, x, yy) in enumerate(L[k].items):
                L[k].items[i] = (im, x, yy + y)
            y += h + gap
    elif sc["kind"] == "gag":
        L["cap"] = Block(sc["cap"], font(100 if VERT else 86), rgba, int(210 * S) if VERT else int(110 * S), WRAP, int(6 * S))
        n_ = len(EMO_SPLIT(sc["emo"])); es = int((340 if n_ == 1 else 250 if n_ == 2 else 200) * S)
        L["emo"] = [emoji_img(e, es) for e in EMO_SPLIT(sc["emo"])]
        L["ecy"] = int(H * (0.43 if VERT else 0.5))
        L["sub"] = Block(sc["say"], font(48 if VERT else 42), FG, int(H * 0.62) if VERT else int(H * 0.74), WRAP * 0.92, int(4 * S))
        L["face"] = mascot_face(sc.get("face", "smile"))
    elif sc["kind"] == "fact":
        L["badge"] = text_img((f"#{sc['n']}" if T["badge_fg"] is None else str(sc['n'])), font(200 if VERT else 170), (rgba if T["badge_fg"] is None else T["badge_fg"] + (255,)), int(8 * S) * (SK if T["badge_fg"] is None else 0))
        L["t"] = Block(sc["title"], font(120 if VERT else 104), rgba, 0, WRAP, int(5 * S) * SK)
        L["b"] = Block(sc["body"], font(92 if VERT else 78), FG, 0, WRAP, int(4 * S) * SK)
        L["k"] = Block(sc["kicker"], font(52 if VERT else 44), SUB, 0, WRAP * 0.95)
        gap = int(36 * S)
        hs = [L["badge"].shape[0], L["t"].height, L["b"].height, L["k"].height]
        total = sum(hs) + gap * 3
        y = (H - total) // 2 + (int(60 * S) if VERT else 0)
        L["by"] = y; y += hs[0] + gap
        for k, h in zip("tbk", hs[1:]):
            L[k].items = [(im, x, yy + y) for im, x, yy in L[k].items]
            y += h + gap + (int(20 * S) if k == "b" else 0)
    elif sc["kind"] in ("vfq", "vfa"):
        L["lab"] = Block(f"{TX['vf']}  {sc['n']}/{sc.get('of', 5)}", font(58 if VERT else 50), rgba, 0, WRAP)
        L["q"] = Block(sc["text"], font(92 if VERT else 76), FG, 0, WRAP, int(4 * S) * SK)
        if sc["kind"] == "vfa":
            good = (40, 200, 90) if sc["ok"] else (235, 60, 60)
            L["stamp"] = text_img(TX["true"] if sc["ok"] else TX["false"], font(170 if VERT else 150), good + (255,), int(8 * S))
            L["e"] = Block(sc["expl"], font(64 if VERT else 54), SUB, 0, WRAP)
            L["q"] = Block(sc["text"], font(56 if VERT else 48), SUB, 0, WRAP)
            parts = [("lab", L["lab"].height), ("q", L["q"].height), ("stamp", L["stamp"].shape[0]), ("e", L["e"].height)]
        else:
            parts = [("lab", L["lab"].height), ("q", L["q"].height)]
        gap = int(44 * S); y = (H - sum(h for _, h in parts) - gap * (len(parts) - 1)) // 2 - (int(80 * S) if sc["kind"] == "vfq" else 0)
        for k, h in parts:
            if k == "stamp": L["sy"] = y
            else: L[k].items = [(im, x, yy + y) for im, x, yy in L[k].items]
            y += h + gap
        L["cy"] = y + int(60 * S)
    elif sc["kind"] in ("stitle", "line"):
        if sc["kind"] == "stitle":
            L["a"] = Block(sc.get("label", TX["story"]), font(64 if VERT else 54), rgba, 0, WRAP)
            L["b"] = Block(sc["title"], font(104 if VERT else 88), FG, 0, WRAP, int(5 * S) * SK)
        else:
            L["a"] = Block(sc.get("label") or f"{sc['n']}/{sc['of']}", font(54 if VERT else 46), rgba, 0, WRAP)
            L["b"] = Block(sc["text"], font(88 if VERT else 74), FG, 0, WRAP, int(4 * S) * SK)
        gap = int(40 * S); y = (H - L["a"].height - L["b"].height - gap) // 2
        L["a"].items = [(im, x, yy + y) for im, x, yy in L["a"].items]; y += L["a"].height + gap
        L["b"].items = [(im, x, yy + y) for im, x, yy in L["b"].items]
    elif sc["kind"] == "chapter":
        L["a"] = Block(sc.get("label", f"{TX['chap']} {sc['num']}"), font(60), SUB, 0, WRAP)
        L["b"] = Block(sc.get("ctext", TX["facts"] + sc["theme"]), font(120 if "ctext" not in sc or len(sc["ctext"]) < 30 else 96), rgba, 0, WRAP, int(5 * S) * SK)
        gap = int(30 * S); y = (H - L["a"].height - L["b"].height - gap) // 2
        L["a"].items = [(im, x, yy + y) for im, x, yy in L["a"].items]; y += L["a"].height + gap
        L["b"].items = [(im, x, yy + y) for im, x, yy in L["b"].items]
    else:
        L["a"] = Block(sc["lines"][0], font(100 if VERT else 88), FG, 0, WRAP, int(5 * S) * SK)
        L["b"] = Block(sc["lines"][1], font(66 if VERT else 56), rgba, 0, WRAP)
        L["c"] = Block(sc["lines"][2], font(66 if VERT else 56), FG, 0, WRAP)
        L["d"] = Block(TX["src"], font(44 if VERT else 38), SUB, 0, WRAP)
        L["e"] = Block(TX["slogan"], font(56 if VERT else 48), rgba, 0, WRAP, int(3 * S) * SK)
        gap = int(44 * S)
        mh = MASCOT[0].shape[0]
        hs = [L["a"].height, L["b"].height, L["c"].height, L["d"].height, L["e"].height]
        y = (H - sum(hs) - 4 * gap - mh - gap) // 2
        L["my"] = y; y += mh + gap
        for k, h in zip("abcde", hs):
            L[k].items = [(im, x, yy + y) for im, x, yy in L[k].items]
            y += h + gap
    if sc.get("img") and VERT:
        ys = []
        for k, v in L.items():
            if isinstance(v, Block): ys += [(yy, yy + im.shape[0]) for im, x, yy in v.items]
        extra = {"ny": L.get("n"), "by": L.get("badge"), "sy": L.get("stamp")}
        for k, im in extra.items():
            if k in L and im is not None: ys.append((L[k], L[k] + im.shape[0]))
        if "cy" in L: ys.append((L["cy"], L["cy"] + int(220 * S)))
        if ys:
            top, bot = CARD[1] + CARD[3] + int(40 * S), H - int(110 * S)
            lo, hi = min(a for a, b in ys), max(b for a, b in ys)
            d = int(top + max(0, (bot - top) - (hi - lo)) / 2 - lo)
            for k, v in L.items():
                if isinstance(v, Block): v.items = [(im, x, yy + d) for im, x, yy in v.items]
            for k in ("ny", "by", "sy", "cy"):
                if k in L: L[k] += d
    return L

CARD = (int(W * 0.09), int(130 * S), int(W * 0.82), int(H * 0.28))
_IMG = {}
def load_img(path, w, h, dark):
    k = (path, w, h, dark)
    if k not in _IMG:
        im = cv2.cvtColor(cv2.imread(path), cv2.COLOR_BGR2RGB)
        ih, iw = im.shape[:2]; sc_ = max(w * 1.12 / iw, h * 1.12 / ih)
        im = cv2.resize(im, (int(iw * sc_) + 2, int(ih * sc_) + 2), interpolation=cv2.INTER_AREA)
        if dark:
            g = cv2.cvtColor(im, cv2.COLOR_RGB2GRAY)
            im = cv2.merge([cv2.convertScaleAbs(g, alpha=0.88), cv2.convertScaleAbs(g, alpha=0.8), cv2.convertScaleAbs(g, alpha=0.8)])
        _IMG[k] = im
    return _IMG[k]

def kenburns(im, w, h, p, seed):
    """crop a window of the w x h aspect that slowly zooms in (p: 0..1) and drifts, resized to w x h."""
    ih, iw = im.shape[:2]; z = 1.0 + 0.1 * p
    cw, ch = int(iw / z), int(ih / z)
    cw = min(cw, int(ch * w / h)); ch = min(ch, int(cw * h / w))
    fx = 0.5 + 0.4 * math.sin(seed) * (p - 0.5); fy = 0.5 + 0.4 * math.cos(seed) * (p - 0.5)
    x0 = int((iw - cw) * fx); y0 = int((ih - ch) * fy)
    return cv2.resize(im[y0:y0 + ch, x0:x0 + cw], (w, h), interpolation=cv2.INTER_LINEAR)

def card_bg(bg, style):
    """shadow + frame for the photo card, drawn once into the scene background."""
    x, y, w, h = CARD; pad = int(12 * S)
    sh = np.zeros((H // 4, W // 4), np.float32)
    cv2.rectangle(sh, ((x - pad) // 4, (y - pad + int(16 * S)) // 4), ((x + w + pad) // 4, (y + h + pad + int(16 * S)) // 4), 1.0, -1)
    sh = cv2.resize(cv2.GaussianBlur(sh, (0, 0), 6), (W, H))[:, :, None] * 0.55
    out = (bg.astype(np.float32) * (1 - sh)).astype(np.uint8)
    frame_col = (235, 232, 225) if style != "dark" else (70, 22, 24)
    cv2.rectangle(out, (x - pad, y - pad), (x + w + pad, y + h + pad), frame_col, -1, lineType=cv2.LINE_AA)
    return out

def mascot_imgs(size, face="smile"):
    """Flashy, the channel's original mascot: a pink brain with a lightning bolt. Returns (eyes open, eyes closed) RGBA.
    face: smile | shock | laugh | meh | disgust | wink"""
    outs = []
    for closed in (False, True):
        k = 4; Z = size * k
        im = Image.new("RGBA", (Z, int(Z * 1.15)), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        cx, cy = Z // 2, int(Z * 0.62); body = (255, 128, 172, 255); dark_ = (214, 78, 130, 255)
        for ox, oy, r in ((-0.26, -0.08, 0.26), (0.26, -0.08, 0.26), (-0.12, -0.2, 0.25), (0.12, -0.2, 0.25), (0, 0.06, 0.34), (-0.3, 0.1, 0.2), (0.3, 0.1, 0.2)):
            rr = r * Z; d.ellipse([cx + ox * Z - rr, cy + oy * Z - rr, cx + ox * Z + rr, cy + oy * Z + rr], fill=body)
        for ox, oy, r, a0, a1 in ((-0.22, -0.2, 0.13, 200, 340), (0.18, -0.24, 0.12, 190, 330), (-0.32, 0.05, 0.1, 250, 30), (0.3, 0.02, 0.1, 150, 290), (0, -0.32, 0.09, 20, 160)):
            rr = r * Z; d.arc([cx + ox * Z - rr, cy + oy * Z - rr, cx + ox * Z + rr, cy + oy * Z + rr], a0, a1, fill=dark_, width=int(0.022 * Z))
        for ex in (-0.12, 0.12):
            x0 = cx + ex * Z; y0 = cy + 0.02 * Z; rw, rh = 0.075 * Z, 0.09 * Z
            if face == "shock": rw, rh = 0.09 * Z, 0.11 * Z
            if face == "laugh" or (face == "wink" and ex > 0):
                d.arc([x0 - rw, y0 - rh * 0.2, x0 + rw, y0 + rh * 1.0], 200, 340, fill=(40, 20, 40, 255), width=int(0.024 * Z)); continue
            if face in ("meh", "disgust") and not closed:
                d.ellipse([x0 - rw, y0 - rh, x0 + rw, y0 + rh], fill=(255, 255, 255, 255), outline=(40, 20, 40, 255), width=int(0.01 * Z))
                pr = 0.038 * Z; d.ellipse([x0 - pr, y0 - pr + 0.03 * Z, x0 + pr, y0 + pr + 0.03 * Z], fill=(30, 20, 40, 255))
                d.rectangle([x0 - rw - 2, y0 - rh - 2, x0 + rw + 2, y0 - 0.005 * Z], fill=body)
                d.line([x0 - rw, y0 - 0.005 * Z, x0 + rw, y0 - 0.005 * Z], fill=(40, 20, 40, 255), width=int(0.018 * Z)); continue
            if closed:
                d.arc([x0 - rw, y0 - rh * 0.3, x0 + rw, y0 + rh * 0.9], 200, 340, fill=(40, 20, 40, 255), width=int(0.02 * Z))
            else:
                d.ellipse([x0 - rw, y0 - rh, x0 + rw, y0 + rh], fill=(255, 255, 255, 255), outline=(40, 20, 40, 255), width=int(0.01 * Z))
                pr = 0.038 * Z; d.ellipse([x0 - pr + 0.01 * Z, y0 - pr + 0.015 * Z, x0 + pr + 0.01 * Z, y0 + pr + 0.015 * Z], fill=(30, 20, 40, 255))
                d.ellipse([x0 - pr * 0.3 + 0.02 * Z, y0 - pr * 0.6, x0 + pr * 0.3 + 0.02 * Z, y0], fill=(255, 255, 255, 255))
        if face == "shock":
            d.ellipse([cx - 0.06 * Z, cy + 0.13 * Z, cx + 0.06 * Z, cy + 0.27 * Z], fill=(90, 20, 50, 255))
        elif face == "laugh":
            d.chord([cx - 0.14 * Z, cy + 0.04 * Z, cx + 0.14 * Z, cy + 0.30 * Z], 0, 180, fill=(90, 20, 50, 255))
            d.chord([cx - 0.08 * Z, cy + 0.17 * Z, cx + 0.08 * Z, cy + 0.29 * Z], 0, 180, fill=(255, 110, 140, 255))
        elif face == "meh":
            d.line([cx - 0.09 * Z, cy + 0.18 * Z, cx + 0.09 * Z, cy + 0.17 * Z], fill=(90, 20, 50, 255), width=int(0.025 * Z))
        elif face == "disgust":
            pts = [(cx - 0.11 * Z + i * 0.0275 * Z, cy + 0.19 * Z + (0.02 * Z if i % 2 else -0.02 * Z)) for i in range(9)]
            d.line(pts, fill=(90, 20, 50, 255), width=int(0.022 * Z), joint="curve")
            d.ellipse([cx + 0.16 * Z, cy - 0.12 * Z, cx + 0.22 * Z, cy - 0.03 * Z], fill=(120, 200, 255, 255))
        else:
            d.arc([cx - 0.11 * Z, cy + 0.06 * Z, cx + 0.11 * Z, cy + 0.24 * Z], 20, 160, fill=(90, 20, 50, 255), width=int(0.025 * Z))
        bx, by = cx + 0.3 * Z, int(Z * 0.05)
        bolt = [(0.0, 0.0), (-0.12, 0.2), (-0.03, 0.2), (-0.1, 0.38), (0.1, 0.14), (0.01, 0.14), (0.08, 0.0)]
        d.polygon([(bx + px * Z, by + py * Z) for px, py in bolt], fill=(255, 214, 10, 255), outline=(150, 100, 0, 255), width=int(0.01 * Z))
        im = im.resize((size, int(size * 1.15)), Image.LANCZOS)
        outs.append(np.array(im))
    return outs
MASCOT = mascot_imgs(int(230 * S))
MASCOT_S = mascot_imgs(int(150 * S))

def mascot(frame, x, y, t, big=False):
    m = (MASCOT if big else MASCOT_S)[1 if (t % 3.1) < 0.12 else 0]
    bob = int(math.sin(t * 3.2) * 8 * S)
    blit(frame, m, x, y + bob, alpha=min(1, t / 0.3), scale=max(0.05, ease_back(t / 0.45)))

_FACES = {}
def mascot_face(face):
    if face not in _FACES: _FACES[face] = mascot_imgs(int(220 * S), face)
    return _FACES[face]
EMOJI_FONT = os.path.join(HERE, "fonts", "NotoColorEmoji.ttf")
def EMO_SPLIT(s):
    out, cur = [], ""
    for ch in s:
        if cur and not (ord(ch) in (0x200D, 0xFE0F) or 0x1F3FB <= ord(ch) <= 0x1F3FF or cur.endswith("\u200d")):
            out.append(cur); cur = ch
        else: cur += ch
    if cur: out.append(cur)
    return [e for e in out if e.strip()]
_EMO = {}
def emoji_img(e, size):
    k = (e, size)
    if k not in _EMO:
        f = ImageFont.truetype(EMOJI_FONT, 109)
        im = Image.new("RGBA", (160, 160), (0, 0, 0, 0)); ImageDraw.Draw(im).text((10, 10), e, font=f, embedded_color=True)
        bb = im.getbbox() or (0, 0, 1, 1); im = im.crop(bb)
        sc_ = size / max(im.size); im = im.resize((max(1, int(im.size[0] * sc_)), max(1, int(im.size[1] * sc_))), Image.LANCZOS)
        _EMO[k] = np.array(im)
    return _EMO[k]
def rot_rgba(im, ang):
    h, w = im.shape[:2]; d = int(math.hypot(w, h)) + 2
    pad = np.zeros((d, d, 4), np.uint8); pad[(d - h) // 2:(d - h) // 2 + h, (d - w) // 2:(d - w) // 2 + w] = im
    M = cv2.getRotationMatrix2D((d / 2, d / 2), ang, 1.0)
    return cv2.warpAffine(pad, M, (d, d), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
def gag_emoji(f, imgs, anim, t, dur, cy):
    n = len(imgs); gap = int(30 * S); tw = sum(i.shape[1] for i in imgs) + gap * (n - 1); x = (W - tw) // 2
    rng = random.Random(len(imgs) * 7 + len(anim))
    if anim == "rain":
        for k in range(22):
            im = imgs[k % n]; s_ = 0.35 + 0.25 * rng.random(); sp = (0.5 + rng.random()) * H * 0.55
            px = int(rng.random() * W) - im.shape[1] // 2; py = int(-im.shape[0] + ((t * sp + rng.random() * H) % (H * 1.1)))
            blit(f, rot_rgba(im, (t * 90 + k * 40) % 360) if k % 3 == 0 else im, px, py, alpha=0.7, scale=s_)
        anim = "pop"
    for i, im in enumerate(imgs):
        h, w = im.shape[:2]; ox, oy, sc_, ang, al = x, cy - h // 2, 1.0, 0.0, 1.0
        td = t - i * 0.18
        if td < 0: x += w + gap; continue
        if anim == "pop": sc_ = max(0.01, ease_back(td / 0.4)) * (1 + 0.03 * math.sin(t * 5))
        elif anim == "bounce":
            hop = abs(math.sin(td * 5.5)); oy -= int(hop * 150 * S); sc_ = 1.0
            if hop < 0.15: im = cv2.resize(im, (int(w * 1.18), int(h * 0.82))); oy += int(h * 0.18); ox -= int(w * 0.09)
        elif anim == "shake": ox += int(math.sin(td * 55) * 18 * S); oy += int(math.cos(td * 47) * 10 * S); sc_ = max(0.01, ease_back(td / 0.3))
        elif anim == "spin": ang = td * 260; sc_ = max(0.01, ease_out(td / 0.4))
        elif anim == "wobble": ang = math.sin(td * 6) * 18; sc_ = max(0.01, ease_back(td / 0.4))
        elif anim == "zoom": sc_ = 0.5 + 0.9 * ease_out(td / max(0.5, dur * 0.8))
        elif anim == "slide": ox = int(-w + (x + w) * ease_back(td / 0.6))
        elif anim == "fly": ox = int(-w + (W + w) * ((td * 0.35) % 1.3)); oy += int(math.sin(td * 4) * 120 * S); ang = math.sin(td * 4) * 20
        elif anim == "drop": oy = int(-h + (cy - h // 2 + h) * min(1, ease_back(td / 0.55)))
        elif anim == "pile":
            for k in range(min(6, int(td / 0.35) + 1)):
                blit(f, im, ox + int(((k % 3) - 1) * w * 0.55), oy + int(h * 0.5) - int(k // 3 * h * 0.6) - int(h * 0.3), scale=0.6)
            x += w + gap; continue
        if ang: im2 = rot_rgba(im, ang); ox -= (im2.shape[1] - im.shape[1]) // 2; oy -= (im2.shape[0] - im.shape[0]) // 2; im = im2
        blit(f, im, ox, oy, alpha=al, scale=sc_)
        x += w + gap

def sfx_wave(name, sr=24000):
    """Original cartoon sound effects, synthesised (no samples)."""
    rng = np.random.default_rng(len(name))
    def env(n, a=0.005, r=0.2):
        t = np.arange(n) / sr; e = np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / r); return e
    if name == "boing":
        n = int(sr * 0.6); t = np.arange(n) / sr; fr = 180 + 520 * (1 - np.exp(-t * 9)) + 40 * np.sin(2 * np.pi * 14 * t)
        y = np.sin(2 * np.pi * np.cumsum(fr) / sr) * env(n, 0.003, 0.22)
    elif name == "pop":
        n = int(sr * 0.12); t = np.arange(n) / sr; y = np.sin(2 * np.pi * (900 - 5000 * t) * t) * env(n, 0.001, 0.03)
    elif name == "whoosh":
        n = int(sr * 0.5); z = rng.standard_normal(n); k = np.ones(18) / 18; z = np.convolve(z, k, "same")
        t = np.arange(n) / sr; y = z * np.sin(np.pi * t / 0.5) ** 2 * 0.9
    elif name == "ding":
        n = int(sr * 1.0); t = np.arange(n) / sr
        y = sum(a * np.sin(2 * np.pi * f0 * t) for f0, a in ((1320, 0.6), (2640, 0.25), (3960, 0.12))) * env(n, 0.002, 0.35)
    elif name == "fart":
        n = int(sr * 0.75); t = np.arange(n) / sr
        fr = 85 + 25 * np.sin(2 * np.pi * 3 * t) + 12 * rng.standard_normal(n).cumsum() / np.sqrt(np.arange(1, n + 1)) - 30 * t
        ph = np.cumsum(fr) / sr; y = (2 * (ph % 1) - 1)
        y = np.convolve(y, np.ones(6) / 6, "same") * (0.6 + 0.4 * np.sin(2 * np.pi * 32 * t)) + 0.08 * rng.standard_normal(n)
        y *= np.minimum(1, t / 0.02) * np.minimum(1, (0.75 - t) / 0.12)
    elif name == "rimshot":
        parts = []
        for f0, dur_ in ((190, 0.16), (140, 0.18)):
            m = int(sr * dur_); tt = np.arange(m) / sr; parts.append(np.sin(2 * np.pi * f0 * tt * (1 - 0.3 * tt)) * env(m, 0.001, 0.08))
        m = int(sr * 0.7); cym = rng.standard_normal(m); cym = cym - np.convolve(cym, np.ones(4) / 4, "same"); parts.append(cym * env(m, 0.001, 0.25) * 0.7)
        y = np.concatenate(parts)
    elif name == "sad":
        segs = []
        for f0, dd in ((392, 0.32), (370, 0.32), (349, 0.32), (330, 0.9)):
            m = int(sr * dd); tt = np.arange(m) / sr; vib = 1 + 0.012 * np.sin(2 * np.pi * 6 * tt) * (tt > 0.3)
            ph = np.cumsum(f0 * vib) / sr; s_ = np.sign(np.sin(2 * np.pi * ph)) * 0.5 + np.sin(2 * np.pi * ph) * 0.5
            segs.append(np.convolve(s_, np.ones(8) / 8, "same") * np.minimum(1, tt / 0.02) * np.minimum(1, (dd - tt) / 0.05))
        y = np.concatenate(segs) * 0.7
    elif name == "slide":
        n = int(sr * 0.55); t = np.arange(n) / sr; fr = 400 + 1400 * (t / 0.55) ** 1.5; y = np.sin(2 * np.pi * np.cumsum(fr) / sr) * env(n, 0.01, 0.4)
    elif name == "splat":
        n = int(sr * 0.3); z = rng.standard_normal(n); z = np.convolve(z, np.ones(30) / 30, "same") * 4; y = z * env(n, 0.001, 0.06)
    elif name == "tada":
        segs = []
        for f0, dd in ((523, 0.12), (659, 0.12), (784, 0.5)):
            m = int(sr * dd); tt = np.arange(m) / sr; segs.append((np.sin(2 * np.pi * f0 * tt) + 0.4 * np.sin(4 * np.pi * f0 * tt)) * env(m, 0.003, 0.3))
        y = np.concatenate(segs) * 0.6
    else:
        return np.zeros(1, np.float32)
    y = y / (np.max(np.abs(y)) or 1) * 0.55
    return y.astype(np.float32)

CUR = {"style": "neon"}
def words(frame, block, t, start, per):
    st = CUR["style"]
    for i, (im, x, y) in enumerate(block.items):
        p = ease_out((t - start - i * per) / 0.25)
        if p <= 0: continue
        if st == "paper":
            blit(frame, im, x - int((1 - p) * 60 * S), y, alpha=p)
        elif st == "pop":
            blit(frame, im, x, y, alpha=p, scale=1.0 + 0.5 * (1 - ease_back((t - start - i * per) / 0.3)))
        elif st == "dark":
            j = int((1 - p) * 10 * S * math.sin((t + i) * 47))
            blit(frame, im, x + j, y, alpha=p * p)
        else:
            blit(frame, im, x, y + int((1 - p) * 30 * S), alpha=p, scale=0.85 + 0.15 * ease_back((t - start - i * per) / 0.3))

def draw(sc, L, bg, t, gt):
    f = bg.copy(); T = ST(sc); col = T["acc"]; CUR["style"] = T["name"]
    p_ = t / max(sc["dur"], 0.1)
    if sc.get("img") and not VERT:
        kb = kenburns(load_img(sc["img"], W, H, T["name"] == "dark"), W, H, p_, hash(sc["img"]) % 7)
        f = cv2.addWeighted(kb, 0.42 if T["name"] != "paper" else 0.3, f, 0.58 if T["name"] != "paper" else 0.7, 0)
        if T["name"] == "paper": f = cv2.addWeighted(f, 0.55, np.full_like(f, 245), 0.45, 0)
    particles(f, gt, sc["color"], T["name"])
    if sc.get("img") and VERT:
        x, y, w, h = CARD
        kb = kenburns(load_img(sc["img"], w, h, T["name"] == "dark"), w, h, p_, hash(sc["img"]) % 7)
        a = min(1.0, t / 0.25)
        roi = f[y:y + h, x:x + w]
        f[y:y + h, x:x + w] = cv2.addWeighted(kb, a, roi, 1 - a, 0) if a < 1 else kb
    tw = t / sc.get("pace", 1.0)
    if sc["kind"] == "hook":
        s = ease_back(t / 0.45)
        pulse = 1 + 0.04 * math.sin(t * 6)
        nw = L["n"].shape[1]
        blit(f, L["n"], (W - nw) // 2, L["ny"], alpha=min(1, t / 0.2), scale=max(0.01, s * pulse))
        words(f, L["a"], tw, 0.35, 0.12)
        words(f, L["b"], tw, 1.0, 0.07)
        words(f, L["c"], tw, 1.9, 0.08)
    elif sc["kind"] == "gag":
        gag_emoji(f, L["emo"], sc["anim"], t, sc["dur"], L["ecy"])
        words(f, L["cap"], t, 0.0, 0.08)
        n_ = max(1, len(L["sub"].items)); per = max(0.05, (sc["vlen"] * 0.92) / n_)
        for i, (im, x, y) in enumerate(L["sub"].items):
            if t >= 0.15 + i * per: blit(f, im, x, y, alpha=min(1, (t - 0.15 - i * per) / 0.08))
        fm = L["face"]; mh_, mw_ = fm[0].shape[:2]
        jump = int(-abs(math.sin(min(t, 0.5) * 2 * math.pi)) * 60 * S) if sc.get("sfx") and t < 0.5 else 0
        mx, my = W - mw_ - int(30 * S), H - mh_ - int(70 * S)
        m_ = fm[1 if (t % 2.7) < 0.12 else 0]
        blit(f, m_, mx, my + jump + int(math.sin(t * 3.5) * 6 * S), alpha=min(1, t / 0.2))
    elif sc["kind"] == "fact":
        bw = L["badge"].shape[1]
        if T["badge_bg"] is not None:
            bh_ = L["badge"].shape[0]; sc_ = max(0.01, ease_back(t / 0.4))
            cv2.circle(f, (W // 2, L["by"] + bh_ // 2 + int(6 * S)), int(max(bw, bh_) * 0.62 * sc_), T["badge_bg"], -1, lineType=cv2.LINE_AA)
        blit(f, L["badge"], (W - bw) // 2, L["by"], alpha=min(1, t / 0.15), scale=max(0.01, ease_back(t / 0.4)))
        words(f, L["t"], tw, 0.3, 0.1)
        words(f, L["b"], tw, 0.85, 0.13)
        nb = len(L["b"].items)
        words(f, L["k"], tw, 0.85 + nb * 0.13 + 0.5, 0.06)
    elif sc["kind"] == "vfq":
        words(f, L["lab"], t, 0.05, 0.05)
        words(f, L["q"], tw, 0.25, 0.1)
        cd = sc["countdown"]; t0 = sc["dur"] - cd - 0.1
        if t >= t0:
            k = min(cd, t - t0); num = max(1, int(math.ceil(cd - k)))
            r = int(110 * S); cx, cy = W // 2, L["cy"] + r
            cv2.circle(f, (cx, cy), r, T["track"][:3], max(3, int(10 * S)), lineType=cv2.LINE_AA)
            cv2.ellipse(f, (cx, cy), (r, r), -90, 0, 360 * (1 - k / cd), col, max(4, int(12 * S)), lineType=cv2.LINE_AA)
            im = text_img(str(num), font(130 if VERT else 110), T["fg"] + (255,), 0)
            blit(f, im, cx - im.shape[1] // 2, cy - im.shape[0] // 2 - int(8 * S), scale=1 + 0.25 * (1 - ease_out((k % 1) / 0.3)))
    elif sc["kind"] == "vfa":
        words(f, L["lab"], 99, 0, 0)
        words(f, L["q"], 99, 0, 0)
        sw = L["stamp"].shape[1]
        blit(f, L["stamp"], (W - sw) // 2, L["sy"], alpha=min(1, t / 0.1), scale=max(0.01, 1.6 - 0.6 * ease_back(t / 0.35)))
        words(f, L["e"], tw, 0.6, 0.08)
    elif sc["kind"] in ("stitle", "line"):
        words(f, L["a"], t, 0.05, 0.05)
        words(f, L["b"], tw, 0.2, 0.12 if sc["kind"] == "line" else 0.1)
    elif sc["kind"] == "chapter":
        words(f, L["a"], t, 0.1, 0.1)
        words(f, L["b"], t, 0.4, 0.12)
    else:
        mascot(f, (W - MASCOT[0].shape[1]) // 2, L["my"], t, big=True)
        words(f, L["a"], t, 0.3, 0.1)
        words(f, L["b"], t, 1.1, 0.1)
        words(f, L["c"], t, 1.7, 0.1)
        words(f, L["d"], t, 2.2, 0.06)
        words(f, L["e"], t, 2.6, 0.08)
    if sc["kind"] == "hook":
        mw = MASCOT_S[0].shape[1]
        if sc.get("img") and VERT:
            mascot(f, CARD[0] + CARD[2] - mw + int(30 * S), CARD[1] + CARD[3] - MASCOT_S[0].shape[0] // 2, max(0, t - 0.6))
        else:
            mascot(f, W - mw - int(40 * S), H - MASCOT_S[0].shape[0] - int(60 * S), max(0, t - 0.6))
    if t < 0.25 and T["name"] != "paper":
        z = 1 + 0.05 * (1 - ease_out(t / 0.25))
        M = cv2.getRotationMatrix2D((W / 2, H / 2), 0, z); f = cv2.warpAffine(f, M, (W, H), borderMode=cv2.BORDER_REFLECT)
    if T["name"] == "dark":
        ph = (gt * 0.9) % 7.0
        if 3.0 < ph < 3.12 or 3.2 < ph < 3.26: f = cv2.convertScaleAbs(f, alpha=0.62)
    progress(f, gt, col, T["track"])
    # fade in / out at scene edges
    edge = min(t / 0.12, (sc["dur"] - t) / 0.12, 1)
    if edge < 1:
        e = max(0.0, edge)
        f = cv2.addWeighted(f, e, np.full_like(f, T["fade"]), 1 - e, 0)
    return f

os.makedirs(OUT, exist_ok=True)
gt0 = 0.0
files = []
ONLY = os.environ.get("ONLY")
for si, sc in enumerate(SCENES):
    if ONLY is not None and si != int(ONLY) and not STILLS:
        files.append(f"{OUT}/scene{si}.mp4"); gt0 += sc["dur"]; continue
    bg = background(sc["color"], sc.get("style", "neon")); L = build(sc)
    if sc.get("img") and VERT: bg = card_bg(bg, sc.get("style", "neon"))
    if STILLS:
        for frac in (0.95,):
            t = sc["dur"] * frac
            if si % max(1, len(SCENES) // 12) == 0 or si < 3: cv2.imwrite(f"{OUT}/still_{si}.jpg", cv2.cvtColor(draw(sc, L, bg, t, gt0 + t), cv2.COLOR_RGB2BGR))
        gt0 += sc["dur"]; continue
    tmp = f"{OUT}/scene{si}.tmp.mp4"; fin = f"{OUT}/scene{si}.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "20", "-pix_fmt", "yuv420p", tmp], stdin=subprocess.PIPE)
    for fi in range(int(round(sc["dur"] * FPS))):
        t = fi / FPS
        p.stdin.write(draw(sc, L, bg, t, gt0 + t).tobytes())
    p.stdin.close()
    if p.wait() == 0: os.rename(tmp, fin)
    files.append(fin); gt0 += sc["dur"]

if not STILLS:
    with open(f"{OUT}/list.txt", "w") as fh:
        for fn in files: fh.write(f"file '{os.path.abspath(fn)}'\n")
    json.dump([s["dur"] for s in SCENES], open(f"{OUT}/durs.json", "w"))
    json.dump([s["dur"] for s in SCENES], open(OUTFILE + ".durs.json", "w"))
    # voice track: each scene's clip starts 0.15 s into the scene
    voice = np.zeros(int(24000 * (TOTAL + 1)), np.float32); t0 = 0.0
    for sc in SCENES:
        with wave.open(sc["vpath"]) as wf:
            a = np.frombuffer(wf.readframes(wf.getnframes()), np.int16).astype(np.float32) / 32767
        st = int(24000 * (t0 + 0.15)); voice[st:st + len(a)] += a[:len(voice) - st]
        if sc.get("sfx"):
            fx = sfx_wave(sc["sfx"]); s2 = int(24000 * (t0 + 0.02)); voice[s2:s2 + len(fx)] += fx[:len(voice) - s2]
        t0 += sc["dur"]
    pk = np.max(np.abs(voice)) or 1.0; voice = voice / pk * 0.89
    with wave.open(f"{OUT}/voice.wav", "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(24000); wf.writeframes((voice * 32767).astype(np.int16).tobytes())
    subprocess.run([sys.executable, os.path.join(HERE, "music.py"), f"{OUT}/durs.json", str(IDX + (5 if KIND == "vf" else 7 if KIND == "story" else 3 if KIND == "parody" else 0)), f"{OUT}/music.wav", "dark" if KIND in ("creepy", "mystery", "ccompil", "mcompil") or STYLE == "dark" else "energy" if KIND in ("foot", "gaming", "fcompil", "gcompil") else "pop"], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", f"{OUT}/list.txt", "-c", "copy", f"{OUT}/silent.mp4"], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", f"{OUT}/silent.mp4", "-i", f"{OUT}/voice.wav", "-i", f"{OUT}/music.wav",
                    "-filter_complex", "[1:a]aresample=44100,asplit=2[v1][v2];[2:a]volume=0.30[m];[m][v1]sidechaincompress=threshold=0.03:ratio=10:attack=20:release=400[md];[md][v2]amix=inputs=2:normalize=0,alimiter=limit=0.95[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", OUTFILE + ".tmp.mp4"], check=True)
    os.replace(OUTFILE + ".tmp.mp4", OUTFILE)
    print(f"OK {OUTFILE} {TOTAL:.1f}s")
