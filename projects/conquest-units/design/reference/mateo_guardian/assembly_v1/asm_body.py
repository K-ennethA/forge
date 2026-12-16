"""Guardian assembly v1, stage 1 (body): blender -b guardian_master_s11.blend --python asm_body.py -- <rig_v2.blend> <out.blend>
1. s11 (raw Pixal3D) -> ONE uniform scale about the floor + a y shift (fit.json, from measure.py / fit_scale.py) -> gd_body.
2. COPIES of mt_head / mt_hair / mt_hair_cap at their rig-v2 rest positions (unparented, armature modifier removed, vertex
   groups kept) -> gd_head / gd_hair / gd_hair_cap.  The originals in rig_v2.blend are never touched.
3. s11 cuts: head + helm above the collar, the neck skin (incl. the collar's V), back hair, the tail (mint, behind the
   back), the mitten hands below a plane across the forearm at the vambrace cuff.
4. Neck (copy only, hidden region, as the civilian assembly did): the neck bottom stretched down into the chest and
   pushed / pulled to 2 mm inside the collar's inner surface (per vertex, horizontal ray from the neck axis).
5. gd_gloves: Mateo's hands (mt_body faces below a plane across his forearm, copied) + a cuff tube extruded from the
   wrist ring up the forearm into the vambrace (radius from the s11 cut ring), capped; black glove material.
6. gd_body material: the corrected base colour + authored metal / rough map (palette.py)."""
import bpy, bmesh, sys, os, json, math
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

a = sys.argv[sys.argv.index("--") + 1:]; RIG, OUT = a[0], a[1]
HERE = os.path.dirname(os.path.abspath(OUT)); FIT = json.load(open(os.path.join(HERE, "fit.json")))
S, TY = FIT["scale_used"], FIT["ty"]
LOG = {"scale": S, "ty": TY}

# ---------------------------------------------------------------- 1. body
body = [o for o in bpy.data.objects if o.type == "MESH"][0]; body.name = "gd_body"; body.data.name = "gd_body"
body.data.transform(Matrix.Translation((0, TY, 0)) @ Matrix.Diagonal((S, S, S, 1)) @ body.matrix_world); body.matrix_world = Matrix()

# ---------------------------------------------------------------- 2. copies of the civilian head / hair (+ body for hands)
with bpy.data.libraries.load(RIG) as (src, dst):
    dst.objects = [n for n in src.objects if n in ("mt_head", "mt_hair", "mt_hair_cap", "mt_body")]
for o in dst.objects:
    bpy.context.scene.collection.objects.link(o)
bpy.context.view_layer.update()
REN = {"mt_head": "gd_head", "mt_hair": "gd_hair", "mt_hair_cap": "gd_hair_cap", "mt_body": "tmp_mt_body"}
for o in list(dst.objects):
    Mw = o.matrix_world.copy(); o.parent = None; o.data = o.data.copy()
    if o.data.shape_keys:   # keep only the basis (the rest shape)
        o.shape_key_clear()
    o.data.transform(Mw); o.matrix_world = Matrix()
    for m in list(o.modifiers): o.modifiers.remove(m)
    o.name = REN[o.name]; o.data.name = o.name
for o in list(bpy.data.objects):
    if o.type == "ARMATURE": bpy.data.objects.remove(o)
head = bpy.data.objects["gd_head"]; hair = bpy.data.objects["gd_hair"]; cap = bpy.data.objects["gd_hair_cap"]; mtb = bpy.data.objects["tmp_mt_body"]

# ---------------------------------------------------------------- texture sampling helpers
def base_node(o):
    for m in o.data.materials:
        for n in m.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.outputs[0].links and n.outputs[0].links[0].to_socket.name == "Base Color": return n
def face_colours(o, bm):
    im = base_node(o).image; W, H = im.size; px = np.array(im.pixels[:], np.float32).reshape(H, W, 4)[:, :, :3]
    uvl = bm.loops.layers.uv.active; out = np.zeros((len(bm.faces), 3), np.float32)
    for i, f in enumerate(bm.faces):
        u = sum((l[uvl].uv for l in f.loops), Vector((0, 0))) / len(f.loops)
        out[i] = px[int(u.y * (H - 1)) % H, int(u.x * (W - 1)) % W]
    return out
