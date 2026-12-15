# vampwarrior v8 step 5 (Blender, factory): body.npz + armour.npz -> v8_forms/vampwarrior_v8_forms.{blend,glb} +
# vampwarrior_v8_forms.json (config digest, part list + tris, head scale, registration numbers).
#   blender -b --factory-startup --python vampwarrior_v8_assemble.py
# The armature is MPFB's game_engine skeleton with the joints moved by the fit (A-pose = the bind pose). Every part is
# its own object; skin + pieces carry vertex groups (weights from the build steps). Flat palette materials (v8_forms).
import bpy, sys, os, json, math, time
import numpy as np
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_v8_cfg as C
import vampwarrior_v8_regions as RG

t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
ZB = np.load(os.path.join(C.WORK, "body.npz"))
ZA = np.load(os.path.join(C.WORK, "armour.npz"))
PAL = json.load(open(os.path.join(C.UNIT_DIR, "palettes", "vampwarrior", "v8_forms.json")))["regions"]
BN = [str(b) for b in ZB["BN"]]; BPAR = ZB["BPAR"]; BH, BT, BM = ZB["BH"], ZB["BT"], ZB["BM"]


def srgb2lin(c):
    c = c / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


MATS = {}


def mat(name):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new("v8_" + name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    col = srgb2lin(np.array(PAL[name]["rgb"], float))
    bsdf.inputs["Base Color"].default_value = (*col, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.35 if name in ("plate", "boot", "ring", "gem") else 0.6
    if name in ("ring",):
        bsdf.inputs["Metallic"].default_value = 0.9
    m.diffuse_color = (*col, 1.0)
    MATS[name] = m
    return m


# ---- armature
arm_d = bpy.data.armatures.new("vampwarrior_rig")
arm = bpy.data.objects.new("vampwarrior_rig", arm_d)
sc.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
ebs = {}
for i, n in enumerate(BN):
    eb = arm_d.edit_bones.new(n)
    eb.head = Vector(BH[i]); eb.tail = Vector(BT[i])
    zax = Vector(BM[i][:3, 2])
    eb.align_roll(zax)
    ebs[n] = eb
for i, n in enumerate(BN):
    if BPAR[i] >= 0:
        ebs[n].parent = ebs[BN[BPAR[i]]]
        if (Vector(BT[BPAR[i]]) - Vector(BH[i])).length < 1e-4:
            ebs[n].use_connect = True
bpy.ops.object.mode_set(mode="OBJECT")


def make_obj(name, V, F, W, mats_per_face, smooth=True):
    me = bpy.data.meshes.new(name)
    Fl = [list(dict.fromkeys(int(i) for i in f)) for f in F]
    me.from_pydata(np.asarray(V).tolist(), [], Fl)
    me.update()
    names = sorted(set(mats_per_face))
    for nm in names:
        me.materials.append(mat(nm))
    idx = {nm: k for k, nm in enumerate(names)}
    mi = np.array([idx[m] for m in mats_per_face], np.int32)
    me.polygons.foreach_set("material_index", mi)
    me.polygons.foreach_set("use_smooth", np.full(len(Fl), smooth))
    ob = bpy.data.objects.new(name, me)
    sc.collection.objects.link(ob)
    ob.parent = arm
    mod = ob.modifiers.new("Armature", "ARMATURE"); mod.object = arm
    W = np.asarray(W)
    for j, bn in enumerate(BN):
        nz = np.nonzero(W[:, j] > 1e-4)[0]
        if len(nz) == 0:
            continue
        vg = ob.vertex_groups.new(name=bn)
        for v in nz:
            vg.add([int(v)], float(W[v, j]), "REPLACE")
    return ob


# ---- the skin: per-face material from the costume map (majority of the face's vertex regions)
V, F, W, REG = ZB["V"], ZB["F"], ZB["W"], ZB["REG"]
# (the armour step's SKIN_V foot pull is NOT used: the skin feet are removed instead -- hidden inside the boots)
HEADF = ZB["HEADF"]
rn = {RG.CODE["face"]: "skin", RG.CODE["skin"]: "skin", RG.CODE["suit"]: "suit", RG.CODE["glove"]: "glove",
      RG.CODE["boot"]: "skin", RG.CODE["gauntlet"]: "suit", RG.CODE["bodice_chest"]: "suit",
      RG.CODE["bodice_corset"]: "suit", RG.CODE["pauldron"]: "suit"}
TPL = ZB["TPL"]
domn_v = np.array([BN[j] for j in W.argmax(1)], dtype=object)
# face colour = the costume map at the FACE centre (template coords): with the trim-line vertex slides this gives
# clean painted boundaries along the snapped vertex chains
Fu = [list(dict.fromkeys(int(i) for i in f)) for f in F]
# quads whose two trim-snapped verts sit on a DIAGONAL are split along it, so the painted boundary runs vertex to
# vertex along the costume line (no notches); every other face keeps its quad
SNAP = ZB["SNAP"] if "SNAP" in ZB.files else np.zeros(len(V), bool)
Fn, HEADFn, split_n = [], [], 0
for f, hf in zip(Fu, HEADF):
    if len(f) == 4 and not hf:
        s_ = SNAP[f]
        if s_[0] and s_[2] and not (s_[1] or s_[3]):
            Fn += [[f[0], f[1], f[2]], [f[0], f[2], f[3]]]; HEADFn += [False, False]; split_n += 1; continue
        if s_[1] and s_[3] and not (s_[0] or s_[2]):
            Fn += [[f[1], f[2], f[3]], [f[1], f[3], f[0]]]; HEADFn += [False, False]; split_n += 1; continue
    Fn.append(f); HEADFn.append(hf)
Fu, HEADF = Fn, np.array(HEADFn)
# hidden-surface removal: the skin FEET (faces whose verts are all foot / ball dominated) sit inside the boot feet
# (the boot foot is reshaped: pointed toe, no toes); deleting them avoids skin-vs-boot-lining crossings. The open
# ankle ring stays inside the boot shaft.
footv_ = np.array([n.startswith(("foot", "ball")) for n in domn_v])
keepf = [not footv_[f].all() for f in Fu]
removed_feet = int(len(Fu) - sum(keepf))
Fu = [f for f, k in zip(Fu, keepf) if k]; HEADF = HEADF[np.array(keepf)]
print("FEET_REMOVED", removed_feet)
F = Fu
fc = np.array([TPL[f].mean(0) for f in Fu])
fdom = []
for f in Fu:
    ns = list(domn_v[f]); fdom.append(max(set(ns), key=ns.count))
RF = RG.regions(fc, np.array(fdom, dtype=object))
fm = [rn[int(r)] for r in RF]
print("TRIMSPLIT", split_n)
skin_ob = make_obj("skin", V, F, W, fm)
# the head's UVs (the hybrid's own hm08 UVs) on the head faces, a planar fallback elsewhere (no bake this stage)
me = skin_ob.data
uvl = me.uv_layers.new(name="UVMap")
HUV = ZB["HUV"]
uvs = np.zeros((len(me.loops), 2), np.float32)
hk = 0
for p in me.polygons:
    if HEADF[p.index]:
        for k, li in enumerate(p.loop_indices):
            uvs[li] = HUV[hk][k] if k < 4 else HUV[hk][0]
        hk += 1
    else:
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            uvs[li] = (co.x * 0.1 + 0.5, co.z * 0.1)
uvl.data.foreach_set("uv", uvs.ravel())

# ---- eyeballs (placeholder spheres from the hybrid's eyeball centres / radius: the face agent owns the real eyes)
parts = {"skin": skin_ob}
for k, (c, r) in enumerate(zip(ZB["ball_c"], ZB["ball_r"])):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=float(r), location=tuple(c))
    e = bpy.context.active_object
    e.name = "eye." + ("L" if c[0] > 0 else "R")
    e.data.materials.append(mat("eye"))
    e.parent = arm
    vg = e.vertex_groups.new(name="head"); vg.add(list(range(len(e.data.vertices))), 1.0, "REPLACE")
    mo = e.modifiers.new("Armature", "ARMATURE"); mo.object = arm
    for p in e.data.polygons:
        p.use_smooth = True
    parts[e.name] = e

for nm in [str(n) for n in ZA["names"]]:
    ob = make_obj(nm, ZA[nm + "_V"], ZA[nm + "_F"], ZA[nm + "_W"], [str(m) for m in ZA[nm + "_MAT"]],
                  smooth=nm not in ("collar", "gem"))            # the collar / gem: flat-shaded planar facets
    parts[nm] = ob

# ---- report
def tris(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


body_rep = json.load(open(os.path.join(C.WORK, "body.json")))
arm_rep = json.load(open(os.path.join(C.WORK, "armour.json")))
inputs = {"s7": C.file_sha(C.S7_GLB), "hyb_fit": body_rep["hyb_sha"], "mpfb_base": C.file_sha(C.MPFB_BASE),
          "palette": C.file_sha(os.path.join(C.UNIT_DIR, "palettes", "vampwarrior", "v8_forms.json"))}
scripts = {os.path.basename(p): C.file_sha(p) for p in
           [os.path.join(C.HERE, "vampwarrior_v8_%s.py" % s) for s in
            ("cfg", "regions", "s7prep", "mpfb", "body", "armour", "assemble")]}
part_list = {n: {"tris": tris(o), "verts": len(o.data.vertices)} for n, o in parts.items()}
total = sum(v["tris"] for v in part_list.values())
rep = {"stage": "v8_forms", "config_digest": C.cfg_digest(inputs), "inputs_sha": inputs, "scripts_sha": scripts,
       "config": C.CFG, "frame": C.CFG["frame"], "parts": part_list, "tris_total": total,
       "head": body_rep["head"], "s7_registration": body_rep["s7_registration"], "pose_to_s7": body_rep["pose_to_s7"],
       "fit": body_rep["fit"], "skin": body_rep["skin"], "joints_moved_u": body_rep["joints_moved_u"],
       "armour": arm_rep, "skin_feet_removed_faces": removed_feet, "bind_pose": "MPFB A-pose (arms ~47 deg below horizontal, fingers as MPFB)",
       "bake_sources": {
           "skin.suit": "s7 albedo/normal on the bodysuit (torso sleeves, high neck): s7 faces within 0.05 u of the skin",
           "skin.face": "the hybrid's own bake (hybrid_albedo.png / hybrid_normal.png) -- face agent",
           "skin.skin (thighs)": "flat pale skin (s7's thigh texels are pink: do NOT bake them)",
           "boot.*": "s7 boot faces (knee / shin trims, toe) along the shell normal", "knee_plate.*": "s7 knee plates",
           "gauntlet.*": "s7 forearm + cuff faces", "bodice": "s7 bust plates + corset ribs + pointed tips (silver trims)", "pauldron.*": "s7 shoulder plates (non-cape faces only)",
           "belt / belt_ring.*": "s7 belt + rings", "collar": "s7 collar outer / lining (fused to the neck in s7: bake by ray along the collar normal only)",
           "loin / loin_under": "s7 front panel; the red under-panel from the sheet colour (s7's is cape-labelled)",
           "gem": "flat red (sheet)"},
       "seconds": round(time.time() - t0, 1)}
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(C.OUT, "vampwarrior_v8_forms.blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(C.OUT, "vampwarrior_v8_forms.glb"), export_format="GLB",
                          export_skins=True, export_animations=False, export_apply=False)
json.dump(rep, open(os.path.join(C.OUT, "vampwarrior_v8_forms.json"), "w"), indent=1)
print("ASSEMBLE", json.dumps(part_list), "total", total, "digest", rep["config_digest"])
