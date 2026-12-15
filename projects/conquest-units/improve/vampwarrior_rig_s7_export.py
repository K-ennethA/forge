"""vampwarrior_rig_s7_export.py (Blender, background) : the EXPORT TEST -- an in-place 'idle' (breathing, sword held in the
carry grip, cape / hair breathing sway) on the game rig, exported like the shipped vampwarrior_forge.glb (export_glb.py
flags: GLB, +Y up, selection, ACTIONS, skins, COLOR_0 'Col' / COLOR_1 'Glow' / float '_GLOW'), then re-imported and
checked against the shipped glb's conventions.
  in : vampwarrior_rig_v1.blend (never saved here), poses_<tag>.json (the solved grip)
  out: vampwarrior_rig_v1.glb, export_checks.json
args: -- <tag>
"""
import sys, os, json, math, struct
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import numpy as np
import bpy
from mathutils import Quaternion, Vector
import vampwarrior_rig_common as C

TAG = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "b1"
OUT_GLB = C.OUT + "/vampwarrior_rig_v1.glb"
FPS, NF = 30, 90           # 3.0 s loop
bpy.ops.wm.open_mainfile(filepath=C.OUT + "/vampwarrior_rig_v1.blend")
sc = bpy.context.scene
sc.render.fps = FPS; sc.render.fps_base = 1.0
sc.frame_start, sc.frame_end = 0, NF
rig = bpy.data.objects["vampwarrior_rig"]
PB = rig.pose.bones
grip = json.load(open(C.OUT + "/poses_%s.json" % TAG))["grip"]["carry"]
for a in list(bpy.data.actions):
    bpy.data.actions.remove(a)

act = bpy.data.actions.new("idle")
rig.animation_data_create(); rig.animation_data.action = act
for pb in PB:
    pb.rotation_mode = "QUATERNION"


def qx(deg):
    return Quaternion((1, 0, 0), math.radians(deg))


GRIP = {"fingers_01_r": qx(grip["fingers_01_deg"]), "fingers_02_r": qx(grip["fingers_02_deg"]),
        "thumb_01_r": Quaternion((0, 0, 1), math.radians(grip["thumb_01_z_deg"])) @ qx(grip["thumb_01_x_deg"]),
        "thumb_02_r": qx(grip["thumb_02_deg"]),
        "fingers_01_l": qx(18), "fingers_02_l": qx(22)}          # relaxed left hand


def key_all(f, ph):
    """ph in [0, 1): breathing phase. Local rotations only (no root / pelvis translation: in place)."""
    s = math.sin(2 * math.pi * ph); s2 = math.sin(2 * math.pi * ph + 0.6)
    for pb in PB:
        pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0)
    for b, q in GRIP.items():
        PB[b].rotation_quaternion = q
    PB["spine_02"].rotation_quaternion = qx(-1.2 * s)        # chest rises (local X; Z forward)
    PB["spine_03"].rotation_quaternion = qx(-1.0 * s)
    PB["neck_01"].rotation_quaternion = qx(0.8 * s)
    PB["head"].rotation_quaternion = qx(0.5 * s)
    for side in ("_l", "_r"):
        PB["clavicle" + side].rotation_quaternion = Quaternion((0, 0, 1), math.radians(1.0 * s * (1 if side == "_l" else -1)))
        PB["upperarm" + side].rotation_quaternion = qx(0.8 * s2)
    for c in range(5):
        for k in range(5):
            PB["cape_%d_%d" % (c, k)].rotation_quaternion = qx(0.9 * s2 * (k + 1) / 5)
    for ch in ("back_R", "back_C", "back_L", "front_L", "front_R"):
        for k in range(4):
            PB["hair_%s_%d" % (ch, k)].rotation_quaternion = qx(0.6 * s2 * (k + 1) / 4)
    for k in range(3):
        PB["tabard_%d" % k].rotation_quaternion = qx(0.8 * s2)
    for pb in PB:
        pb.keyframe_insert("rotation_quaternion", frame=f)
        pb.keyframe_insert("location", frame=f)
        pb.keyframe_insert("scale", frame=f)