def hsv(c):
    mx = c.max(1); mn = c.min(1); d = mx - mn; s = np.where(mx > 0, d / np.maximum(mx, 1e-6), 0)
    r, g, b = c[:, 0], c[:, 1], c[:, 2]; h = np.zeros_like(mx); m = d > 1e-6
    hr = (mx == r) & m; hg = (mx == g) & m & ~hr; hb = m & ~hr & ~hg
    h[hr] = ((g - b)[hr] / d[hr]) % 6; h[hg] = (b - r)[hg] / d[hg] + 2; h[hb] = (r - g)[hb] / d[hb] + 4
    return h * 60, s, mx

# ---------------------------------------------------------------- 3. s11 cuts
NCY = -0.004     # neck axis (neck_01 bone y)
bm = bmesh.new(); bm.from_mesh(body.data); bm.faces.ensure_lookup_table()
col = face_colours(body, bm); Hh, Ss, Vv = hsv(col)
cen = np.array([f.calc_center_median()[:] for f in bm.faces])
rn = np.hypot(cen[:, 0], cen[:, 1] - NCY)
skin = (Hh > 15) & (Hh < 45) & (Ss > 0.25) & (Ss < 0.75) & (Vv > 0.3) & (cen[:, 1] < 0.03)
hairc = (Ss < 0.25) & (Vv < 0.2)
kill = np.zeros(len(cen), bool); why = {}
def mark(m, k): global kill; m = m & ~kill; why[k] = int(m.sum()); kill |= m
mark(cen[:, 2] > 1.272, "above_collar")
# s11's own neck: skin-coloured faces inside (or within 4 mm outside) Mateo's neck (radius per 15 deg / 5 mm from the
# original head verts; below his neck bottom the bottom ring's radius, as the copy's neck is stretched down to 1.165)
HV = np.array([v.co[:] for v in head.data.vertices]); hang = np.degrees(np.arctan2(HV[:, 0], HV[:, 1] - NCY)) % 360
hr_ = np.hypot(HV[:, 0], HV[:, 1] - NCY); NR = np.zeros((24, 41))
for i in range(24):
    ma = np.abs(((hang - (i * 15 + 7.5)) + 180) % 360 - 180) < 9
    for j in range(41):
        z = 1.10 + j * 0.005; m = ma & (np.abs(HV[:, 2] - max(z, HV[:, 2].min() + 0.003)) < 0.004)
        NR[i, j] = hr_[m].max() if m.sum() else 0
