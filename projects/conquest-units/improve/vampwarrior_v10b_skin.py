"""vampwarrior_v10b_skin.py -- <spec.json> (venv python) : recolour ALL exposed body skin to the head's skin tone (artist: "the legs should be
colored the same as the face"). Input = the ORIGINAL body base colour (the clean body glb's, i.e. the raw texture; v10's neck colour band is
not used), output = a new base colour png for the master and the Conquest body (same UVs, same image).
1. head skin colour: the head texture sampled at the UVs of head vertices in the cheeks (s = 0.05..0.07 H above the neck ring, front half,
   lateral) and the neck (s = 0.004..0.025 H); bright-skin texels only (drops eyes / lips / brows); median in linear RGB.
2. skin membership per texel by colour (soft, smooth in colour space so mixed edge texels get a matching partial weight): peach hue window,
   saturation window, value floor (shadowed skin included, armour = low saturation, the red lining = red hue, all excluded);
3. geometry: a face is skin when its corner + centre samples are mostly BRIGHT skin; skin faces + spec.rings (1) of neighbours are rasterised into UV
   space (+ spec.pad px for the island padding, blurred 1 px): texels outside that mask are never touched (skin-coloured specks on armour).
4. remap (spec.mode "chroma", default): in LINEAR RGB, c' = Y(c) * (Y_head / Y_body) * head / Y_head: the luminance (the painted
   shading) is kept, scaled so the body skin median matches the head, and the chromaticity becomes the head's, so the old peach's warm /
   pink variations (shadowed neck, knees) do not survive as a tone difference. Linear in c, so a texel that is a mix of skin and
   near-neutral dark armour maps to the same mix of the new skin and the armour (no halo). (mode "gain": per-channel gain only.)
   out = lerp(c, c', alpha), alpha = membership x geometry mask.
spec: {"body_glb", "head_glb", "placement", "ring_tables": npz (ctr, zh) , "out_png", "report", "swatch_png", "pad": 4}"""
import sys, os, io, json, numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_v10b_glb import Glb, to_blender
SP = json.load(open(sys.argv[1])); REP = {}
Image.MAX_IMAGE_PIXELS = None


def s2l(c):
    c = np.asarray(c, np.float64); return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def l2s(c):
    c = np.clip(c, 0, 1); return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def lab(c):
    l = s2l(c); M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    X = l @ M.T / np.array([0.95047, 1.0, 1.08883]); f = np.where(X > 0.008856, np.cbrt(X), 7.787 * X + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def tex(g, mat):
    return np.asarray(Image.open(io.BytesIO(g.image_bytes(g.image_index_of_material(mat)))).convert("RGB")).astype(np.float32) / 255.0


def sample(T, uv):
    Hh, W = T.shape[:2]; x = np.clip((uv[:, 0] % 1) * W, 0, W - 1).astype(int); y = np.clip((uv[:, 1] % 1) * Hh, 0, Hh - 1).astype(int)
    return T[y, x]          # glTF uv: v down from the top row = image row


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)


def membership(C, v0=0.18, v1=0.32):
    """soft skin membership of sRGB colours (..., 3); value ramp v0..v1 (the painted skin is bright: v ~0.8-1, the warm dark armour v < 0.2)"""
    r, g, b = C[..., 0], C[..., 1], C[..., 2]; mx = C.max(-1); mn = C.min(-1); ch = mx - mn
    sat = ch / np.maximum(mx, 1e-6)
    hue = np.degrees(np.arctan2(np.sqrt(3) * (g - b), 2 * r - g - b)) % 360      # 0 = red, 60 = yellow
    m_h = smoothstep(4, 14, hue) * (1 - smoothstep(42, 55, hue))
    m_s = smoothstep(0.05, 0.12, sat) * (1 - smoothstep(0.6, 0.75, sat))
    m_v = smoothstep(v0, v1, mx)
    return m_h * m_s * m_v


# ---- head skin colour
P = json.load(open(SP["placement"])); H = P["body_H"]; M = np.array(P["matrix"])
tb = np.load(SP["ring_tables"]); ctr = tb["ctr"]; zh = float(tb["zh"])
gh = Glb(SP["head_glb"]); pr = gh.prim(0)
PH = to_blender(gh.acc(pr["attributes"]["POSITION"])) @ M[:3, :3].T + M[:3, 3]; UH = gh.acc(pr["attributes"]["TEXCOORD_0"]).astype(np.float64)
TH = tex(gh, pr["material"])
s = (PH[:, 2] - zh) / H; dx = PH[:, 0] - ctr[0]; dy = PH[:, 1] - ctr[1]
xw = np.percentile(np.abs(dx[(s > 0.05) & (s < 0.07)]), 98)
cheek = (s > 0.05) & (s < 0.07) & (dy < -0.4 * xw) & (np.abs(dx) > 0.35 * xw) & (np.abs(dx) < 0.85 * xw)
neck = (s > 0.004) & (s < 0.025)
heads = {}
for nm, sel in (("cheek", cheek), ("neck", neck)):
    C = sample(TH, UH[sel]); L = lab(C)[:, 0]; C = C[(L > np.percentile(L, 30)) & (L < np.percentile(L, 97))]
    heads[nm] = np.median(s2l(C), 0); REP["head_%s_srgb" % nm] = (l2s(heads[nm]) * 255).round(1).tolist(); REP["head_%s_n" % nm] = int(len(C))
