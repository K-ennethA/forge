"""blender -b --python astra_exp2_measure.py -- <render_dir> <out.json>
Tabard display luminance/saturation before vs after (lit passes) and unlit change outside the tabard footprint."""
import bpy, sys, json, numpy as np
from numpy.lib.stride_tricks import sliding_window_view as sw
a = sys.argv[sys.argv.index("--") + 1:]; R, OUT = a[0], a[1]
VIEWS = ["front", "side", "back", "q34", "dd_close", "dd_full", "conquest_top", "conquest_px"]
def load(p):
    im = bpy.data.images.load(p); w, h = im.size; x = np.array(im.pixels[:], np.float32).reshape(h, w, 4)[..., :3]; bpy.data.images.remove(im); return x
res = {}
for v in VIEWS:
    m = load("%s/mask_unlit_%s.png" % (R, v))[..., 0]; core = m > 0.5; foot = m > 0.001
    r = 2 if v != "conquest_px" else 1; dil = sw(np.pad(foot, r), (2 * r + 1, 2 * r + 1)).max(axis=(2, 3))
    rec = {"tabard_px": int(core.sum())}
    b = load("%s/before_unlit_%s.png" % (R, v)); af = load("%s/after_unlit_%s.png" % (R, v)); d = np.abs(af - b).max(-1)
    rec["unlit_outside_max"] = round(float(d[~dil].max()), 4); rec["unlit_outside_px_gt1pct"] = int((d[~dil] > 0.01).sum())
    if core.sum() >= 20:
        for p in ("studio", "game"):
            for tag in ("before", "after"):
                x = load("%s/%s_%s_%s.png" % (R, tag, p, v))[core]; L = x @ [0.2126, 0.7152, 0.0722]; mx = x.max(-1)
                rec["%s_%s" % (p, tag)] = {"L50": round(float(np.median(L)), 4), "S50": round(float(np.median((mx - x.min(-1)) / np.maximum(mx, 1e-6))), 3)}
            bb, aa = rec[p + "_before"], rec[p + "_after"]
            rec[p + "_dL"] = round(aa["L50"] / bb["L50"] - 1, 3); rec[p + "_dS"] = round(aa["S50"] / bb["S50"] - 1, 3)
    res[v] = rec
json.dump(res, open(OUT, "w"), indent=1)
for v, r_ in res.items(): print("M", v, {k: r_[k] for k in r_ if k in ("tabard_px", "unlit_outside_max", "unlit_outside_px_gt1pct", "studio_dL", "studio_dS", "game_dL", "game_dS")})
