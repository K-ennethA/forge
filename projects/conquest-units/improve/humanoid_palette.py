"""humanoid_palette.py (service python): remap a character's base-colour textures to an art-directed palette.

    python -P humanoid_palette.py <style.json>

Reads <work>/tex/*.png and <work>/uv_<mesh>.npz (from humanoid_toon.py dump), writes <work>/tex_remap/*.png and
<work>/palette_report.json + <work>/palette_masks.png.
style.json "palette": list of rules, each {name, image (texture file stem), regions [labels], hue [lo, hi] deg (wraps),
sat [lo, hi], val [lo, hi], target "#hex", detail (0-1: how much of the source's light/dark variation is kept), soft_deg}.
A texel belongs to a rule when its UV triangle's body region is listed (labels from the dump) and its colour is inside
the hue/sat/val window (soft edges); its colour moves in Lab: L/a/b shifted so the rule's mean lands on the target,
the spread around the mean scaled by `detail`. Texels outside every rule are untouched.
"""
import sys, os, json, glob
import numpy as np
from PIL import Image, ImageDraw

ST = json.load(open(sys.argv[1])); W = ST["work_dir"]
os.makedirs(W + "/tex_remap", exist_ok=True)


def srgb2lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin2srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


M_ = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
WP = np.array([0.95047, 1.0, 1.08883])


def rgb2lab(rgb):
    xyz = srgb2lin(rgb) @ M_.T / WP
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab2rgb(lab):
    fy = (lab[..., 0] + 16) / 116; fx = fy + lab[..., 1] / 500; fz = fy - lab[..., 2] / 200
    f = np.stack([fx, fy, fz], -1)
    xyz = np.where(f ** 3 > 0.008856, f ** 3, (f - 16 / 116) / 7.787) * WP
    return lin2srgb(xyz @ np.linalg.inv(M_).T)


def hsv(rgb):
    mx = rgb.max(-1); mn = rgb.min(-1); d = mx - mn
    h = np.zeros_like(mx)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    m = d > 1e-6
    hr = (mx == r) & m; hg = (mx == g) & m & ~hr; hb = m & ~hr & ~hg
    h[hr] = ((g - b)[hr] / d[hr]) % 6; h[hg] = (b - r)[hg] / d[hg] + 2; h[hb] = (r - g)[hb] / d[hb] + 4
    return h * 60, np.where(mx > 0, d / np.maximum(mx, 1e-6), 0), mx


def window(x, lo, hi, soft):
    return np.clip((x - (lo - soft)) / max(soft, 1e-6), 0, 1) * np.clip(((hi + soft) - x) / max(soft, 1e-6), 0, 1)


def hue_window(h, lo, hi, soft):
    if lo <= hi:
        return window(h, lo, hi, soft)
    return np.maximum(window(h, lo, 360 + soft * 2, soft), window(h, -soft * 2, hi, soft))


def hex_rgb(hx):
    return np.array([int(hx[i:i + 2], 16) / 255 for i in (1, 3, 5)])


uvs = {}
for f in glob.glob(W + "/uv_*.npz"):
    d = np.load(f); uvs.setdefault(str(d["image"]), []).append(d)
allrep = {}; mask_tiles = []
for img_name, dl in uvs.items():
    src = Image.open(W + "/tex/" + img_name).convert("RGB")
    S = src.size[0]
    rgb = np.asarray(src, np.float32) / 255.0
    labels = [str(x) for x in dl[0]["labels"]]
    # region map: label index per texel (-1 = no triangle), rasterised from the UV triangles (v flipped)
    reg = Image.new("I", src.size, -1); dr = ImageDraw.Draw(reg)
    for d in dl:
        for tri, lab in zip(d["tris"], d["lab"]):
            dr.polygon([(u * S, (1 - v) * S) for u, v in tri], fill=int(lab))
    reg = np.asarray(reg)
    H, Sat, V = hsv(rgb)
    report = {}; out = rgb.copy(); lab_all = rgb2lab(rgb); stem = os.path.splitext(img_name)[0]; claimed = np.zeros(reg.shape, np.float32)
    for r in ST["palette"]:
        if r["image"] != stem:
            continue
        inreg = np.isin(reg, [labels.index(x) for x in r["regions"] if x in labels]).astype(np.float32)
        sd = r.get("soft_deg", 12.0)
        w = inreg * hue_window(H, r["hue"][0], r["hue"][1], sd) * window(Sat, r["sat"][0], r["sat"][1], 0.05) * window(V, r["val"][0], r["val"][1], 0.05)
        w = w * (1 - claimed)
        if w.sum() < 50:
            report[r["name"]] = "no texels"; continue
        if r.get("close_px"):      # fill small holes inside the rule's area (texture smudges): flat target-mean texels
            from PIL import ImageFilter
            k = 2 * int(r["close_px"]) + 1
            m8 = Image.fromarray(((w > 0.5) * 255).astype(np.uint8))
            cl = np.asarray(m8.filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.MinFilter(k))) > 127
            fill = cl & (w <= 0.5) & (inreg > 0) & (claimed < 0.5)
            w = np.where(fill, 1.0, w)
            report.setdefault(r["name"] + "_filled", int(fill.sum()))
        mean = (lab_all * w[..., None]).sum((0, 1)) / w.sum()
        tgt = rgb2lab(hex_rgb(r["target"]))
        new = tgt + (lab_all - mean) * r.get("detail", 0.7)
        newrgb = lab2rgb(new)
        out = out * (1 - w[..., None]) + newrgb * w[..., None]
        claimed = np.maximum(claimed, w)
        report[r["name"]] = {"texels": int((w > 0.5).sum()), "src_mean_hex": "#%02X%02X%02X" % tuple((lab2rgb(mean) * 255).round().astype(int)),
                             "target": r["target"]}
        mask_tiles.append((r["name"], Image.fromarray((w * 255).astype(np.uint8)).resize((512, 512))))
    Image.fromarray((np.clip(out, 0, 1) * 255).round().astype(np.uint8)).save(W + "/tex_remap/" + img_name)
    print("REMAP", img_name, json.dumps(report)); allrep[img_name] = report
if mask_tiles:
    sheet = Image.new("L", (512 * len(mask_tiles), 530))
    for i, (n, t) in enumerate(mask_tiles):
        sheet.paste(t, (512 * i, 18)); ImageDraw.Draw(sheet).text((512 * i + 4, 2), n, fill=255)
    sheet.save(W + "/palette_masks.png")
json.dump(allrep, open(W + "/palette_report.json", "w"), indent=1)
