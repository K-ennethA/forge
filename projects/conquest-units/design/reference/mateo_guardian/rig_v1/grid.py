"""image grid (service python -P): grid.py <out.png> <cols> <width> <img> [<img> ...]  (labels = file stems)"""
import sys, os
from PIL import Image, ImageDraw
out, cols, w = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]); fs = sys.argv[4:]
ims = [Image.open(f).convert("RGB") for f in fs]; h = int(w * ims[0].height / ims[0].width)
S = Image.new("RGB", (cols * w, ((len(ims) + cols - 1) // cols) * h), (20, 20, 20))
for i, (f, im) in enumerate(zip(fs, ims)):
    x, y = (i % cols) * w, (i // cols) * h; S.paste(im.resize((w, h)), (x, y)); ImageDraw.Draw(S).text((x + 5, y + 5), os.path.basename(f)[:-4], fill=(255, 230, 0))
S.save(out); print("GRID", out, S.size)
