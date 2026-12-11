"""Join every samples-*/<name>.wav into one video with a numbered title card per voice."""
import sys, os, glob, subprocess, json
from PIL import Image, ImageDraw, ImageFont
src, out = sys.argv[1], sys.argv[2]
os.makedirs(os.path.dirname(out), exist_ok=True)
font = ImageFont.truetype(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fonts", "Poppins-Bold.ttf"), 90)
small = ImageFont.truetype(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fonts", "Poppins-Bold.ttf"), 44)
wavs = sorted(glob.glob(f"{src}/*/*.wav")); parts = []; names = []
for i, w in enumerate(wavs):
    name = os.path.basename(w)[:-4]; names.append(f"Voix {i + 1} = {name}")
    img = Image.new("RGB", (1080, 1080), (20, 16, 40)); d = ImageDraw.Draw(img)
    d.text((540, 470), f"VOIX {i + 1}", font=font, fill=(255, 214, 10), anchor="mm")
    d.text((540, 590), name, font=small, fill=(220, 220, 235), anchor="mm")
    img.save(f"/tmp/c{i}.png"); p = f"/tmp/c{i}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", f"/tmp/c{i}.png", "-i", w, "-c:v", "libx264", "-tune", "stillimage",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", "-shortest", p], check=True)
    parts.append(p)
open("/tmp/l.txt", "w").write("".join(f"file '{p}'\n" for p in parts))
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "/tmp/l.txt", "-c", "copy", out], check=True)
open(out.replace(".mp4", ".txt"), "w").write("\n".join(names) + "\n")
print("\n".join(names))