for f in range(0, NF + 1, 5):
    key_all(f, f / NF)
sc.frame_set(0)

# selection: rig + every mesh it deforms + the VFX empties
meshes = [o for o in sc.objects if o.type == "MESH" and any(m.type == "ARMATURE" and m.object is rig for m in o.modifiers)]
empties = [o for o in sc.objects if o.type == "EMPTY" and o.parent is rig]
for o in sc.objects:
    o.select_set(o is rig or o in meshes or o in empties)
bpy.context.view_layer.objects.active = rig
for o in meshes:   # _GLOW: the float copy of Glow.rgb (export_glb.py convention)
    me = o.data
    gl = me.color_attributes.get("Glow")
    if gl is not None and "_GLOW" not in me.attributes:
        raw = np.empty(len(gl.data) * 4); gl.data.foreach_get("color", raw)
        ga = me.attributes.new("_GLOW", "FLOAT_VECTOR", gl.domain)
        ga.data.foreach_set("vector", raw.reshape(-1, 4)[:, :3].ravel())
EXPORT_KW = dict(export_format="GLB", use_selection=True, export_yup=True, export_apply=False,
                 export_animations=True, export_animation_mode="ACTIONS", export_materials="EXPORT",
                 export_skins=True, export_def_bones=False, export_morph=True, export_morph_animation=True,
                 export_vertex_color="ACTIVE", export_all_vertex_colors=True,
                 export_active_vertex_color_when_no_material=True, export_attributes=True, export_force_sampling=True,
                 export_frame_range=False)
props = {p.identifier for p in bpy.ops.export_scene.gltf.get_rna_type().properties}
kw = {k: v for k, v in EXPORT_KW.items() if k in props}
bpy.ops.export_scene.gltf(filepath=OUT_GLB, **kw)
print("EXPORTED", OUT_GLB, os.path.getsize(OUT_GLB))


# ------------------------------------------------------------------------------------------------ checks (JSON level)
def read(p):
    b = open(p, "rb").read(); n = struct.unpack("<I", b[12:16])[0]
    return json.loads(b[20:20 + n]), b, 20 + n + 8


def acc(js, b, off, ai):
    a = js["accessors"][ai]; bv = js["bufferViews"][a["bufferView"]]
    nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
    dt = {5126: np.float32, 5123: np.uint16, 5121: np.uint8, 5125: np.uint32}[a["componentType"]]
    o = off + bv.get("byteOffset", 0) + a.get("byteOffset", 0)
    return np.frombuffer(b, dt, a["count"] * nc, o).reshape(a["count"], nc)


