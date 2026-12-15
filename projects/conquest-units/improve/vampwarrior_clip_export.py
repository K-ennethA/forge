"""vampwarrior_clip_export.py (Blender, background) -- <walk_tag> <idle_tag> : the drop-1 glb + the rig_v1b glb.

Keys 'idle' and 'walk' (clips_v1/work/<clip>_<tag>.npz, frame N == frame 0) onto rig_v1b (the rig blend is opened, never
saved), exports exactly like rig_v1 s7 / the shipped vampwarrior_forge.glb (GLB, +Y up, selection, ACTIONS, skins, COLOR_0
'Col' / COLOR_1 'Glow' / float '_GLOW'; origin and feet at 0, nothing recentred), then re-imports and checks.
  out: clips_v1/vampwarrior_forge_drop1.glb (rig + idle + walk), rig_v1b/vampwarrior_rig_v1b.glb (rig + idle),
       clips_v1/export_checks.json
"""
import sys, os, json, struct
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import numpy as np
import bpy
import vampwarrior_clip_bl as B
C = B.C

a = sys.argv[sys.argv.index("--") + 1:]
WT, IT = a[0], a[1]
RT = a[2] if len(a) > 2 else None                 # drop 2+: + run
OUT_DROP = B.CLIPS + ("/vampwarrior_forge_drop2.glb" if RT else "/vampwarrior_forge_drop1.glb")
OUT_RIG = C.RIG_BLEND[:-6] + ".glb"
EXPORT_KW = dict(export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
                 export_animations=True, export_animation_mode="ACTIONS", export_materials="EXPORT",
                 export_skins=True, export_def_bones=False, export_morph=True, export_morph_animation=True,
                 export_vertex_color="ACTIVE", export_all_vertex_colors=True,
                 export_active_vertex_color_when_no_material=True, export_attributes=True, export_force_sampling=True,
                 export_frame_range=False)


def load(name, tag):
    d = np.load(B.CW + "/%s_%s.npz" % (name, tag))
    names = [str(n) for n in d["names"]]
    pl = d["pelvis_loc"]
    return {n: (d["q"][i], pl if n == "pelvis" else np.zeros_like(pl)) for i, n in enumerate(names)}


def build(clips, out):
    rig, rest, order = B.open_rig()
    sc = bpy.context.scene
    sc.render.fps = 30; sc.render.fps_base = 1.0
    for ac in list(bpy.data.actions):
        bpy.data.actions.remove(ac)
    for name, tag in clips:
        B.key_action(rig, name, load(name, tag), fps=30)
    rig.animation_data.action = bpy.data.actions[clips[0][0]]
    B.reset_pose(rig); sc.frame_set(0)
    meshes = [o for o in sc.objects if o.type == "MESH" and any(m.type == "ARMATURE" and m.object is rig for m in o.modifiers)]
    empties = [o for o in sc.objects if o.type == "EMPTY" and o.parent is rig]
    for o in sc.objects:
        o.select_set(o is rig or o in meshes or o in empties)
    bpy.context.view_layer.objects.active = rig
    for o in meshes:
        me = o.data
        gl = me.color_attributes.get("Glow")
        if gl is not None and "_GLOW" not in me.attributes:
            raw = np.empty(len(gl.data) * 4); gl.data.foreach_get("color", raw)
            ga = me.attributes.new("_GLOW", "FLOAT_VECTOR", gl.domain)
            ga.data.foreach_set("vector", raw.reshape(-1, 4)[:, :3].ravel())
    props = {p.identifier for p in bpy.ops.export_scene.gltf.get_rna_type().properties}
    bpy.ops.export_scene.gltf(filepath=out, **{k: v for k, v in EXPORT_KW.items() if k in props})
    print("EXPORTED", out, os.path.getsize(out))


def read(p):
    b = open(p, "rb").read(); n = struct.unpack("<I", b[12:16])[0]
    return json.loads(b[20:20 + n]), b, 20 + n + 8


def acc(js, b, off, ai):
    a_ = js["accessors"][ai]; bv = js["bufferViews"][a_["bufferView"]]
    nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a_["type"]]
    dt = {5126: np.float32, 5123: np.uint16, 5121: np.uint8, 5125: np.uint32}[a_["componentType"]]
    o = off + bv.get("byteOffset", 0) + a_.get("byteOffset", 0)
    return np.frombuffer(b, dt, a_["count"] * nc, o).reshape(a_["count"], nc)


