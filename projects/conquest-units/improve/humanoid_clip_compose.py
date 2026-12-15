"""humanoid_clip_compose.py (service python): contact sheets from humanoid_clip_make.py renders.

    python -P humanoid_clip_compose.py <clips out_dir> <clip_name> [<clip_name> ...] -o <out.png> [--views side,f34] [--w 210]

One block per clip: a title line (source, speed, frames) from work/<clip>.json, then one row per view, 8 frames across.
"""
import sys, os, json
from PIL import Image, ImageDraw

a = sys.argv[1:]
OUT_DIR = a[0]; out = a[a.index("-o") + 1]
views = a[a.index("--views") + 1].split(",") if "--views" in a else ["side", "front", "f34"]
W = int(a[a.index("--w") + 1]) if "--w" in a else 210
clips = [x for x in a[1:] if not x.startswith("-") and x not in (out,) and (not "--views" in a or x != a[a.index("--views") + 1])
         and (not "--w" in a or x != a[a.index("--w") + 1])]
H = int(W * 720 / 520); T = 26
blocks = []
for c in clips:
    D = OUT_DIR + "/renders/" + c
    rep = json.load(open(OUT_DIR + "/work/%s.json" % c))
    m = rep.get("measures", {})
    if "secondary" in rep:
        title = "%s  |  secondary on locked %s  |  %s frames, %.2f s  |  body bones unchanged (max diff %.1e)  |  %s" % (
            c, rep["source_clip"], rep["N_frames"], rep["clip_s"], rep["body_bones_max_abs_diff"],
            ", ".join("%s swing %.0f mm" % (k, v["tip_swing_max_mm"]) for k, v in rep["secondary"].items()))
    else:
      title = "%s  |  %s  |  %s frames, %.2f s%s  |  foot drift %.1f / %.1f mm, seam %.1f deg" % (
        c, rep.get("source", ""), rep.get("N_frames"), rep.get("clip_s", 0),
        ("  |  %.2f m/s, stride %.2f m, %.2f steps/s" % (rep["speed_mps"], rep["stride_m"], rep["cadence_steps_per_s"])) if "speed_mps" in rep else "",
        m.get("foot_contact_drift_mm_l", 0), m.get("foot_contact_drift_mm_r", 0), m.get("seam_step_excess_deg_max", 0))
    rows = []
    for v in views:
        fs = sorted(f for f in os.listdir(D) if f.startswith("sheet_%s_" % v))
        r = Image.new("RGB", (W * len(fs), H))
        for i, f in enumerate(fs):
            r.paste(Image.open(D + "/" + f).convert("RGB").resize((W, H)), (i * W, 0))
        ImageDraw.Draw(r).text((6, 6), v, fill=(255, 230, 0)); rows.append(r)
    b = Image.new("RGB", (max(r.width for r in rows), T + H * len(rows)), (18, 18, 18))
    ImageDraw.Draw(b).text((8, 7), title, fill=(255, 255, 255))
    for i, r in enumerate(rows):
        b.paste(r, (0, T + i * H))
    blocks.append(b)
S = Image.new("RGB", (max(b.width for b in blocks), sum(b.height for b in blocks)), (18, 18, 18))
y = 0
for b in blocks:
    S.paste(b, (0, y)); y += b.height
S.save(out); print("SHEET", out, S.size)
