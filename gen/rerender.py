"""Render a shard of gen/rerender_list.json. Usage: rerender.py SHARD NSHARDS LANG"""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
k, n, lang = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
items = [i for i in json.load(open(os.path.join(HERE, "rerender_list.json"))) if i["lang"] == lang][k::n]
bad = 0
for it in items:
    out = os.path.join(ROOT, "out", it["file"]); os.makedirs(os.path.dirname(out), exist_ok=True)
    voice = it.get("voice", "male")
    r = subprocess.run([sys.executable, os.path.join(HERE, "render.py"), lang, it["kind"], str(it["idx"]), voice, out], capture_output=True, text=True)
    print(it["file"], r.returncode, r.stderr[-1500:], flush=True)
    subprocess.run(["rm", "-rf", out + ".parts"]); bad += r.returncode != 0
sys.exit(1 if bad else 0)
