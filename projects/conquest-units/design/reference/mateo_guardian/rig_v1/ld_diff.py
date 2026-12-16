"""mean / p99 pixel difference between two look-dev tags (service python -P): ld_diff.py <dir> <tagA> <tagB> [pass]"""
import sys, glob, os, json, numpy as np
from PIL import Image
D, A, Bt = sys.argv[1:4]; ps = sys.argv[4] if len(sys.argv) > 4 else "studio"; out = {}
for f in sorted(glob.glob(f"{D}/{A}_{ps}_*.png")):
    v = os.path.basename(f)[len(A) + len(ps) + 2:-4]; g = f"{D}/{Bt}_{ps}_{v}.png"
    a = np.asarray(Image.open(f).convert("RGB"), float); b = np.asarray(Image.open(g).convert("RGB"), float); d = np.abs(a - b).mean(2)
    fg = (np.abs(a - a[2, 2]).sum(2) > 6) | (np.abs(b - b[2, 2]).sum(2) > 6)
    out[v] = {"mean_all": round(d.mean(), 3), "mean_fg": round(d[fg].mean(), 2), "p99_fg": round(float(np.percentile(d[fg], 99)), 1)}
print(json.dumps(out, indent=0)); print("MEAN", round(np.mean([x["mean_all"] for x in out.values()]), 3), "FG", round(np.mean([x["mean_fg"] for x in out.values()]), 2))
