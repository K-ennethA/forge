"""vampwarrior_clip_bl.py : Blender-side helpers for the clips_v1 lane (import inside Blender only).

open_rig(): opens rig_v1b (never saved over); pose_frame(): local quats / pelvis location onto the pose bones;
key_action(): bakes {bone: (quat (F,4), loc (F,3))} into a named action; skeleton_obj(): the source mocap skeleton as a
curve object; cam_render(): one workbench / eevee still; clearance(): cape / hair verts inside the posed body.
"""
import os, math, json
import numpy as np
import bpy, bmesh
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree
if os.environ.get("VW_RIG", "v1b") == "v1e":        # rig_v1e: v1d + hip helper bones (drop 2)
    import vampwarrior_rig_v1e_common as C
elif os.environ.get("VW_RIG", "v1b") == "v1d":        # rig_v1d: joint + weight audit (artist feedback 2)
    import vampwarrior_rig_v1d_common as C
elif os.environ.get("VW_RIG", "v1b") == "v1c":        # rig_v1c: hip joints at the true sockets (artist feedback, drop 1)
    import vampwarrior_rig_v1c_common as C
else:
    import vampwarrior_rig_v1b_common as C
import vampwarrior_clip_lib as CL

ROOT = C.ROOT
CLIPS = C.VW + "/clips_v1"
CW = CLIPS + "/work"
CR = CLIPS + "/renders"
SRC = "C:/forge-assets/work/vw_clips_v1/src"         # extracted BVH copies (originals untouched)
MESH_NAMES = ("vw_body", "vw_cape", "vw_head", "vw_hair", "vw_hair_cap", "vw_sword")


def open_rig():
    bpy.ops.wm.open_mainfile(filepath=C.RIG_BLEND)
    rig = bpy.data.objects["vampwarrior_rig"]
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
    rest, order = CL.rest_from_blender(rig)
    return rig, rest, order


def grip_quats():
    g = json.load(open(C.POSES_V1))["grip"]["carry"]
    qx = lambda d: np.array(Quaternion((1, 0, 0), math.radians(d)))
    t1 = Quaternion((0, 0, 1), math.radians(g["thumb_01_z_deg"])) @ Quaternion((1, 0, 0), math.radians(g["thumb_01_x_deg"]))
    return {"fingers_01_r": qx(g["fingers_01_deg"]), "fingers_02_r": qx(g["fingers_02_deg"]),
            "thumb_01_r": np.array(t1), "thumb_02_r": qx(g["thumb_02_deg"]),
            "fingers_01_l": qx(22), "fingers_02_l": qx(28), "thumb_01_l": qx(8), "thumb_02_l": qx(12)}


def reset_pose(rig):
    for pb in rig.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0); pb.location = (0, 0, 0); pb.scale = (1, 1, 1)


def pose_frame(rig, local, i, extra=None):
    reset_pose(rig)
    for n, (q, l) in local.items():
        pb = rig.pose.bones[n]
        pb.rotation_quaternion = tuple(q[i])
        if n == "pelvis":
            pb.location = tuple(l[i])
    if extra:
        for n, q in extra.items():
            rig.pose.bones[n].rotation_quaternion = tuple(q)
    bpy.context.view_layer.update()


def key_action(rig, name, local, fps=30, loc_bones=("pelvis",), extra=None):
    """local: {bone: (q (F,4), loc (F,3))}; every pose bone gets keys on every frame (rest for the undriven ones)."""
    sc = bpy.context.scene
    sc.render.fps = fps; sc.render.fps_base = 1.0
    act = bpy.data.actions.new(name)
    rig.animation_data_create(); rig.animation_data.action = act
    F = len(next(iter(local.values()))[0])
    for i in range(F):
        reset_pose(rig)
        for n, (q, l) in local.items():
            pb = rig.pose.bones[n]; pb.rotation_quaternion = tuple(q[i])
            if n in loc_bones:
                pb.location = tuple(l[i])
        if extra:
            for n, q in extra.items():
                rig.pose.bones[n].rotation_quaternion = tuple(q)
        for pb in rig.pose.bones:
            pb.keyframe_insert("rotation_quaternion", frame=i)
            pb.keyframe_insert("location", frame=i)
            pb.keyframe_insert("scale", frame=i)
    act.use_fake_user = True
    try:
        act.use_cyclic = True
    except Exception:
        pass
    return act


def skeleton_obj(name, P, parent, frame, color=(0.9, 0.35, 0.1, 1), r=0.012):
    """source skeleton (joints P (F,J,3) in target frame) at one frame as a beveled curve"""
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = r; cu.bevel_resolution = 2
    for j, p in enumerate(parent):
        if p < 0:
            continue
        a, b = P[frame, p], P[frame, j]
        if np.linalg.norm(b - a) < 1e-4:
            continue
        sp = cu.splines.new("POLY"); sp.points.add(1)
        sp.points[0].co = (*a, 1); sp.points[1].co = (*b, 1)
    ob = bpy.data.objects.new(name, cu); bpy.context.scene.collection.objects.link(ob)
    m = bpy.data.materials.new(name + "_m"); m.diffuse_color = color
    cu.materials.append(m)
    return ob


