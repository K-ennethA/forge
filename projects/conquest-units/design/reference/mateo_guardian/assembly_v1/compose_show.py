"""python compose_show.py <tag>: panel = sheet-vs-model (sheet front/side/back over sheet-framed model views) and the
show image (sheet | model front / q34 / back / head close-up)."""
import sys
from PIL import Image, ImageDraw
T = sys.argv[1]; SH = Image.open("../../mateo_guardian-character-sheet.png").convert("RGB")
AX = [("front", 312.5), ("side", 873), ("back", 1460.5)]; W = 440
top = Image.new("RGB", (3 * W, 887 * 2), (40, 40, 40))
for i, (n, ax) in enumerate(AX):
    top.paste(SH.crop((int(ax - W / 2), 0, int(ax - W / 2) + W, 887)), (i * W, 0))
    top.paste(Image.open("show/%s_%s.png" % (T, n)).convert("RGB"), (i * W, 887))
d = ImageDraw.Draw(top)
for y in range(0, 887 * 2, 887): d.line([(0, y + 846), (3 * W, y + 846)], fill=(255, 60, 60))
top.save("show/%s_sheet_vs_model.png" % T)
# show image
h = 900; s = SH.resize((int(SH.width * h / SH.height), h))
tiles = [Image.open("show/%s_t_%d.png" % (T, v)).convert("RGB").resize((h // 2, h // 2)) for v in (0, 1, 2)]
hc = Image.open("show/%s_head.png" % T).convert("RGB").resize((h // 2, h // 2))
out = Image.new("RGB", (s.width + h, h), (40, 40, 40)); out.paste(s, (0, 0))
for i, t in enumerate(tiles + [hc]): out.paste(t, (s.width + (i % 2) * (h // 2), (i // 2) * (h // 2)))
out.save("show/%s_show.png" % T); print("ok")