head_lin = (heads["cheek"] + heads["neck"]) / 2; REP["head_target_srgb"] = (l2s(head_lin) * 255).round(1).tolist()

# ---- body
gb = Glb(SP["body_glb"]); prb = gb.prim(0); mat = prb["material"]
TB = tex(gb, mat); Hh, W = TB.shape[:2]
UB = gb.acc(prb["attributes"]["TEXCOORD_0"]).astype(np.float64); FB = gb.acc(prb["indices"]).astype(np.int64).reshape(-1, 3)
mem = membership(TB)
bright = membership(TB, 0.6, 0.75)          # face test: bright painted skin only
# per face skin fraction (3 corners + centre)
cs = [bright[np.clip((UB[FB[:, k], 1] % 1) * Hh, 0, Hh - 1).astype(int), np.clip((UB[FB[:, k], 0] % 1) * W, 0, W - 1).astype(int)] for k in range(3)]
cu = UB[FB].mean(1); cs.append(bright[np.clip((cu[:, 1] % 1) * Hh, 0, Hh - 1).astype(int), np.clip((cu[:, 0] % 1) * W, 0, W - 1).astype(int)])
frac = np.mean(cs, 0); skin_f = frac > 0.5
# 2 rings of neighbours (welded by position)
PB = gb.acc(prb["attributes"]["POSITION"]); k = np.round(PB * 1e6).astype(np.int64); _, inv = np.unique(k, axis=0, return_inverse=True); inv = inv.ravel()
FV = inv[FB]
for _ in range(int(SP.get("rings", 1))):
    vs = np.zeros(inv.max() + 1, bool); vs[FV[skin_f].ravel()] = True; skin_f = vs[FV].any(1)
REP["skin_faces"] = int(skin_f.sum()); REP["faces"] = int(len(FB))
G = Image.new("L", (W, Hh), 0); dr = ImageDraw.Draw(G)
for f in np.nonzero(skin_f)[0]:
    uv = UB[FB[f]]; dr.polygon([(float(u[0] % 1 * W) if u[0] != 1 else W, float(u[1] % 1 * Hh) if u[1] != 1 else Hh) for u in uv], fill=255)
pad = int(SP.get("pad", 4))
G = G.filter(ImageFilter.MaxFilter(2 * pad + 1)).filter(ImageFilter.GaussianBlur(1.0))
Gm = np.asarray(G).astype(np.float32) / 255.0
alpha = (mem * Gm)[..., None]
core = (alpha[..., 0] > 0.9) & (TB.max(-1) > 0.75)
body_lin = np.median(s2l(TB[core]), 0); REP["body_skin_before_srgb"] = (l2s(body_lin) * 255).round(1).tolist(); REP["skin_texels_core"] = int(core.sum())
gain = head_lin / body_lin; REP["gain_linear_rgb"] = gain.round(4).tolist()
L = s2l(TB)
if SP.get("mode", "chroma") == "gain":
    NEW = L * gain
else:
    # luminance keeps the painted shading (scaled so the body median = the head's), the chromaticity becomes the head's: the warm /
    # pink variations of the old peach skin (shadowed neck, knees) do not survive as a different tone
    wY = np.array([0.2126, 0.7152, 0.0722]); Yh = head_lin @ wY; Yb = body_lin @ wY
    NEW = (L @ wY)[..., None] * (Yh / Yb) * (head_lin / Yh)
REP["remap_mode"] = SP.get("mode", "chroma")
OUT = l2s(L * (1 - alpha) + np.clip(NEW, 0, 1) * alpha)
after_lin = np.median(s2l(OUT[core]), 0); REP["body_skin_after_srgb"] = (l2s(after_lin) * 255).round(1).tolist()
d_before = float(np.linalg.norm(lab(l2s(body_lin)) - lab(l2s(head_lin)))); d_after = float(np.linalg.norm(lab(l2s(after_lin)) - lab(l2s(head_lin))))
REP["deltaE76_head_vs_body_before"] = round(d_before, 2); REP["deltaE76_head_vs_body_after"] = round(d_after, 2)
changed = np.abs(OUT - TB).max(-1) > 1.5 / 255; REP["texels_changed"] = int(changed.sum()); REP["texels_changed_outside_mask"] = int((changed & (Gm == 0)).sum())
Image.fromarray((OUT * 255 + 0.5).clip(0, 255).astype(np.uint8)).save(SP["out_png"], optimize=False, compress_level=6)
Image.fromarray((alpha[..., 0] * 255).astype(np.uint8)).resize((1024, 1024)).save(os.path.splitext(SP["out_png"])[0] + "_alpha_1k.png")
# swatch: head cheek | head neck | body before | body after
sw = Image.new("RGB", (800, 230), "black"); d2 = ImageDraw.Draw(sw)
for i, (nm, c) in enumerate((("head cheek", REP["head_cheek_srgb"]), ("head neck", REP["head_neck_srgb"]), ("body skin v10", REP["body_skin_before_srgb"]),
                             ("body skin v10b", REP["body_skin_after_srgb"]))):
    d2.rectangle([i * 200 + 10, 10, i * 200 + 190, 190], fill=tuple(int(round(x)) for x in c)); d2.text((i * 200 + 12, 196), nm, fill=(255, 255, 0))
    d2.text((i * 200 + 12, 210), "%d %d %d" % tuple(int(round(x)) for x in c), fill=(255, 255, 0))
sw.save(SP["swatch_png"])
json.dump(REP, open(SP["report"], "w"), indent=1); print("SKIN", json.dumps(REP))
