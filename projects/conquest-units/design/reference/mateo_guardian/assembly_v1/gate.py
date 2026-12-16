"""Fit / intersection gate numbers. blender -b guardian_asm_v1.blend --python gate.py -- <out.json>
- joint residuals: fit.json (uniform scale + y shift of s11 vs mateo_rig features);
- gd_body vs gd_head: triangle-pair intersections (BVH overlap) and body verts inside / within 1 mm of the head (neck zone);
- helm: intersections with head / hair / eyes, min + p5 clearance head-skin -> helm and eyes, head verts in front of the
  mask (poke-through test: ray from the head axis outward through each face vert hits the helm before reaching it? no ->
  the vert is outside);
- crest vs hair, tail vs body (outside the root), gloves vs body."""
import bpy, bmesh, sys, os, json, math
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
OUT = sys.argv[sys.argv.index("--") + 1]; HERE = os.path.dirname(os.path.abspath(OUT))
def bvh(name, sel=None):
    o = bpy.data.objects[name]; bm = bmesh.new(); bm.from_mesh(o.data); bm.transform(o.matrix_world)
    if sel:
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if not sel(f.calc_center_median())], context="FACES")
    t = BVHTree.FromBMesh(bm); return t, bm
R = {"fit": json.load(open(os.path.join(HERE, "fit.json")))}
neck = lambda c: c.z > 1.12 and math.hypot(c.x, c.y + 0.004) < 0.13
headz = lambda c: c.z > 1.15
tb, bb = bvh("gd_body", neck); th, hb = bvh("gd_head"); tr, rb = bvh("gd_hair"); tc, cb = bvh("gd_hair_cap")
tH, Hb = bvh("gd_helm"); tE, Eb = bvh("gd_eyes"); tF, Fb = bvh("gd_helm_crest"); tT, Tb = bvh("gd_tail"); tG, Gb = bvh("gd_gloves")
tB_all, Ball = bvh("gd_body")
def ov(a, b): return len(a.overlap(b))
R["intersections_tri_pairs"] = {"body_neck_x_head": ov(tb, th), "helm_x_head": ov(tH, th), "helm_x_hair": ov(tH, tr), "helm_x_hair_cap": ov(tH, tc),
    "eyes_x_head": ov(tE, th), "eyes_x_helm": ov(tE, tH), "crest_x_hair": ov(tF, tr), "crest_x_helm": ov(tF, tH), "gloves_x_body": ov(tG, tB_all),
    "tail_x_body": ov(tT, tB_all)}
# body verts inside / near the head (neck zone)
ins = near = 0
for v in bb.verts:
    hit = th.find_nearest(v.co)
    if hit[0] is None: continue
    if hit[3] < 0.001: near += 1
    elif (v.co - hit[0]).dot(hit[1]) < 0 and hit[3] < 0.01: ins += 1
R["body_verts_near_head_1mm"] = near; R["body_verts_inside_head"] = ins
# clearance skin -> helm (head verts under the helm footprint: z 1.29-1.52, front + sides)
d = []; poke = 0; n = 0
for v in hb.verts:
    if not (1.30 < v.co.z < 1.50): continue
    hit = tH.find_nearest(v.co, 0.05)
    if hit[0] is None: continue
    n += 1; d.append(hit[3])
    o = Vector((0, -0.005, v.co.z)); dr = (v.co - o); dr.z = 0
    if dr.length < 1e-4: continue
    dr.normalize(); h2 = tH.ray_cast(o, dr, 0.3)
    if h2[0] is not None and (h2[0] - o).length < (v.co - o).length - 0.0005:
        # a helm face lies between the axis and this head vert along the ray -> the vert is outside that shell
        h3 = tH.ray_cast(v.co + dr * 0.0002, dr, 0.05)
        if h3[0] is None: poke += 1
d = np.array(d)
R["helm_clearance_head_mm"] = {"verts_checked": n, "min": round(1000 * d.min(), 2) if len(d) else None, "p5": round(1000 * np.percentile(d, 5), 2) if len(d) else None,
                               "head_verts_outside_helm_shell": poke}
de = []
for v in Eb.verts:
    hit = th.find_nearest(v.co, 0.03)
    if hit[0] is not None: de.append(hit[3])
de = np.array(de); R["eye_lens_to_head_mm"] = {"min": round(1000 * de.min(), 2), "p5": round(1000 * np.percentile(de, 5), 2)}
# hair verts outside the helm surface inside its footprint (the helm field) are allowed only above / below its edges
R["objects"] = {o.name: {"verts": len(o.data.vertices), "tris": sum(len(p.vertices) - 2 for p in o.data.polygons),
                         "bbox_z": [round(min((o.matrix_world @ v.co).z for v in o.data.vertices), 3), round(max((o.matrix_world @ v.co).z for v in o.data.vertices), 3)]}
                for o in bpy.data.objects if o.type == "MESH"}
R["hair_faces"] = {"copy": len(bpy.data.objects["gd_hair"].data.polygons), "original": 17999,
                   "deleted_hidden": 17999 - len(bpy.data.objects["gd_hair"].data.polygons)}
json.dump(R, open(OUT, "w"), indent=1); print("GATE", json.dumps({k: v for k, v in R.items() if k not in ("fit", "objects")}))
