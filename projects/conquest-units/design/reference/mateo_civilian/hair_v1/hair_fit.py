"""python -P hair_fit.py <hair_v1_dir> <seed> : register the raw Pixal3D hair (uniform scale + translation, no rotation) to the
hair silhouettes drawn over the head underlay in the known ortho cameras (sheets_r1/reg_haironly_*: 1024 px, ortho 0.40 m,
centre z 0.17; front: x right, side_left (camera at +X): +Y right, back: -X right). Score = mean IoU of the projected hair
(rasterised triangles) vs the masks. Writes fit_s<seed>.json (matrix) + fit_s<seed>.png (overlay)."""
import sys, os, json, numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd
from scipy.optimize import minimize
d, seed = sys.argv[1], int(sys.argv[2]); N, PPU, CZ = 1024, 1024 / 0.40, 0.17
D = np.load(os.path.join(d, "raw_s%d.npz" % seed)); V, F = D["V"], D["F"]
masks = {}
for v in ("front", "side_left", "back"):
    a = np.asarray(Image.open(os.path.join(d, "sheets_r1", "reg_haironly_%s.png" % v)).convert("RGB")).astype(int)
    masks[v] = nd.binary_fill_holes(nd.binary_opening(np.abs(a - 128).sum(-1) > 30, iterations=1))
def proj(P, v):
    if v == "front": u = P[:, 0]
    elif v == "back": u = -P[:, 0]
    else: u = P[:, 1]
    return np.stack([N / 2 + u * PPU, N / 2 - (P[:, 2] - CZ) * PPU], -1)
S = 256; k = N // S   # score at 256 px for speed
def raster(P, v, size=S):
    q = proj(P, v) / (N / size); im = Image.new("L", (size, size), 0); dr = ImageDraw.Draw(im)
    for t in F[::3]: dr.polygon([tuple(q[i]) for i in t], fill=255)
    return np.asarray(im) > 0
small = {v: np.asarray(Image.fromarray(m.astype(np.uint8) * 255).resize((S, S), Image.BILINEAR)) > 127 for v, m in masks.items()}
def apply(x): s, tx, ty, tz = x; return V * s + np.array([tx, ty, tz])
def score(x, size=S, ms=None):
    ms = ms or small; r = []
    for v in ("front", "side_left", "back"):
        m = raster(apply(x), v, size); r.append((m & ms[v]).sum() / max((m | ms[v]).sum(), 1))
    return np.array(r)
# initial: bbox match (front gives x + z, side gives y)
def mb(m):
    ys, xs = np.nonzero(m); return xs.min(), xs.max(), ys.min(), ys.max()
fx0, fx1, fy0, fy1 = mb(masks["front"]); sx0, sx1, _, _ = mb(masks["side_left"])
z_top, z_bot = CZ + (N / 2 - fy0) / PPU, CZ + (N / 2 - fy1) / PPU
lo, hi = V.min(0), V.max(0)
s0 = (z_top - z_bot) / (hi[2] - lo[2])
x0 = np.array([s0, ((fx0 + fx1) / 2 - N / 2) / PPU - s0 * (lo[0] + hi[0]) / 2, ((sx0 + sx1) / 2 - N / 2) / PPU - s0 * (lo[1] + hi[1]) / 2, z_top - s0 * hi[2]])
print("INIT", x0.round(4).tolist(), "IoU", score(x0).round(3).tolist(), flush=True)
best = (score(x0).mean(), x0)
for it in range(3):   # coordinate grid refinement
    for i, step in ((0, 0.02 * best[1][0] / (2 ** it)), (1, 0.004 / 2 ** it), (2, 0.004 / 2 ** it), (3, 0.004 / 2 ** it)):
        for dlt in (-2, -1, 1, 2):
            x = best[1].copy(); x[i] += dlt * step; sc = score(x).mean()
            if sc > best[0]: best = (sc, x)
    print("ITER", it, "IoU %.4f" % best[0], best[1].round(4).tolist(), flush=True)
x = best[1]; full = score(x, N, masks)
print("FIT seed", seed, "per-view IoU (front, side, back)", full.round(3).tolist(), "mean %.3f" % full.mean())
M = np.eye(4); M[:3, :3] *= x[0]; M[:3, 3] = x[1:]
json.dump({"matrix": M.tolist(), "iou": full.tolist(), "x": x.tolist()}, open(os.path.join(d, "fit_s%d.json" % seed), "w"), indent=1)
row = []
for v in ("front", "side_left", "back"):
    m = raster(apply(x), v, N); u = np.asarray(Image.open(os.path.join(d, "underlay", "tex_%s.png" % v)).convert("RGB")).copy()
    u[masks[v] & ~m] = [255, 60, 60]; u[m & ~masks[v]] = [60, 120, 255]; u[m & masks[v]] = (u[m & masks[v]] * 0.4 + np.array([30, 30, 30]) * 0.6)
    row.append(Image.fromarray(u.astype(np.uint8)).resize((512, 512)))
c = Image.new("RGB", (1536, 512)); [c.paste(r, (i * 512, 0)) for i, r in enumerate(row)]; c.save(os.path.join(d, "fit_s%d.png" % seed))
