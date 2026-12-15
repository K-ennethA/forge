"""vampwarrior_v10b_run.py (venv python) -- <build_tag> [stage ...] : v10b = v10 + the two artist-approved neck fixes, nothing else.
  1. skin recolour: every exposed body skin texel -> the head's skin tone (vampwarrior_v10b_skin.py; per-channel linear gain, skin mask
     by colour + geometry);
  2. neck geometry blend: ONLY the head's lower neck band (below the jaw line down to the join ring) is reshaped onto the body's own neck
     surface (vampwarrior_v10b_headblend.py); the face / ears / jaw line stay byte-identical; the band's UVs are unchanged.
     The head is saved as a NEW version design/reference/vampwarrior/rawhead_v1b/ (the LOCKED rawhead_v1 files are only read).
     v10's body-side join band (pulled out to the old flared ring) goes back to the clean body's own neck there (vampwarrior_v10b_patch.py).
Assembled files are binary patches of the v10 assembled glbs (vampwarrior_v10b_glb.py): vw_cape, the vw_body outside the neck box and the
vw_head above the band keep v10's exact bytes. Stages (default all): digest bodyref headblend skin patch blend render compose
Outputs: design/reference/vampwarrior/v10b_finish/ (final/, renders/, digest.json); heavy jobs under improve/heavy_lock.py."""
import sys, os, json, hashlib, subprocess, shutil
I = os.path.dirname(os.path.abspath(__file__)); U = os.path.dirname(I)
R = os.path.join(U, "design", "reference", "vampwarrior").replace("\\", "/")
F = R + "/v10b_finish"; V10 = R + "/v10_finish"; HB = R + "/rawhead_v1b"
CFG = json.load(open(V10 + "/config/v10_config.json")); BL = CFG["blender"]; PY = sys.executable
TAG = sys.argv[1]; STAGES = sys.argv[2:] or ["digest", "bodyref", "headblend", "skin", "patch", "blend", "render", "compose"]
W = F + "/work/" + TAG
for d in ("final", "renders", "logs", "specs", "skin", "work/" + TAG):
    os.makedirs(F + "/" + d, exist_ok=True)
os.makedirs(HB, exist_ok=True)
PARAMS = {"headblend": {"probe_dz": 0.0001, "margin": 0.0, "env_deg": 1.5, "smooth_deg": 1.5, "lf_deg": 8.0, "hf_h": 0.004, "nblend_h": 0.005, "ext_h": 0.004},
          "skin_pad": 4, "skin_rings": 1, "skin_mode": "chroma"}
LOCKED_HEAD = {"master": (R + "/rawhead_v1/vampwarrior_head_master.glb", "7d8912861bded40a"),
               "conquest": (R + "/rawhead_v1/vampwarrior_head_conquest.glb", "4540b44f4ab9de6a")}
V10_GLB = {"master": (V10 + "/final/vampwarrior_v10_master.glb", "af2eb4e83aa51d12"), "conquest": (V10 + "/final/vampwarrior_v10_conquest.glb", "26b9e5feaded1ef7")}
BODY_SRC = {"master": V10 + "/clean/body_clean.glb", "conquest": V10 + "/final/body_t12000.glb"}
PLACE = V10 + "/config/head_placement.json"


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def spec(name, obj):
    p = F + "/specs/%s_%s.json" % (TAG, name); json.dump(obj, open(p, "w"), indent=1); return p


def run(cmd, log, heavy=True):
    if heavy:
        cmd = [PY, I + "/heavy_lock.py", "--"] + cmd
    with open(F + "/logs/%s_%s.log" % (TAG, log), "w") as fh:
        rc = subprocess.call(cmd, stdout=fh, stderr=subprocess.STDOUT)
    txt = open(F + "/logs/%s_%s.log" % (TAG, log), errors="ignore").read()
    if rc != 0 or "Traceback" in txt:
        print(txt[-3000:]); sys.exit("FAILED " + log)
    print("ok", log, flush=True)


def blender(script, sp, log):
    run([BL, "-b", "--python", I + "/" + script, "--", sp], log)


if "digest" in STAGES:
    D = {"tag": TAG, "inputs": {}}
    for k, (p, h16) in list(LOCKED_HEAD.items()) + [("v10_" + k, v) for k, v in V10_GLB.items()]:
        h = sha(p); D["inputs"][k] = {"path": p, "sha256": h, "expected16": h16}
        if not h.startswith(h16):
            sys.exit("INPUT HASH MISMATCH " + k)
    for k, p in list(BODY_SRC.items()) + [("placement", PLACE)]:
        D["inputs"]["body_" + k if k in BODY_SRC else k] = {"path": p, "sha256": sha(p)}
    D["scripts"] = {f: sha(I + "/" + f) for f in sorted(os.listdir(I)) if f.startswith("vampwarrior_v10b_")}
    D["params"] = PARAMS
    json.dump(D, open(W + "/digest_inputs.json", "w"), indent=1); print("ok digest")

BODYREF = {t: W + "/bodyref_%s.glb" % t for t in ("master", "conquest")}
if "bodyref" in STAGES:
    for tier in ("master", "conquest"):
        blender("vampwarrior_v10b_bodyref.py", spec("bodyref_" + tier, {"body": BODY_SRC[tier], "out_glb": BODYREF[tier]}), "bodyref_" + tier)

