"""Re-render a shard of gen/revoice_fr.json with the user's cloned voice. Usage: revoice.py SHARD NSHARDS"""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
k, n = int(sys.argv[1]), int(sys.argv[2])
items = json.load(open(os.path.join(HERE, "revoice_fr.json")))
comp = [i for i in items if "compil" in i["kind"]]; shorts = [i for i in items if "compil" not in i["kind"]]
nc = len(comp)
mine = [comp[k]] if k < nc else shorts[k - nc::n - nc]
bad = 0
for it in mine:
    out = os.path.join(ROOT, "out", it["file"]); os.makedirs(os.path.dirname(out), exist_ok=True)
    r = subprocess.run([sys.executable, os.path.join(HERE, "render.py"), "fr", it["kind"], str(it["idx"]), "male", out], capture_output=True, text=True)
    print(it["file"], r.returncode, r.stderr[-1500:], flush=True)
    subprocess.run(["rm", "-rf", out + ".parts"])
    bad += r.returncode != 0
sys.exit(1 if bad else 0)