def floor_obj(size=6.0, step=0.25, y0=0.0):
    """a ground grid (thin bars) so foot sliding shows"""
    bm = bmesh.new()
    n = int(size / step)
    for k in range(-n, n + 1):
        for axis in (0, 1):
            w = 0.006 if k % 4 else 0.012
            if axis == 0:
                x0, x1, y_0, y_1 = -size, size, k * step - w, k * step + w
            else:
                x0, x1, y_0, y_1 = k * step - w, k * step + w, -size, size
            vs = [bm.verts.new((x0, y_0 + y0, 0.001)), bm.verts.new((x1, y_0 + y0, 0.001)),
                  bm.verts.new((x1, y_1 + y0, 0.001)), bm.verts.new((x0, y_1 + y0, 0.001))]
            bm.faces.new(vs)
    me = bpy.data.meshes.new("grid"); bm.to_mesh(me)
    ob = bpy.data.objects.new("grid", me); bpy.context.scene.collection.objects.link(ob)
    m = bpy.data.materials.new("grid_m"); m.diffuse_color = (0.12, 0.12, 0.12, 1)
    me.materials.append(m)
    # base plane
    bpy.ops.mesh.primitive_plane_add(size=size * 2, location=(0, y0, 0))
    pl = bpy.context.active_object; pl.name = "ground"
    pm = bpy.data.materials.new("ground_m"); pm.diffuse_color = (0.55, 0.55, 0.55, 1)
    pl.data.materials.append(pm)
    return ob, pl


def set_cam(c, az, el=0.08, dist=4.6, lens=60):
    sc = bpy.context.scene
    cam = sc.camera
    if cam is None:
        cam = bpy.data.objects.new("clip_cam", bpy.data.cameras.new("clip_cam"))
        sc.collection.objects.link(cam); sc.camera = cam
    cam.data.lens = lens; cam.data.clip_start = 0.01; cam.data.clip_end = 100
    a = math.radians(az)
    d = Vector((math.sin(a), -math.cos(a), el)).normalized()
    cam.location = Vector(c) + d * dist
    cam.rotation_euler = (Vector(c) - cam.location).to_track_quat("-Z", "Y").to_euler()
    return cam


def setup_wb(res=(640, 800), color_type="SINGLE"):
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sc.render.resolution_x, sc.render.resolution_y = res; sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sh = sc.display.shading
    sh.light = "STUDIO"; sh.show_cavity = False; sh.show_shadows = False
    sh.background_type = "WORLD"
    w = sc.world or bpy.data.worlds.new("clip_world")
    sc.world = w
    w.color = (0.42, 0.42, 0.42)
    sh.color_type = color_type
    if color_type == "SINGLE":
        sh.single_color = (0.72, 0.72, 0.72)
    try:
        sc.view_settings.view_transform = "Standard"
    except Exception:
        pass


def render(path):
    sc = bpy.context.scene
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def show_only(objs):
    keep = set(objs)
    for o in bpy.context.scene.objects:
        if o.type in ("MESH", "CURVE"):
            o.hide_render = o not in keep


# ------------------------------------------------------------------------------------------------- clearance
def _evaluated_verts(o, dg):
    oe = o.evaluated_get(dg); me = oe.to_mesh()
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co)
    oe.to_mesh_clear()
    M = np.array(o.matrix_world)
    return co.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]


def body_bvh(dg):
    o = bpy.data.objects["vw_body"]
    oe = o.evaluated_get(dg)
    bm = bmesh.new(); bm.from_object(oe, dg); bm.transform(o.matrix_world)
    t = BVHTree.FromBMesh(bm); bm.free()
    return t


DIRS = [Vector(d) for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1),
                             (0.577, 0.577, 0.577), (-0.577, -0.577, 0.577))]


def inside_depth(tree, P):
    """depth > 0 = inside the body: the nearest-surface distance for points where a majority of 8 rays first hit a
    BACK face (robust on the open body mesh: neck opening / cut rims flip a plain nearest-normal sign test)"""
    out = np.full(len(P), -1.0)
    for i, p in enumerate(P):
        v = Vector(p)
        back = hits = 0
        for d in DIRS:
            loc, nrm, fi, dist = tree.ray_cast(v + d * 1e-5, d, 0.6)
            if loc is None:
                continue
            hits += 1
            if nrm.dot(d) > 0:
                back += 1
        if hits >= 5 and back >= 5:
            out[i] = tree.find_nearest(v)[3]
    return out


def clearance_frames(rig, local, frames, extra=None, parts=("vw_cape", "vw_hair"), sub=2):
    """per frame: verts of each part inside the posed body (deeper than 3 mm and not already inside at rest).
    sub: every sub-th vertex (speed); counts are scaled back up."""
    dg = bpy.context.evaluated_depsgraph_get()
    reset_pose(rig); bpy.context.view_layer.update(); dg.update()
    tree = body_bvh(dg)
    base = {}
    for pn in parts:
        V = _evaluated_verts(bpy.data.objects[pn], dg)[::sub]
        base[pn] = inside_depth(tree, V) > 0.003
    res = []
    for f in frames:
        pose_frame(rig, local, f, extra); dg.update()
        tree = body_bvh(dg)
        row = {"frame": int(f)}
        for pn in parts:
            V = _evaluated_verts(bpy.data.objects[pn], dg)[::sub]
            d = inside_depth(tree, V)
            m = (d > 0.003) & ~base[pn]
            far = m & (d > 0.25)
            j = int(np.argmax(np.where(m, d, -1))) if m.any() else -1
            row[pn] = {"verts_in_body": int(m.sum()) * sub, "deepest_mm": round(float(d[m].max() * 1000), 1) if m.any() else 0.0,
                       "sign_flip_far": int(far.sum()) * sub, "deepest_at": np.round(V[j], 3).tolist() if j >= 0 else None,
                       "over_10mm": int((m & (d > 0.01)).sum()) * sub, "over_30mm": int((m & (d > 0.03)).sum()) * sub}
        res.append(row)
    return res
