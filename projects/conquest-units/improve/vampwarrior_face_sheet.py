# vampwarrior face v3: contact sheets from renders (service venv). python vampwarrior_face_sheet.py <render_dir> <tag> <out.png> <names...>
import sys, os
from PIL import Image, ImageDraw
d, tag, out = sys.argv[1], sys.argv[2], sys.argv[3]
names = sys.argv[4:]
ims = [Image.open(os.path.join(d, "%s_%s.png" % (tag, n))).convert("RGB") for n in names]
h = 520
ims = [im.resize((int(im.width * h / im.height), h)) for im in ims]
W = sum(im.width for im in ims)
S = Image.new("RGB", (W, h + 22), (20, 20, 22)); x = 0
dr = ImageDraw.Draw(S)
for n, im in zip(names, ims):
    S.paste(im, (x, 22)); dr.text((x + 4, 4), n, fill=(230, 220, 120)); x += im.width
S.save(out)
