import sys
from PIL import Image
pre, n, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]; s = int(sys.argv[4]) if len(sys.argv) > 4 else 450
ims = [Image.open("%s_%d.png" % (pre, i)).resize((s, s)) for i in range(n)]
o = Image.new("RGB", (s * n, s))
for i, im in enumerate(ims): o.paste(im, (s * i, 0))
o.save(out)
