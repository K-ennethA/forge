"""vampwarrior_rig_v1d_audit.py (Blender, background) -- <rig blend> <out prefix> : the JOINT AUDIT.

Renders the rest mesh (body + head, clay at ~40 % opacity, EEVEE) with a coloured marker on every deform joint of the
body skeleton (front + side), and measures each limb joint against the mesh: the body cross-section in the plane through
the joint perpendicular to the bone -> the joint's offset from the section centroid (off-axis error) and the section
radius; plus the arm / leg axis fits (centroids of sections along the upper arm / thigh, extended to the joint).
out: <prefix>_front.png, <prefix>_side.png, <prefix>.json
"""
import sys, os, json, math
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import numpy as np
import bpy, bmesh
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
BLEND, PREFIX = a[0], a[1]
bpy.ops.wm.open_mainfile(filepath=BLEND)
rig = bpy.data.objects["vampwarrior_rig"]
sc = bpy.context.scene
body = bpy.data.objects["vw_body"]
V = np.array([v.co for v in body.data.vertices]) @ np.array(body.matrix_world)[:3, :3].T + np.array(body.matrix_world)[:3, 3]
B = {b.name: (np.array(b.head_local), np.array(b.tail_local)) for b in rig.data.bones}
JOINTS = ["pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head"] + \
    [p + s for s in ("_l", "_r") for p in ("clavicle", "upperarm", "lowerarm", "hand", "thigh", "calf", "foot", "ball")]


def section(p, d, rmax=0.16, slab=0.006):
    d = d / np.linalg.norm(d)
    q = V - p
    t = q @ d
    rad = q - np.outer(t, d)
    rr = np.linalg.norm(rad, axis=1)
    m = (np.abs(t) < slab) & (rr < rmax)
    if m.sum() < 8:
        return None
    # keep the connected blob around the joint: radial distance below 1.6 x the median
    med = np.median(rr[m]); m &= rr < 1.8 * med + 0.01
    c = V[m].mean(0)
    return {"centroid": c, "n": int(m.sum()), "radius_med": float(np.median(np.linalg.norm(V[m] - c, axis=1)))}


rep = {"blend": BLEND, "joints": {}}
for j in JOINTS:
    h, t = B[j]
    par = rig.data.bones[j].parent
    d = (t - h) if par is None or j.startswith(("spine", "neck", "head", "pelvis")) else (t - h) + (B[par.name][1] - B[par.name][0])
    s = section(h, d)
    row = {"pos": np.round(h, 3).tolist()}
    if s:
        off = h - s["centroid"]
        row.update({"section_centroid": np.round(s["centroid"], 3).tolist(), "offset_from_centroid_m": np.round(off, 3).tolist(),
                    "offset_norm_m": round(float(np.linalg.norm(off)), 3), "section_radius_m": round(s["radius_med"], 3)})
    rep["joints"][j] = row
# limb axis fits: centroids along the upper arm / thigh (25 / 50 / 75 %), line extended to the joint's height
for s_ in ("_l", "_r"):
    for bone, parent_note in (("upperarm", "shoulder"), ("thigh", "hip")):
        h, t = B[bone + s_]
        d = (t - h) / np.linalg.norm(t - h)
        cs = []
        for f in (0.25, 0.4, 0.55, 0.7):
            sc_ = section(h + (t - h) * f, d)
            if sc_:
                cs.append(sc_["centroid"])
        cs = np.array(cs)
        if len(cs) >= 2:
            c0 = cs.mean(0); u, sv, vt = np.linalg.svd(cs - c0); ax = vt[0] * np.sign(vt[0] @ d)
            # closest point on the fitted axis to the joint
            k = (h - c0) @ ax; foot = c0 + ax * k
            rep["joints"][bone + s_]["axis_fit"] = {"axis_dir": np.round(ax, 3).tolist(), "bone_dir": np.round(d, 3).tolist(),
                                                    "angle_bone_vs_mesh_axis_deg": round(math.degrees(math.acos(min(1, abs(ax @ d)))), 1),
                                                    "joint_off_axis_m": round(float(np.linalg.norm(h - foot)), 3),
                                                    "closest_axis_point_at_joint": np.round(foot, 3).tolist()}

# ------------------------------------------------------------------------------------------------ render
for o in sc.objects:
    if o.type == "MESH":
        o.hide_render = o.name not in ("vw_body", "vw_head")
mat = bpy.data.materials.new("audit_clay"); mat.use_nodes = True
bs = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
bs.inputs["Base Color"].default_value = (0.75, 0.75, 0.75, 1); bs.inputs["Alpha"].default_value = 0.4
try:
    mat.surface_render_method = "BLENDED"
except Exception:
    mat.blend_method = "BLEND"
for n in ("vw_body", "vw_head"):
    o = bpy.data.objects[n]
    o.data.materials.clear(); o.data.materials.append(mat)
    for m in o.modifiers:
        if m.type == "ARMATURE":
            m.show_render = False
COL = {"spine": (1, 1, 0), "clavicle": (1, 0.5, 0), "upperarm": (1, 0, 0), "lowerarm": (1, 0, 1), "hand": (0.6, 0, 1),
       "thigh": (0, 0.4, 1), "calf": (0, 1, 1), "foot": (0, 1, 0), "ball": (0.5, 1, 0.5)}
for j in JOINTS:
    key = next((k for k in COL if j.startswith(k)), "spine")
    m = bpy.data.materials.new("j_" + j); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission"); em.inputs[0].default_value = (*COL[key], 1); em.inputs[1].default_value = 3
    out = nt.nodes.new("ShaderNodeOutputMaterial"); nt.links.new(em.outputs[0], out.inputs[0])
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.014, location=tuple(B[j][0]))
    sp = bpy.context.active_object; sp.data.materials.append(m)
    # bone stick
    h, t = B[j]
    L = float(np.linalg.norm(t - h))
    bpy.ops.mesh.primitive_cylinder_add(radius=0.004, depth=L, location=tuple((h + t) / 2))
    cy = bpy.context.active_object
    cy.rotation_mode = "QUATERNION"; cy.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(Vector(t - h))
    cy.data.materials.append(m)
sc.render.engine = "BLENDER_EEVEE"
w = sc.world or bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.25, 0.25, 0.27, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
sc.render.resolution_x, sc.render.resolution_y = 900, 1500
try:
    sc.view_settings.view_transform = "Standard"
except Exception:
    pass
ld = bpy.data.lights.new("k", "SUN"); ld.energy = 3; lo = bpy.data.objects.new("k", ld); sc.collection.objects.link(lo)
lo.rotation_euler = (0.8, 0, 0.5)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = "ORTHO"; cam.data.ortho_scale = 2.15
for nm, loc, rot in (("front", (0, -5, 1.02), (math.pi / 2, 0, 0)), ("side", (5, 0, 1.02), (math.pi / 2, 0, math.pi / 2))):
    cam.location = loc; cam.rotation_euler = rot
    sc.render.filepath = PREFIX + "_%s.png" % nm
    bpy.ops.render.render(write_still=True)
json.dump(rep, open(PREFIX + ".json", "w"), indent=1)
for j, r in rep["joints"].items():
    print("J %-12s pos %s off %s r %s %s" % (j, r["pos"], r.get("offset_from_centroid_m"), r.get("section_radius_m"),
                                         ("axis " + json.dumps(r["axis_fit"])) if "axis_fit" in r else ""))