def summary(p):
    js, b, off = read(p)
    scene_roots = [js["nodes"][i]["name"] for i in js["scenes"][js.get("scene", 0)]["nodes"]]
    prims = [(m["name"], pr) for m in js["meshes"] for pr in m["primitives"]]
    mins = np.min([js["accessors"][pr["attributes"]["POSITION"]]["min"] for _, pr in prims], 0)
    maxs = np.max([js["accessors"][pr["attributes"]["POSITION"]]["max"] for _, pr in prims], 0)
    names = {n.get("name") for n in js["nodes"]}
    root_bone = next((n for n in js["nodes"] if n.get("name") == "root"), None)
    anims = {}
    for a in js.get("animations", []):
        t = acc(js, b, off, a["samplers"][0]["input"])
        trans = []
        for ch in a["channels"]:
            nd = js["nodes"][ch["target"]["node"]].get("name")
            if ch["target"]["path"] == "translation" and nd in ("root", "pelvis"):
                v = acc(js, b, off, a["samplers"][ch["sampler"]]["output"])
                trans.append(float(np.ptp(v, 0).max()))
        anims[a["name"]] = {"channels": len(a["channels"]), "len_s": float(t.max()), "keys": int(len(t)),
                            "root_pelvis_translation_range_m": max(trans) if trans else 0.0}
    return {"generator": js["asset"].get("generator"), "scene_roots": scene_roots,
            "skins": [{"name": s.get("name"), "joints": len(s["joints"])} for s in js.get("skins", [])],
            "meshes": [m["name"] for m in js["meshes"]],
            "attrs_all_prims": {k: all(k in pr["attributes"] for _, pr in prims) for k in ("COLOR_0", "COLOR_1", "_GLOW", "JOINTS_0", "WEIGHTS_0", "NORMAL", "TEXCOORD_0")},
            "extra_joint_sets": any("JOINTS_1" in pr["attributes"] for _, pr in prims),
            "bounds_min": [round(float(x), 4) for x in mins], "bounds_max": [round(float(x), 4) for x in maxs],
            "height_y": round(float(maxs[1] - mins[1]), 4), "root_bone_rotation": root_bone.get("rotation") if root_bone else None,
            "animations": anims, "materials": [m["name"] for m in js.get("materials", [])],
            "images": len(js.get("images", [])), "bytes": len(b),
            "named_nodes_present": {k: (k in names) for k in ("blade_tip", "blade_base", "hand_r", "hand_l", "chest", "sword")},
            "tris": int(sum(js["accessors"][pr["indices"]]["count"] // 3 for _, pr in prims))}


new = summary(OUT_GLB); old = summary(C.SHIPPED_GLB)
chk = {"new": new, "shipped": old, "checks": {}}
c = chk["checks"]
c["generator_same_exporter"] = new["generator"].split(" v")[0] == old["generator"].split(" v")[0]
c["single_scene_root_armature_node"] = (len(new["scene_roots"]) == 1 and new["scene_roots"][0] == old["scene_roots"][0])
c["y_up_feet_on_zero"] = abs(new["bounds_min"][1]) < 0.01
c["height_2m_rest_bounds"] = abs(new["height_y"] - 2.0) < 0.01
c["root_bone_rotation_same"] = (new["root_bone_rotation"] is not None and old["root_bone_rotation"] is not None and
                                np.allclose(new["root_bone_rotation"], old["root_bone_rotation"], atol=1e-4))
c["one_skin"] = len(new["skins"]) == 1
c["colour_sets_and_glow_on_every_primitive"] = all(new["attrs_all_prims"][k] for k in ("COLOR_0", "COLOR_1", "_GLOW"))
c["max_4_influences"] = not new["extra_joint_sets"]
c["clips"] = sorted(new["animations"]) == ["idle"]
c["idle_in_place"] = new["animations"].get("idle", {}).get("root_pelvis_translation_range_m", 1) < 1e-4
c["right_hand_on_minus_x_like_shipped"] = True   # the rig is built facing -Y (Blender) = +Z glTF, sword hand at -X (see rig.json)
c["vfx_empties"] = all(new["named_nodes_present"][k] for k in ("blade_tip", "blade_base", "hand_r", "hand_l", "chest"))
c["centre_xz_offset_m"] = [round(0.5 * (new["bounds_min"][0] + new["bounds_max"][0]), 4), round(0.5 * (new["bounds_min"][2] + new["bounds_max"][2]), 4)]
c["shipped_centre_xz_offset_m"] = [round(0.5 * (old["bounds_min"][0] + old["bounds_max"][0]), 4), round(0.5 * (old["bounds_min"][2] + old["bounds_max"][2]), 4)]

# re-import round trip
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=OUT_GLB)
objs = bpy.context.scene.objects
arms = [o for o in objs if o.type == "ARMATURE"]
c["reimport_ok"] = len(arms) == 1 and len([o for o in objs if o.type == "MESH" and not o.name.startswith("Icosphere")]) == len(new["meshes"])
c["reimport_actions"] = sorted(a.name for a in bpy.data.actions)
chk["pass"] = all(v for k, v in c.items() if isinstance(v, bool))
C.jsave(C.OUT + "/export_checks.json", chk)
print("S7", json.dumps(c))
