"""vampwarrior_v10_run.py (venv python) -- [stage ...] : runner for the v10 light finish of the LOCKED vampwarrior body + cape.
Config: design/reference/vampwarrior/v10_finish/config/v10_config.json. Every Blender job runs under improve/heavy_lock.py.
Stages (default = all, in order): digest place clean sweep trim final join assemble measure render
  (sweep is evidence only: re-run it explicitly; the default run skips it)
  digest  : sha256 of every input (locked meshes/placement verified against LOCKED.md prefixes) + the config -> digest.json
  place   : head placement (similarity ICP onto the locked placeholder head) -> config/head_placement.json
  clean   : inner walls, raw holes, head cut -> clean/
  sweep   : decimation levels per part + close renders vs raw -> sweep/
  trim    : cape-in-body overlap removed by an exact knife cut on the body surface + deletion of the hidden cape faces inside it
            (vampwarrior_v10_capetrim.py; the push vampwarrior_v10_capepush.py is superseded, see its notes) -> final/cape_master.glb
  final   : Conquest LODs (body clean, trimmed cape decimated) + the LOD cape trimmed against the LOD body -> final/
            (masters = the full cleaned resolution: params.master_tris 0 = no decimation)
  join    : head join (rawhead master -> body master, rawhead conquest -> body LOD) -> final/
  assemble: body + head + cape per tier -> final/vampwarrior_v10_{master,conquest}.{glb,blend}
  measure : locked measure_parts.py on the finished pairs -> final/measure_*.json
  render  : raw vs finished (assembled, full + close-ups, textured + clay) + sheets -> renders/"""
import sys, os, json, hashlib, subprocess
I = os.path.dirname(os.path.abspath(__file__))
U = os.path.dirname(I)
F = os.path.join(U, "design", "reference", "vampwarrior", "v10_finish").replace("\\", "/")
CFG = json.load(open(F + "/config/v10_config.json"))
BL = CFG["blender"]; PY = sys.executable
STAGES = sys.argv[1:] or ["digest", "place", "clean", "trim", "final", "join", "assemble", "measure", "render"]
for d in ("config", "clean", "sweep", "final", "renders", "logs", "specs"):
    os.makedirs(F + "/" + d, exist_ok=True)


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def spec(name, obj):
    p = F + "/specs/" + name + ".json"; json.dump(obj, open(p, "w"), indent=1); return p


def blender(script, sp, log):
    cmd = [PY, I + "/heavy_lock.py", "--", BL, "-b", "--python", I + "/" + script, "--", sp]
    with open(F + "/logs/" + log + ".log", "w") as fh:
        rc = subprocess.call(cmd, stdout=fh, stderr=subprocess.STDOUT)
    txt = open(F + "/logs/" + log + ".log", errors="ignore").read()
    if rc != 0 or "Traceback" in txt:
        print(txt[-3000:]); sys.exit("FAILED " + log)
    print("ok", log, flush=True)


L = CFG["locked"]; BODY = L["body"]; CAPE = L["cape"]; CPL = L["cape_placement"]
HEAD = CFG["head"]
Hd = {"z0": CFG["body_z0"], "H": CFG["body_H"]}
P = CFG["params"]

if "digest" in STAGES:
    D = {"locked": {}, "head": {}, "config_sha256": sha(F + "/config/v10_config.json")}
    for k in ("body", "cape", "cape_placement"):
        h = sha(L[k]); D["locked"][k] = {"path": L[k], "sha256": h, "matches_LOCKED_md": h.startswith(L["sha16"][k])}
        if not h.startswith(L["sha16"][k]):
            sys.exit("LOCKED HASH MISMATCH " + k)
    for k in ("master", "conquest", "report"):
        if HEAD.get(k):
            h = sha(HEAD[k]); ok = h.startswith(HEAD.get("sha16", {}).get(k, h[:16]))
            D["head"][k] = {"path": HEAD[k], "sha256": h, "matches_rawhead_LOCKED_md": ok}
            if not ok:
                sys.exit("HEAD HASH MISMATCH " + k)
    D["scripts"] = {f: sha(I + "/" + f) for f in sorted(os.listdir(I)) if f.startswith("vampwarrior_v10_")}
    D["params"] = P
    json.dump(D, open(F + "/digest.json", "w"), indent=1); print("ok digest")