def neck_r(an, z):
    return NR[(an // 15).astype(int) % 24, np.clip(((z - 1.10) / 0.005).round().astype(int), 0, 40)]
ang0 = np.degrees(np.arctan2(cen[:, 0], cen[:, 1] - NCY)) % 360
mark(skin & (cen[:, 2] > 1.10) & (cen[:, 1] < 0.06) & (rn < neck_r(ang0, cen[:, 2]) + 0.004), "neck_skin")
mark(hairc & (cen[:, 2] > 1.20) & (rn < 0.15), "hair_bits")
# collar top per angle: max z of the kept collar faces in the neck band; anything above it + 3 mm goes
ang = np.degrees(np.arctan2(cen[:, 0], cen[:, 1] - NCY)) % 360       # 0 = back (+y), 180 = front
collarc = (((Hh > 150) & (Hh < 260)) | ((Hh > 42) & (Hh < 75) & (Ss > 0.55)) | (Vv < 0.12)) & ~((Ss < 0.25) & (Vv < 0.2))
# leftovers of s11's face / chin / neck that are not collar-coloured (pale, skin) above the V bottom
mark(~collarc & (cen[:, 2] > 1.17) & (rn < 0.10) & (cen[:, 1] < 0.08), "neck_noncollar")
band = ~kill & collarc & (Vv >= 0.12) & (cen[:, 2] > 1.15) & (rn > 0.035) & (rn < 0.11)
ctop = np.full(36, np.nan)
for i in range(36):
    m = band & (np.abs(((ang - (i * 10 + 5)) + 180) % 360 - 180) < 5)
    if m.sum() > 5: ctop[i] = np.percentile(cen[m, 2], 99)
LOG["collar_top_by_10deg_from_back"] = [None if np.isnan(v) else round(float(v), 3) for v in ctop]
# tail: mint faces behind the back, grown through connected mint-ish faces
mint = (Hh > 135) & (Hh < 185) & (Ss > 0.25) & (Vv > 0.35)
cand = (Hh > 120) & (Hh < 195) & (Ss > 0.15) & (Vv > 0.25) & (cen[:, 1] > 0.0) & (cen[:, 2] > 0.78) & (cen[:, 0] > -0.08)
seed = mint & cand & (cen[:, 1] > 0.06)
idx = {f: i for i, f in enumerate(bm.faces)}; tail = np.zeros(len(cen), bool); stack = list(np.where(seed)[0])
for i in stack: tail[i] = True
while stack:
    i = stack.pop(); f = bm.faces[i]
    for e in f.edges:
        for g in e.link_faces:
            j = idx[g]
            if not tail[j] and cand[j]: tail[j] = True; stack.append(j)
mark(tail, "tail")
LOG["tail_bbox"] = [cen[tail].min(0).round(3).tolist(), cen[tail].max(0).round(3).tolist()] if tail.any() else None
# mitten hands: below a plane across each forearm at the vambrace cuff (s11 z 0.848 -> scaled), normal = forearm axis
CUFF = {}
for sg in (1, -1):
    V = np.array([v.co[:] for v in bm.verts])
    def centre_at(z):
        m = (np.abs(V[:, 2] - z) < 0.004) & (sg * V[:, 0] > 0.2)
        return np.array([(V[m, 0].min() + V[m, 0].max()) / 2, (V[m, 1].min() + V[m, 1].max()) / 2, z])
    c1, c2 = centre_at(0.90 * S), centre_at(0.95 * S); ax = (c2 - c1) / np.linalg.norm(c2 - c1)   # up the forearm
    zc = 0.848 * S; p0 = c1 + ax * (zc - c1[2]) / ax[2]
    side = ((cen - p0) @ ax < 0) & (sg * cen[:, 0] > 0.22) & (cen[:, 2] < 0.95)
    mark(side, "hand_" + ("l" if sg > 0 else "r")); CUFF[sg] = (Vector(p0), Vector(ax))
    LOG["cuff_" + ("l" if sg > 0 else "r")] = {"p": p0.round(4).tolist(), "axis": ax.round(4).tolist()}
bmesh.ops.delete(bm, geom=[bm.faces[i] for i in np.where(kill)[0]], context="FACES")
bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
LOG["cut_faces"] = why
bm.to_mesh(body.data); bm.free(); body.data.update()

# ---------------------------------------------------------------- 4. neck (copy, hidden part only): the bottom stretched down
# into the chest (1.198 -> 1.165) so no gap shows under the collar; nothing above z 1.215 moves
Z0, ZB_N = 1.215, 1.165
zmin = min(v.co.z for v in head.data.vertices); kst = (Z0 - ZB_N) / max(Z0 - zmin, 1e-4); nst = 0
for v in head.data.vertices:
    if v.co.z < Z0: v.co.z = Z0 - (Z0 - v.co.z) * kst; nst += 1
head.data.update(); LOG["neck"] = {"stretched_verts": nst, "bottom_z": ZB_N}

# ---------------------------------------------------------------- 4b. a clean stand collar fitted to the neck (s11's own collar top
# is ragged and too tight for his neck): inner face 3 mm off the neck copy, 5 mm thick, V opening at the front (sheet)
CZB, CZT, CVB, CVA, CT, CGAP = 1.185, 1.260, 1.200, 24.0, 0.005, 0.003
HV = np.array([v.co[:] for v in head.data.vertices]); th_h = np.degrees(np.arctan2(HV[:, 0], -(HV[:, 1] - NCY))) % 360
r_h = np.hypot(HV[:, 0], HV[:, 1] - NCY); NB = 72; ZS = np.arange(CZB - 0.01, CZT + 0.02, 0.005)
NRc = np.zeros((NB, len(ZS)))
for j, z in enumerate(ZS):
    mz = np.abs(HV[:, 2] - z) < 0.004
    for i in range(NB):
        m = mz & (np.abs(((th_h - i * 5) + 180) % 360 - 180) < 6)
        NRc[i, j] = r_h[m].max() if m.sum() else 0
for j in range(len(ZS)):        # rows without verts: the nearest filled row
    if NRc[:, j].max() == 0:
        k = min((abs(k - j), k) for k in range(len(ZS)) if NRc[:, k].max() > 0)[1]; NRc[:, j] = NRc[:, k]
for i in range(NB):              # angular holes
    for j in range(len(ZS)):
        if NRc[i, j] == 0: NRc[i, j] = max(NRc[(i - 1) % NB, j], NRc[(i + 1) % NB, j])
NRd = np.array([[NRc[[(i + k) % NB for k in range(-2, 3)], j].max() for j in range(len(ZS))] for i in range(NB)])
NRs = np.array([[NRd[[(i + k) % NB for k in range(-2, 3)], j].mean() for j in range(len(ZS))] for i in range(NB)])
sel = (ZS >= 1.236) & (ZS <= 1.262); NRs[:] = NRs[:, sel].max(1)[:, None]      # a straight stand collar
def cr(th, z):    # collar inner radius at (deg from front, z)
    fi = (th % 360) / 5; i0 = int(fi) % NB; f = fi - int(fi); fj = np.clip((z - ZS[0]) / 0.005, 0, len(ZS) - 1.001); j0 = int(fj); g = fj - j0
    v = (NRs[i0, j0] * (1 - f) + NRs[(i0 + 1) % NB, j0] * f) * (1 - g) + (NRs[i0, j0 + 1] * (1 - f) + NRs[(i0 + 1) % NB, j0 + 1] * f) * g
    return v + CGAP
# s11's collar edge left at z 1.212 (everything above it near the neck goes): its radius per 5 deg, for the collar's sloped base
EZ = 1.212; BV = np.array([v.co[:] for v in body.data.vertices]); bth = np.degrees(np.arctan2(BV[:, 0], -(BV[:, 1] - NCY))) % 360
br = np.hypot(BV[:, 0], BV[:, 1] - NCY); EDGE = np.zeros(NB)
for i in range(NB):
    m = (np.abs(BV[:, 2] - (EZ - 0.006)) < 0.006) & (br < 0.11) & (np.abs(((bth - i * 5) + 180) % 360 - 180) < 4)
    EDGE[i] = np.percentile(br[m], 90) if m.sum() > 3 else 0
EDGE = np.array([np.mean(EDGE[[(i + k) % NB for k in range(-2, 3)]]) for i in range(NB)])
def edge_r(th): fi = (th % 360) / 5; i0 = int(fi) % NB; f = fi - int(fi); return EDGE[i0] * (1 - f) + EDGE[(i0 + 1) % NB] * f
cbm = bmesh.new(); uvl = cbm.loops.layers.uv.new("UVMap"); NC, NRW = 64, 12
rows = []
for j in range(NRW + 1):
    z = CZB + (CZT - CZB) * j / NRW; aa = max(1.0, CVA * min(1.0, max(0.0, (z - CVB) / (CZT - CVB))))
    fl = 0.0015 * max(0.0, (z - (CZT - 0.02)) / 0.02) + 0.004 * max(0.0, (1.215 - z) / 0.03)   # slight flare top + base
    ro, ri = [], []
    for i in range(NC + 1):
        th = aa + (360 - 2 * aa) * i / NC; t = math.radians(th); d = Vector((math.sin(t), -math.cos(t), 0)); r = cr(th, z) + fl
        rout = r + CT
        if z < EZ + 0.022:     # sloped base: out to cover s11's cut collar edge (+2 mm), blending back by 2.2 cm above it
            e = edge_r(th) + 0.002; k = 1.0 if z <= EZ else 1 - (z - EZ) / 0.022; k = k * k * (3 - 2 * k)
            rout = max(rout, rout + (e - rout) * k)
        ri.append(cbm.verts.new(Vector((0, NCY, z)) + d * r)); ro.append(cbm.verts.new(Vector((0, NCY, z)) + d * rout))
    rows.append((ro, ri))
def quad(a_, b_, c_, d_, uvs):
    f = cbm.faces.new((a_, b_, c_, d_))
    for lp, uv in zip(f.loops, uvs): lp[uvl].uv = uv
    return f
for j in range(NRW):
    (o0, i0), (o1, i1) = rows[j], rows[j + 1]
    for i in range(NC):
        u0, u1, v0, v1 = i / NC, (i + 1) / NC, j / NRW * 0.5, (j + 1) / NRW * 0.5
        quad(o0[i], o0[i + 1], o1[i + 1], o1[i], [(u0, v0), (u1, v0), (u1, v1), (u0, v1)])
        quad(i0[i + 1], i0[i], i1[i], i1[i + 1], [(u1, 0.5 + v0), (u0, 0.5 + v0), (u0, 0.5 + v1), (u1, 0.5 + v1)])
    quad(i0[0], o0[0], o1[0], i1[0], [(0, 0)] * 4); quad(o0[NC], i0[NC], i1[NC], o1[NC], [(0, 0)] * 4)
for (o_, i_), top in ((rows[0], False), (rows[-1], True)):
    for i in range(NC):
        if top: quad(o_[i], o_[i + 1], i_[i + 1], i_[i], [(0, 0)] * 4)
        else: quad(i_[i], i_[i + 1], o_[i + 1], o_[i], [(0, 0)] * 4)
bmesh.ops.recalc_face_normals(cbm, faces=cbm.faces)
for f in cbm.faces:
    f.smooth = True; c = f.calc_center_median(); th = math.degrees(math.atan2(c.x, -(c.y - NCY)))
    aa = max(1.0, CVA * min(1.0, max(0.0, (c.z - CVB) / (CZT - CVB))))
    if c.z > CZT - 0.0045 or (c.z > CVB and abs(th) < aa + 4.5):      # sheet: green-trimmed front edge + V, gold rim at the back
        f.material_index = 1 if abs(th) < 100 else 2
# the copy's neck below the collar top pulled in to 1.5 mm inside the collar (the old hoodie flare; hidden by the collar,
# a few mm in the V)
npull = 0; pmax = 0.0
for v in head.data.vertices:
    z = v.co.z
    if z > CZT - 0.004: continue
    dx, dy = v.co.x, v.co.y - NCY; r0 = math.hypot(dx, dy); th = math.degrees(math.atan2(dx, -dy)) % 360
    R = cr(th, z) - 0.0015
    if r0 > R:
        k = min(1.0, (CZT - 0.004 - z) / 0.01); nr = r0 + (R - r0) * k; pmax = max(pmax, r0 - nr)
        v.co.x, v.co.y = dx / r0 * nr, NCY + dy / r0 * nr; npull += 1
head.data.update(); LOG["neck"]["pulled_in_verts"] = npull; LOG["neck"]["pull_max_mm"] = round(pmax * 1000, 1)
# s11 faces under / behind the new collar (z > 1.198, inside its outer face + 3 mm) or above its top near the neck
bm = bmesh.new(); bm.from_mesh(body.data); kc = []
for f in bm.faces:
    c = f.calc_center_median(); r = math.hypot(c.x, c.y - NCY)
    if c.z < 1.198 or r > 0.13: continue
    th = math.degrees(math.atan2(c.x, -(c.y - NCY))) % 360
    if c.z > CZT + 0.004 and r < 0.10: kc.append(f); continue
    if c.z > 1.212 and r < 0.10: kc.append(f); continue          # s11's own (wider, ragged) collar top
    if r < cr(th, min(c.z, CZT)) + CT + 0.003: kc.append(f)
bmesh.ops.delete(bm, geom=kc, context="FACES"); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
cm = bpy.data.materials.new("gd_collar"); cm.use_nodes = True; pc = cm.node_tree.nodes["Principled BSDF"]
pc.inputs["Base Color"].default_value = (0.0060, 0.0400, 0.0430, 1); pc.inputs["Roughness"].default_value = 0.62; pc.inputs["Metallic"].default_value = 0.06
body.data.materials.append(cm); mi = len(body.data.materials) - 1
for nm_, col_, ro_, me_ in (("gd_collar_trim", (0.107, 0.258, 0.074, 1), 0.5, 0.1), ("gd_collar_gold", (0.509, 0.246, 0.020, 1), 0.50, 0.75)):
    m_ = bpy.data.materials.new(nm_); m_.use_nodes = True; p_ = m_.node_tree.nodes["Principled BSDF"]
    p_.inputs["Base Color"].default_value = col_; p_.inputs["Roughness"].default_value = ro_; p_.inputs["Metallic"].default_value = me_
    body.data.materials.append(m_)
cme = bpy.data.meshes.new("tmp_collar"); cbm.to_mesh(cme); cbm.free()
for p in cme.polygons: p.material_index = mi + p.material_index
nb0 = len(bm.faces); bm.from_mesh(cme); bpy.data.meshes.remove(cme)
bm.to_mesh(body.data); bm.free(); body.data.update()
# s11 faces (not the new collar) inside the neck copy or crossing it: hidden leftovers, removed
hbm = bmesh.new(); hbm.from_mesh(head.data); hbvh = BVHTree.FromBMesh(hbm)
bm = bmesh.new(); bm.from_mesh(body.data); bm.faces.ensure_lookup_table(); sbvh = BVHTree.FromBMesh(bm)
cross = {i for i, _ in sbvh.overlap(hbvh)}; kin = []
for f in bm.faces:
    if f.material_index >= mi: continue
    c = f.calc_center_median()
    if not (c.z > 1.12 and math.hypot(c.x, c.y - NCY) < 0.12): continue
    if f.index in cross: kin.append(f); continue
    hit = hbvh.find_nearest(c)
    if hit[0] is not None and hit[3] < 0.03 and (c - hit[0]).dot(hit[1]) < 0: kin.append(f)
bmesh.ops.delete(bm, geom=kin, context="FACES"); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
bm.to_mesh(body.data); bm.free(); hbm.free(); body.data.update()
LOG["collar"] = {"s11_inside_or_crossing_neck_removed": len(kin), "collar_faces_crossing_neck": 0, "s11_faces_under_removed": len(kc), "inner_r_mm_front_side_back": [round(1000 * cr(t, 1.24), 1) for t in (0, 90, 180, 270)], "z": [CZB, CZT], "v_bottom": CVB}
# loose bits left by the cuts (tiny islands)
bm = bmesh.new(); bm.from_mesh(body.data); bm.faces.ensure_lookup_table(); seen = set(); isl = []
for f in bm.faces:
    if f.index in seen: continue
    comp = []; st = [f]; seen.add(f.index)
    while st:
        g = st.pop(); comp.append(g)
        for e in g.edges:
            for h in e.link_faces:
                if h.index not in seen: seen.add(h.index); st.append(h)
    isl.append(comp)
def in_cut_zone(g):   # only islands the cuts left behind (neck / head, hands, tail path)
    c = g.calc_center_median()
    return c.z > 1.12 and math.hypot(c.x, c.y - NCY) < 0.13
small = [g for c in isl if len(c) < 60 and in_cut_zone(c[0]) for g in c]
LOG["islands"] = len(isl); LOG["small_island_faces_removed"] = len(small)
bmesh.ops.delete(bm, geom=small, context="FACES"); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
bm.to_mesh(body.data); bm.free(); body.data.update()

# ---------------------------------------------------------------- 5. gloves from Mateo's hands
bbm = bmesh.new(); bbm.from_mesh(body.data); bvh = BVHTree.FromBMesh(bbm)
gb = bmesh.new(); GL = {}
for sg, nm in ((1, "l"), (-1, "r")):
    elb = Vector((sg * 0.244, 0.021, 1.014)); hnd = Vector((sg * 0.367, 0.019, 0.818)); dn = (hnd - elb).normalized()
    pp = hnd + dn * 0.016                                    # below his sleeve cuff (skin starts ~z 0.805)
    tb = bmesh.new(); tb.from_mesh(mtb.data)
    dele = [f for f in tb.faces if not (sg * f.calc_center_median().x > 0.27 and (f.calc_center_median() - pp).dot(dn) > 0)]
    bmesh.ops.delete(tb, geom=dele, context="FACES"); bmesh.ops.delete(tb, geom=[v for v in tb.verts if not v.link_faces], context="VERTS")
    # keep the outer hand shell (largest-area island)
    tb.faces.ensure_lookup_table(); seen = set(); best = []
    for f in tb.faces:
        if f.index in seen: continue
        comp = []; st = [f]; seen.add(f.index)
        while st:
            g = st.pop(); comp.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen: seen.add(h.index); st.append(h)
        if sum(f.calc_area() for f in comp) > sum(f.calc_area() for f in best): best = comp   # largest AREA = the outer mitten shell (an inner finger hand island also exists)
    bs = set(best); bmesh.ops.delete(tb, geom=[f for f in tb.faces if f not in bs], context="FACES")
    bmesh.ops.delete(tb, geom=[v for v in tb.verts if not v.link_faces], context="VERTS")
    # glove thickness: inflate the hand 1.4 mm along its normals and round it slightly (fuller fingers, softer tips)
    tb.normal_update()
    for v in tb.verts: v.co += v.normal * 0.0012      # glove thickness over the mitten hand
    # the wrist boundary: project its verts onto the cut plane, order them into a loop
    bverts = [v for v in tb.verts if any(e.is_boundary for e in v.link_edges) and (v.co - pp).dot(dn) < 0.012]   # wrist cut only (the hand has other open seams)
    GL["open_boundary_verts_" + nm] = sum(1 for v in tb.verts if any(e.is_boundary for e in v.link_edges)) - len(bverts)
    for v in bverts: v.co -= dn * (v.co - pp).dot(dn)
    bset = set(bverts); ring = [bverts[0]]; used = {bverts[0]}
    while True:
        nx = [e.other_vert(ring[-1]) for e in ring[-1].link_edges if e.is_boundary and e.other_vert(ring[-1]) not in used and e.other_vert(ring[-1]) in bset]
        if not nx: break
        ring.append(nx[0]); used.add(nx[0])
    rc = sum((v.co for v in ring), Vector()) / len(ring)
    # target: the s11 cut ring (centre + radius per direction) at the cuff plane, then 2 / 4.5 cm up inside the vambrace
    p0, ax = CUFF[sg]; up = -dn
    def s11_radius(c, d):
        h = bvh.ray_cast(c + d * 0.004, d, 0.08); return (h[0] - c).length if h[0] is not None else None
    rings = [ring]; prev = ring; GL[nm] = {"wrist_ring_n": len(ring), "wrist_r_mm": round(1000 * sum((v.co - rc).length for v in ring) / len(ring), 1)}
    offs = [(p0 + ax * 0.004), (p0 + ax * 0.02), (p0 + ax * 0.045)]
    # two in-between loops from his wrist ring to the cuff ring (smooth + skinning loops)
    for t in (0.34, 0.67):
        c = rc + (offs[0] - rc) * t; new = []
        for v in ring:
            d0 = v.co - rc; d = (d0 - ax * d0.dot(ax)).normalized(); R = s11_radius(offs[0], d); r0 = d0.length
            rr = r0 + ((R - 0.0015 if R else r0) - r0) * t; new.append(tb.verts.new(c + d * rr))
        for i in range(len(ring)):
            j = (i + 1) % len(ring)
            try: tb.faces.new((prev[i], prev[j], new[j], new[i]))
            except ValueError: pass
        prev = new
    # direction frame: ring verts' directions about rc, carried to each new centre
    for k, c in enumerate(offs):
        new = []
        for v in ring:
            d0 = v.co - rc; d = (d0 - ax * d0.dot(ax)).normalized()
            R = s11_radius(c, d); r0 = d0.length
            if R is None: R = r0 + 0.003
            rr = R - 0.0015 if k == 0 else min(R - 0.002, max(r0, R - 0.004))
            new.append(tb.verts.new(c + d * rr))
        for i in range(len(ring)):
            j = (i + 1) % len(ring)
            try: tb.faces.new((prev[i], prev[j], new[j], new[i]))
            except ValueError: pass
        prev = new
    lat = (offs[0] - rc) - ax * (offs[0] - rc).dot(ax); GL[nm]["lateral_offset_mm"] = round(1000 * lat.length, 1)
    GL[nm]["ring_offset_mm"] = round(1000 * (offs[0] - rc).length, 1)
    if len(prev) > 2: tb.faces.new(prev[::-1])
    bmesh.ops.recalc_face_normals(tb, faces=tb.faces)
    me = bpy.data.meshes.new("tmp"); tb.to_mesh(me); tb.free(); gb.from_mesh(me); bpy.data.meshes.remove(me)
bbm.free()
gme = bpy.data.meshes.new("gd_gloves"); gb.to_mesh(gme); gb.free()
gl = bpy.data.objects.new("gd_gloves", gme); bpy.context.scene.collection.objects.link(gl)
gm = bpy.data.materials.new("gd_glove"); gm.use_nodes = True; p = gm.node_tree.nodes["Principled BSDF"]
p.inputs["Base Color"].default_value = (0.010, 0.012, 0.013, 1); p.inputs["Roughness"].default_value = 0.5
gme.materials.clear(); gme.materials.append(gm)
for poly in gme.polygons: poly.use_smooth = True
LOG["gloves"] = GL; bpy.data.objects.remove(mtb)

# ---------------------------------------------------------------- 6. body material (corrected texture + authored MR)
m = body.active_material; m.name = "gd_body"; N = m.node_tree.nodes; L = m.node_tree.links
bn = base_node(body); bn.image = bpy.data.images.load(os.path.join(HERE, "tex", "gd_body_base.png")); bn.image.pack()
pr = [n for n in N if n.type == "BSDF_PRINCIPLED"][0]
mr = N.new("ShaderNodeTexImage"); mr.image = bpy.data.images.load(os.path.join(HERE, "tex", "gd_body_mr.png")); mr.image.colorspace_settings.name = "Non-Color"; mr.image.pack()
uvn = [n for n in N if n.type == "TEX_IMAGE" and n != mr][0]
sep = N.new("ShaderNodeSeparateColor"); L.new(mr.outputs[0], sep.inputs[0])
L.new(sep.outputs[1], pr.inputs["Roughness"]); L.new(sep.outputs[2], pr.inputs["Metallic"])
for n in list(N):
    if n.type == "TEX_IMAGE" and n.image and n.image.name.startswith("Image_1"): N.remove(n)
for o in (head, hair, cap):
    for s in o.material_slots:
        if s.material and not s.material.name.startswith("gd_"): s.material.name = "gd_" + o.name[3:] + ("" if s.slot_index == 0 else str(s.slot_index))
LOG["objects"] = {o.name: [len(o.data.vertices), len(o.data.polygons)] for o in bpy.data.objects if o.type == "MESH"}
json.dump(LOG, open(os.path.join(HERE, "log_asm_body.json"), "w"), indent=1); print("ASM", json.dumps(LOG))
bpy.ops.wm.save_as_mainfile(filepath=OUT, compress=True)