if "headblend" in STAGES:
    for tier in ("master", "conquest"):
        blender("vampwarrior_v10b_headblend.py", spec("headblend_" + tier, {
            "placement": PLACE, "body": BODYREF[tier], "head_ref": LOCKED_HEAD[tier][0], "params": PARAMS["headblend"],
            "jobs": [{"name": "head_" + tier, "glb": LOCKED_HEAD[tier][0], "mesh": None, "frame": "head", "out": W + "/vampwarrior_head_%s.glb" % tier},
                     {"name": "asm_" + tier, "glb": V10_GLB[tier][0], "mesh": "vw_head", "frame": "body", "out": W + "/asm_%s_head.glb" % tier}],
            "report": W + "/headblend_%s.json" % tier, "tables_npz": W + "/tables_%s.npz" % tier}), "headblend_" + tier)

if "skin" in STAGES:
    run([PY, I + "/vampwarrior_v10b_skin.py", spec("skin", {"body_glb": BODY_SRC["master"], "head_glb": LOCKED_HEAD["master"][0], "placement": PLACE,
         "ring_tables": W + "/tables_master.npz", "out_png": W + "/body_basecolor_v10b.png", "report": W + "/skin_report.json",
         "swatch_png": W + "/swatch_texture.png", "pad": PARAMS["skin_pad"], "rings": PARAMS["skin_rings"], "mode": PARAMS["skin_mode"]})], "skin", heavy=False)

if "patch" in STAGES:
    for tier in ("master", "conquest"):
        run([PY, I + "/vampwarrior_v10b_patch.py", spec("patch_" + tier, {"in_glb": W + "/asm_%s_head.glb" % tier, "out_glb": W + "/vampwarrior_v10b_%s.glb" % tier,
             "clean_body": BODYREF[tier], "skin_png": W + "/body_basecolor_v10b.png", "tables": W + "/tables_master.npz",
             "box_below": 0.045, "box_above": 0.012, "box_r": 2.0, "report": W + "/patch_%s.json" % tier})], "patch_" + tier, heavy=False)

if "blend" in STAGES:
    for tier in ("master", "conquest"):
        blender("vampwarrior_v10b_blend.py", spec("blend_" + tier, {"glb": W + "/vampwarrior_v10b_%s.glb" % tier, "out_blend": W + "/vampwarrior_v10b_%s.blend" % tier}),
                "blend_" + tier)

NECK = [{"name": "neck_f", "az": 0, "region": {"c": [0.5, 0.45, 0.875], "r": 0.06}}, {"name": "neck_q", "az": 40, "region": {"c": [0.5, 0.45, 0.875], "r": 0.06}},
        {"name": "neck_q2", "az": -40, "region": {"c": [0.5, 0.45, 0.875], "r": 0.06}}, {"name": "neck_s", "az": 90, "region": {"c": [0.5, 0.5, 0.875], "r": 0.07}},
        {"name": "neck_s2", "az": -90, "region": {"c": [0.5, 0.5, 0.875], "r": 0.07}}, {"name": "neck_bq", "az": 140, "el": 0.3, "region": {"c": [0.5, 0.5, 0.875], "r": 0.07}},
        {"name": "neck_b", "az": 180, "el": 0.4, "region": {"c": [0.5, 0.5, 0.875], "r": 0.07}}]
if "render" in STAGES:
    Vw = json.load(open(V10 + "/config/views.json"))
    views = Vw["full"] + [v for v in Vw["close"] if v["name"] not in [n["name"] for n in NECK]] + NECK + \
        [{"name": "thigh", "az": 35, "region": {"c": [0.45, 0.45, 0.42], "r": 0.1}}, {"name": "face", "az": 20, "region": {"c": [0.5, 0.45, 0.94], "r": 0.06}}]
    scenes = {"v10": [V10_GLB["master"][0]], "v10b": [W + "/vampwarrior_v10b_master.glb"], "v10lod": [V10_GLB["conquest"][0]], "v10blod": [W + "/vampwarrior_v10b_conquest.glb"]}
    blender("vampwarrior_v10_render.py", spec("render", {"out": W + "/r", "res": 1000, "frame_from": [CFG["locked"]["body"], CFG["locked"]["cape"] + "@" + CFG["locked"]["cape_placement"]],
            "scenes": scenes, "modes": ["texture", "single"], "views": views}), "render")
    json.dump([v["name"] for v in views], open(W + "/render_views.json", "w"))

if "compose" in STAGES:
    vn = json.load(open(W + "/render_views.json"))
    run([PY, I + "/vampwarrior_v10b_compose.py", spec("compose", {"dir": W + "/r", "sheets": [
        {"out": W + "/regular_before_after.png", "views": ["front", "side", "back", "q34"], "crop": "fg", "tile": 640,
         "cols": [["v10", "texture", "BEFORE v10"], ["v10b", "texture", "AFTER v10b"]]},
        {"out": W + "/neck_before_after.png", "views": ["neck_f", "neck_q", "neck_q2", "neck_s", "neck_bq", "neck_b", "collar_f"], "tile": 420,
         "cols": [["v10", "texture", "BEFORE textured"], ["v10b", "texture", "AFTER textured"], ["v10", "single", "BEFORE clay"], ["v10b", "single", "AFTER clay"]]},
        {"out": W + "/lod_before_after.png", "views": ["front", "q34", "neck_f", "neck_q", "thigh"], "tile": 420,
         "cols": [["v10lod", "texture", "BEFORE Conquest"], ["v10blod", "texture", "AFTER Conquest"], ["v10lod", "single", "BEFORE clay"], ["v10blod", "single", "AFTER clay"]]},
        {"out": W + "/skin_tone.png", "views": ["thigh", "face", "q34close"], "tile": 520,
         "cols": [["v10", "texture", "BEFORE v10"], ["v10b", "texture", "AFTER v10b"]]}],
        "metrics": {"pairs": [["v10", "v10b"], ["v10lod", "v10blod"]], "modes": ["texture", "single"], "views": vn, "out": W + "/metrics.json"}})], "compose", heavy=False)