if "place" in STAGES:
    blender("vampwarrior_v10_headplace.py", spec("place", {"body": BODY, "head": HEAD["master"], "ring_report": HEAD["report"],
            "ring_key": HEAD.get("ring_key", "vampwarrior_head_master"), "head_from_h": P["head_from_h"], "rotate": False,
            "out": F + "/config/head_placement.json"}), "place")

if "clean" in STAGES:
    blender("vampwarrior_v10_clean.py", spec("clean_cape", {"name": "cape", "glb": CAPE + "@" + CPL, "out": F + "/clean", "H_ref": Hd,
            "dirs1": P["dirs1"], "dirs2": P["dirs2"], "fill_max_edges": P["fill_max_edges"],
            "hidden_cache": F + "/clean/cape_hidden.npy" if P.get("reuse_hidden") else None}), "clean_cape")
    blender("vampwarrior_v10_clean.py", spec("clean_body", {"name": "body", "glb": BODY, "out": F + "/clean", "dirs1": P["dirs1"], "dirs2": P["dirs2"],
            "fill_max_edges": P["fill_max_edges"], "hidden_cache": F + "/clean/body_hidden.npy" if P.get("reuse_hidden") else None, "head": {"placement": F + "/config/head_placement.json", "glb": HEAD["master"],
            "skin_lum": P["head_skin_lum"], "inside_tol": P["head_inside_tol"], "neck_keep": P.get("neck_keep")}}), "clean_body")

if "sweep" in STAGES:
    for part in ("body", "cape"):
        blender("vampwarrior_v10_decimate.py", spec("sweep_" + part, {"src": F + "/clean/%s_clean.glb" % part, "out": F + "/sweep", "name": part,
                "levels": P["sweep_levels"][part], "seam_weight": P.get("seam_weight", 0), "normals": P.get("normals", "smooth")}), "sweep_" + part)
    V = json.load(open(F + "/config/views.json"))
    sweep_views = [v for v in V["close"] if v["name"] in P["sweep_views"]] + [v for v in V["full"] if v["name"] in P["sweep_views"]]
    for part in ("body", "cape"):
        src = {"body": BODY, "cape": CAPE + "@" + CPL}[part]
        scenes = {"raw": [src], "clean": [F + "/clean/%s_clean.glb" % part]}
        for t in P["sweep_levels"][part]:
            scenes["t%d" % t] = [F + "/sweep/%s_t%d.glb" % (part, t)]
        blender("vampwarrior_v10_render.py", spec("sweep_render_" + part, {"out": F + "/sweep/r_" + part, "res": 1000,
                "frame_from": [BODY, CAPE + "@" + CPL], "scenes": scenes, "modes": ["single", "texture"], "views": sweep_views}), "sweep_render_" + part)
        cs = spec("sweep_compose_" + part, {"dir": F + "/sweep/r_" + part, "out": F + "/sweep/sheet_" + part, "pairs": [["raw", k] for k in scenes if k != "raw"],
                  "modes": ["single", "texture"], "views": [v["name"] for v in sweep_views], "tile": 400, "metrics": F + "/sweep/metrics_%s.json" % part})
        subprocess.call([PY, I + "/vampwarrior_v10_compose.py", cs], stdout=open(F + "/logs/sweep_compose_%s.log" % part, "w"))
    print("ok sweep")

TR = P["trim"]
trim_views = [["front", 0, 0.05, [0.5, 0.5, 0.72], 0.2], ["back", 180, 0.05, [0.5, 0.5, 0.72], 0.2], ["sideL", 90, 0.05, [0.5, 0.5, 0.72], 0.2],
              ["sideR", -90, 0.05, [0.5, 0.5, 0.72], 0.2], ["top", 180, 1.2, [0.5, 0.5, 0.75], 0.2]]
BODY_M = F + "/clean/body_clean.glb" if not P["master_tris"]["body"] else F + "/final/body_t%d.glb" % P["master_tris"]["body"]
BODY_L = F + "/final/body_t%d.glb" % P["lod_tris"]["body"]