def summary(p):
    js, b, off = read(p)
    scene_roots = [js["nodes"][i]["name"] for i in js["scenes"][js.get("scene", 0)]["nodes"]]
    prims = [(m["name"], pr) for m in js["meshes"] for pr in m["primitives"]]
    mins = np.min([js["accessors"][pr["attributes"]["POSITION"]]["min"] for _, pr in prims], 0)
    maxs = np.max([js["accessors"][pr["attributes"]["POSITION"]]["max"] for _, pr in prims], 0)
    names = {n.get("name") for n in js["nodes"]}
    root_bone = next((n for n in js["nodes"] if n.get("name") == "root"), None)
    anims = {}
    for an in js.get("animations", []):
        t = acc(js, b, off, an["samplers"][0]["input"])
        tr = {}
        for ch in an["channels"]:
            nd = js["nodes"][ch["target"]["node"]].get("name")
            if ch["target"]["path"] == "translation" and nd in ("root", "pelvis"):
                v = acc(js, b, off, an["samplers"][ch["sampler"]]["output"])
                tr[nd] = {"range_m": np.round(np.ptp(v, 0), 4).tolist(), "first_last_diff_m": round(float(np.abs(v[-1] - v[0]).max()), 6)}
        rot_seam = 0.0
        for ch in an["channels"]:
            if ch["target"]["path"] == "rotation":
                v = acc(js, b, off, an["samplers"][ch["sampler"]]["output"])
                dd = abs(float(np.abs(v[-1]).dot(np.abs(v[0])))) if False else float(1 - abs(np.dot(v[-1], v[0])))
                rot_seam = max(rot_seam, dd)
        anims[an["name"]] = {"channels": len(an["channels"]), "len_s": round(float(t.max()), 4), "keys": int(len(t)),
                             "translation": tr, "first_vs_last_rotation_1_minus_dot_max": round(rot_seam, 8)}
    return {"generator": js["asset"].get("generator"), "scene_roots": scene_roots,
            "skins": [{"name": s.get("name"), "joints": len(s["joints"])} for s in js.get("skins", [])],
            "meshes": [m["name"] for m in js["meshes"]],
            "attrs_all_prims": {k: all(k in pr["attributes"] for _, pr in prims) for k in ("COLOR_0", "COLOR_1", "_GLOW", "JOINTS_0", "WEIGHTS_0", "NORMAL", "TEXCOORD_0")},
            "extra_joint_sets": any("JOINTS_1" in pr["attributes"] for _, pr in prims),
            "bounds_min": [round(float(x), 4) for x in mins], "bounds_max": [round(float(x), 4) for x in maxs],
            "height_y": round(float(maxs[1] - mins[1]), 4), "root_bone_rotation": root_bone.get("rotation") if root_bone else None,
            "root_bone_translation": root_bone.get("translation") if root_bone else None,
            "animations": anims, "first_animation": js["animations"][0]["name"] if js.get("animations") else None,
            "materials": [m["name"] for m in js.get("materials", [])], "images": len(js.get("images", [])), "bytes": len(b),
            "named_nodes_present": {k: (k in names) for k in ("blade_tip", "blade_base", "hand_r", "hand_l", "chest", "sword")},
            "tris": int(sum(js["accessors"][pr["indices"]]["count"] // 3 for _, pr in prims))}


build([("idle", IT), ("walk", WT)] + ([("run", RT)] if RT else []), OUT_DROP)
build([("idle", IT)], OUT_RIG)
res = {}
for nm, p, want in (("drop", OUT_DROP, ["idle", "walk"] + (["run"] if RT else [])), ("rig", OUT_RIG, ["idle"])):
    s = summary(p)
    old = json.load(open(C.VW + "/rig_v1/export_checks.json"))["new"]
    c = {}
    c["generator_same_exporter"] = s["generator"].split(" v")[0] == old["generator"].split(" v")[0]
    c["single_scene_root_armature_node"] = len(s["scene_roots"]) == 1 and s["scene_roots"][0] == old["scene_roots"][0]
    c["y_up_feet_on_zero"] = abs(s["bounds_min"][1]) < 0.01
    c["height_2m_rest_bounds"] = abs(s["height_y"] - 2.0) < 0.01
    c["root_bone_rotation_same_as_rig_v1"] = np.allclose(s["root_bone_rotation"], old["root_bone_rotation"], atol=1e-4)
    c["origin_not_recentred"] = s["root_bone_translation"] in (None, [0, 0, 0], [0.0, 0.0, 0.0])
    c["one_skin"] = len(s["skins"]) == 1
    c["colour_sets_and_glow_on_every_primitive"] = all(s["attrs_all_prims"][k] for k in ("COLOR_0", "COLOR_1", "_GLOW"))
    c["max_4_influences"] = not s["extra_joint_sets"]
    c["clips"] = sorted(s["animations"]) == sorted(want)
    c["first_animation"] = s["first_animation"]
    c["vfx_empties"] = all(s["named_nodes_present"][k] for k in ("blade_tip", "blade_base", "hand_r", "hand_l", "chest"))
    c["root_never_translates"] = all("root" not in v["translation"] or max(v["translation"]["root"]["range_m"]) < 1e-5
                                     for v in s["animations"].values())
    c["loops_closed_first_eq_last"] = all(v["first_vs_last_rotation_1_minus_dot_max"] < 1e-5 and
                                          all(t["first_last_diff_m"] < 1e-4 for t in v["translation"].values())
                                          for v in s["animations"].values())
    for cl_ in ("walk", "run"):
        if cl_ in s["animations"]:
            c[cl_ + "_in_place_pelvis_range_m"] = s["animations"][cl_]["translation"].get("pelvis", {}).get("range_m")
    if False:
        c["walk_in_place_pelvis_range_m"] = s["animations"]["walk"]["translation"].get("pelvis", {}).get("range_m")
    res[nm] = {"path": p, "summary": s, "checks": c,
               "pass": all(v for k, v in c.items() if isinstance(v, bool))}
# re-import round trip (drop1)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=OUT_DROP)
objs = bpy.context.scene.objects
res["drop"]["checks"]["reimport_one_armature"] = len([o for o in objs if o.type == "ARMATURE"]) == 1
res["drop"]["checks"]["reimport_actions"] = sorted(ac.name for ac in bpy.data.actions)
json.dump(res, open(B.CLIPS + ("/export_checks_drop2.json" if RT else "/export_checks.json"), "w"), indent=1, default=str)
print("EXPORT_CHECKS", json.dumps({k: (v["pass"], v["checks"]) for k, v in res.items()}, default=str))
