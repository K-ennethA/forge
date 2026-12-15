"""vampwarrior_rig_s4_despeckle.py (venv python) : clean the game normal maps (textures/<part>_normal.png) in place.

Codex review 1: white pinprick specks on the game mesh (back cape, hair), absent on the master and gone with the normal maps
unplugged (work test sp_sheet). They are isolated texels whose tangent-space normal is invalid or wildly tilted (gutter /
mis-hit texels sampled through the decimated UVs). Rule: decode n = 2c - 1; a texel is bad when |n| is far from 1, n_z < 0.2,
or it is > 45 deg from its 5x5 median; bad texels take the (renormalised) median. The raw map is kept as *_normal_raw.png.
Writes work/s4_despeckle.json (bad-texel counts)."""
import os, sys, json
import numpy as np
from PIL import Image
from scipy import ndimage
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_rig_common as C

TEX = C.OUT + "/textures"
MAX_TILT = 60.0     # deg
rep = {}
for part in ("body", "cape", "head", "hair"):
    p = TEX + "/%s_normal.png" % part
    raw = TEX + "/%s_normal_raw.png" % part
    if not os.path.exists(p):
        continue
    # s3 rewrites <part>_normal.png every run; keep the newest raw copy
    if not os.path.exists(raw) or os.path.getmtime(p) > os.path.getmtime(raw):
        Image.open(p).save(raw)
    a = np.asarray(Image.open(raw).convert("RGB")).astype(np.float32) / 255.0
    n = a * 2 - 1
    ln = np.linalg.norm(n, axis=2)
    med = np.stack([ndimage.median_filter(n[..., k], size=5) for k in range(3)], 2)
    med /= np.maximum(np.linalg.norm(med, axis=2, keepdims=True), 1e-6)
    nn = n / np.maximum(ln[..., None], 1e-6)
    ang = np.degrees(np.arccos(np.clip((nn * med).sum(2), -1, 1)))
    bad = (ln < 0.6) | (ln > 1.4) | (nn[..., 2] < 0.2) | (ang > 45)
    out = np.where(bad[..., None], med, nn)
    out[..., 2] = np.maximum(out[..., 2], 0.05)
    out /= np.linalg.norm(out, axis=2, keepdims=True)
    # tilt clamp: no texel more than MAX_TILT from the surface normal. The steep texels are the specular pinpricks
    # (render test: the specks vanish with specular off, i.e. they are highlights on near-grazing mapped normals)
    zmin = np.cos(np.radians(MAX_TILT))
    steep = out[..., 2] < zmin
    xy = out[..., :2]; r = np.maximum(np.linalg.norm(xy, axis=2, keepdims=True), 1e-6)
    s_ = np.sqrt(1 - zmin * zmin)
    out = np.where(steep[..., None], np.concatenate([xy / r * s_, np.full(r.shape, zmin)], 2), out)
    Image.fromarray(np.clip((out + 1) * 127.5 + 0.5, 0, 255).astype(np.uint8)).save(p)
    rep[part] = {"bad_texels": int(bad.sum()), "bad_share": round(float(bad.mean()), 5), "tilt_clamped_share": round(float(steep.mean()), 4),
                 "max_tilt_deg": MAX_TILT}
    print(part, rep[part], flush=True)
C.jsave(C.WORK + "/s4_despeckle.json", rep)