def trim(body, cape, out, rep, heat):
    blender("vampwarrior_v10_capetrim.py", spec("trim_" + os.path.basename(out)[:-4], {"body": body, "cape": cape, "out_glb": out, "report": rep,
            "H": Hd["H"], "z0": Hd["z0"], **TR, "heat": {"frame": F + "/config/frame.json", "out_prefix": heat, "views": trim_views} if heat else None}),
            "trim_" + os.path.basename(out)[:-4])


if "trim" in STAGES:
    assert not P["master_tris"]["cape"], "cape master = the full cleaned resolution"
    trim(BODY_M, F + "/clean/cape_clean.glb", F + "/final/cape_master.glb", F + "/final/trim_master.json", F + "/renders/trim_master")

if "final" in STAGES:
    blender("vampwarrior_v10_decimate.py", spec("final_body", {"src": F + "/clean/body_clean.glb", "out": F + "/final", "name": "body",
            "levels": [P["lod_tris"]["body"]], "normals": P.get("normals", "smooth")}), "final_body")
    blender("vampwarrior_v10_decimate.py", spec("final_cape", {"src": F + "/final/cape_master.glb", "out": F + "/final", "name": "cape",
            "levels": [P["lod_tris"]["cape"]], "normals": P.get("normals", "smooth")}), "final_cape")
    trim(BODY_L, F + "/final/cape_t%d.glb" % P["lod_tris"]["cape"], F + "/final/cape_lod.glb", F + "/final/trim_lod.json", F + "/renders/trim_lod")

if "join" in STAGES:
    for lv, body, hk in (("master", BODY_M, "master"), ("lod", BODY_L, "conquest")):
        blender("vampwarrior_v10_headjoin.py", spec("join_" + lv, {"body": body, "head": HEAD[hk],
                "placement": F + "/config/head_placement.json", "band": P["join_band"], "r_factor": P["join_r_factor"], "skin_lum": P["head_skin_lum"],
                "out_glb": F + "/final/body_head_%s.glb" % lv, "report": F + "/final/join_%s.json" % lv}), "join_" + lv)

if "assemble" in STAGES:
    for lv, tier in (("master", "master"), ("lod", "conquest")):
        blender("vampwarrior_v10_assemble.py", spec("assemble_" + tier, {"body_head": F + "/final/body_head_%s.glb" % lv, "cape": F + "/final/cape_%s.glb" % lv,
                "out_glb": F + "/final/vampwarrior_v10_%s.glb" % tier, "out_blend": F + "/final/vampwarrior_v10_%s.blend" % tier,
                "report": F + "/final/assemble_%s.json" % tier}), "assemble_" + tier)

if "measure" in STAGES:
    MP = U + "/design/reference/vampwarrior/parts_v1/scripts/measure_parts.py"
    for lv, body in (("master", BODY_M), ("lod", BODY_L)):
        cmd = [PY, I + "/heavy_lock.py", "--", BL, "-b", "--python", MP, "--", F + "/final/measure_%s.json" % lv, body, F + "/final/cape_%s.glb" % lv]
        subprocess.call(cmd, stdout=open(F + "/logs/measure_%s.log" % lv, "w"), stderr=subprocess.STDOUT); print("ok measure", lv)

if "render" in STAGES:
    V = json.load(open(F + "/config/views.json"))
    views = V["full"] + V["close"]
    scenes = {"raw": [BODY, CAPE + "@" + CPL], "fin": [F + "/final/vampwarrior_v10_master.glb"], "lod": [F + "/final/vampwarrior_v10_conquest.glb"]}
    blender("vampwarrior_v10_render.py", spec("render", {"out": F + "/renders/r", "res": 1000, "frame_from": [BODY, CAPE + "@" + CPL],
            "scenes": scenes, "modes": ["texture", "single"], "views": views}), "render")
    cs = spec("compose", {"dir": F + "/renders/r", "out": F + "/renders/sheet", "pairs": [["raw", "fin"], ["fin", "lod"]], "modes": ["texture", "single"],
                          "views": [v["name"] for v in views], "tile": 450, "metrics": F + "/renders/metrics.json"})
    subprocess.call([PY, I + "/vampwarrior_v10_compose.py", cs], stdout=open(F + "/logs/compose.log", "w")); print("ok render")
