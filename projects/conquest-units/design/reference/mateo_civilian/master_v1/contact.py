import sys, os
from PIL import Image, ImageDraw
d = sys.argv[1]; seeds = sys.argv[2].split(","); cols = sys.argv[3].split(","); out = sys.argv[4]; S = int(sys.argv[5]) if len(sys.argv) > 5 else 360
W = Image.new("RGB", (S * len(cols), (S + 18) * len(seeds)), (30, 30, 30)); dr = ImageDraw.Draw(W)
for r, s in enumerate(seeds):
    for c, col in enumerate(cols):
        p = os.path.join(d, "%s_%s.png" % (s, col))
        if os.path.exists(p): W.paste(Image.open(p).convert("RGB").resize((S, S)), (c * S, r * (S + 18) + 18))
        dr.text((c * S + 4, r * (S + 18) + 3), "%s %s" % (s, col), fill=(230, 230, 230))
W.save(out)
