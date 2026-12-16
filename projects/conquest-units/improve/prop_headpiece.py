"""prop_headpiece.py: the Guardian headpiece (dormant core) for the Mateo transformation short.

    blender -b <mateo_toon_ctrl blend> --python prop_headpiece.py -- <hp_config.json> [--render <tag>]

Builds the prop around Mateo's head in the rest pose (the band loop is fitted to the head + hair it has to clear),
with the illustrated look's toon shading, and saves <out_blend> (Mateo toon + headpiece). Objects, all children of
the empty HP_root (its origin = the band centre; parent it to a hand or the head in a shot):
  hp_band       segmented gold band, front face UV-mapped along its length (band texture or flat gold + inlay)
  hp_medallion  oval jaguar medallion at the front (front face planar UV -> medallion texture)
  hp_plates     square side plates
  hp_feather_N  feathers on the band top, pivot at the quill: rotation_euler.x folds them back (dormant)
                or stands them up (active); the shot keys it
  hp_chain      bead chain + pendant hanging under the band (retracts when it locks)
Materials: toon (same 3-band ramp as humanoid_toon.py) + a "glow" mix: every material has a Value node named
"glow" (0 dormant, 1 lit) mixing in the glow colour as emission; the shot keys it.
Config keys: style (style json, for the ramp + key), out_blend, head_obj, hair_obj, rig, head_bone, front_z, back_z,
clear_m, band_h, band_t, segments, gap_m, medallion [w, h, t, lift], plates [[deg, size]], feathers [n, len, w, span_deg],
chain [beads, drop_m, bead_r], tex {medallion, band, feather} (optional image paths), colours {gold, inlay, glow, feather}.
"""
import bpy, bmesh, sys, os, json, math
import numpy as np
from mathutils import Vector, Matrix

a = sys.argv[sys.argv.index("--") + 1:]
C = json.load(open(a[0])); ST = json.load(open(C["style"]))
sc = bpy.context.scene
OUT = os.path.dirname(a[0])


def hex_lin(h):
    def c(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (c(int(h[1:3], 16)), c(int(h[3:5], 16)), c(int(h[5:7], 16)), 1.0)


# ------------------------------------------------------------------ materials (toon ramp + glow)
SH = ST["shading"]; COL = C["colours"]


def toon(name, base_hex=None, img_path=None, glow_hex=None, glow_mask_from_tex=False):
    t = bpy.data.materials.new(name); t.use_nodes = True
    N = t.node_tree.nodes; L = t.node_tree.links; N.clear()
    out = N.new("ShaderNodeOutputMaterial")
    if img_path and os.path.exists(img_path):
        tex = N.new("ShaderNodeTexImage"); tex.image = bpy.data.images.load(img_path); tex.image.colorspace_settings.name = "sRGB"
        tex.interpolation = "Cubic"; base = tex.outputs["Color"]
    else:
        tex = None; rgb = N.new("ShaderNodeRGB"); rgb.outputs[0].default_value = hex_lin(base_hex); base = rgb.outputs[0]
    dif = N.new("ShaderNodeBsdfDiffuse"); s2r = N.new("ShaderNodeShaderToRGB"); L.new(dif.outputs[0], s2r.inputs[0])
    bw = N.new("ShaderNodeRGBToBW"); L.new(s2r.outputs["Color"], bw.inputs[0])
    soft = SH.get("band_soft", 0.03)

    def band(th):
        mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = th - soft; mr.inputs["From Max"].default_value = th + soft
        L.new(bw.outputs[0], mr.inputs["Value"]); return mr.outputs["Result"]
    hs = N.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = SH["shadow_sat"]; hs.inputs["Value"].default_value = SH["shadow_val"]
    L.new(base, hs.inputs["Color"])
    m1 = N.new("ShaderNodeMix"); m1.data_type = "RGBA"; L.new(band(SH["shadow_th"]), m1.inputs["Factor"]); L.new(hs.outputs["Color"], m1.inputs[6]); L.new(base, m1.inputs[7])
    hi = N.new("ShaderNodeMix"); hi.data_type = "RGBA"; hi.blend_type = "MULTIPLY"; hi.inputs["Factor"].default_value = 1.0
    L.new(base, hi.inputs[6]); g = SH["highlight_gain"] * 1.08; hi.inputs[7].default_value = (g, g, g, 1)
    m2 = N.new("ShaderNodeMix"); m2.data_type = "RGBA"; L.new(band(SH["highlight_th"] - 0.06), m2.inputs["Factor"]); L.new(m1.outputs[2], m2.inputs[6]); L.new(hi.outputs[2], m2.inputs[7])
    em = N.new("ShaderNodeEmission"); L.new(m2.outputs[2], em.inputs["Color"])
    # glow: emission of the glow colour, masked to the turquoise inlays when the texture carries them
    gv = N.new("ShaderNodeValue"); gv.name = gv.label = "glow"; gv.outputs[0].default_value = 0.0
    ge = N.new("ShaderNodeEmission"); ge.inputs["Color"].default_value = hex_lin(glow_hex or COL["glow"]); ge.inputs["Strength"].default_value = 3.0
    fac = gv.outputs[0]
    if glow_mask_from_tex and tex is not None:
        # inlay mask: turquoise texels (G and B well above R)
        sep = N.new("ShaderNodeSeparateColor"); L.new(base, sep.inputs[0])
        sub = N.new("ShaderNodeMath"); sub.operation = "SUBTRACT"; L.new(sep.outputs[2], sub.inputs[0]); L.new(sep.outputs[0], sub.inputs[1])
        mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 0.04; mr.inputs["From Max"].default_value = 0.16; L.new(sub.outputs[0], mr.inputs["Value"])
        mul = N.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; L.new(mr.outputs["Result"], mul.inputs[0]); L.new(gv.outputs[0], mul.inputs[1]); fac = mul.outputs[0]
    ms = N.new("ShaderNodeMixShader"); L.new(fac, ms.inputs[0]); L.new(em.outputs[0], ms.inputs[1]); L.new(ge.outputs[0], ms.inputs[2])
    L.new(ms.outputs[0], out.inputs["Surface"])
    return t


TEX = {k: v for k, v in C.get("tex", {}).items() if v and os.path.exists(v)}
M_GOLD = toon("hp_gold", COL["gold"])
M_INLAY = toon("hp_inlay", COL["inlay"], glow_hex=COL["glow"])
M_BAND = toon("hp_band_tex", COL["gold"], TEX.get("band"), glow_mask_from_tex=True) if "band" in TEX else M_INLAY
M_MED = toon("hp_medallion_tex", COL["inlay"], TEX.get("medallion"), glow_mask_from_tex=True) if "medallion" in TEX else M_INLAY
M_FEA = toon("hp_feather_tex", COL["feather"], TEX.get("feather"), glow_mask_from_tex=True) if "feather" in TEX else toon("hp_feather", COL["feather"])
M_BEAD = toon("hp_bead", COL["inlay"], glow_hex=COL["glow"])

# ------------------------------------------------------------------ fit the band loop around head + hair
dg = bpy.context.evaluated_depsgraph_get()


def world_verts(name):
    o = bpy.data.objects[name]; me = o.evaluated_get(dg).to_mesh()
    M = np.array(o.matrix_world)
    v = np.array([vv.co for vv in me.vertices]); v = v @ M[:3, :3].T + M[:3, 3]
    o.evaluated_get(dg).to_mesh_clear(); return v


VH = world_verts(C["head_obj"]); VR = np.vstack([world_verts(n) for n in C["hair_obj"]])
cy = float(np.median(VH[:, 1][VH[:, 2] > C["front_z"]]))
cx = 0.0
zf, zb = C["front_z"], C["back_z"]; zm = (zf + zb) / 2; dz = (zb - zf) / 2
NA = 180; TH = np.linspace(0, 2 * math.pi, NA, endpoint=False)


def plane_z(th):
    return zm - dz * np.cos(th)


def radial(V, slab, pct):
    ang = np.arctan2(V[:, 0] - cx, -(V[:, 1] - cy)) % (2 * math.pi)
    r = np.hypot(V[:, 0] - cx, V[:, 1] - cy)
    out = np.zeros(NA)
    for i, th in enumerate(TH):
        d = np.abs(((ang - th + math.pi) % (2 * math.pi)) - math.pi)
        m = (d < math.radians(4)) & (np.abs(V[:, 2] - plane_z(th)) < slab)
        out[i] = np.percentile(r[m], pct) if m.sum() > 3 else 0
    return out


r_skin = radial(VH, 0.006, 100)
r_hair = radial(VR, 0.006, C.get("hair_pct", 92))
r = np.maximum(r_skin + C["clear_m"], r_hair + C.get("hair_clear_m", 0.002))
# dilate then smooth (circular), so no local dip cuts into a clump
k = 5; rd = np.array([max(r[(i + j) % NA] for j in range(-k, k + 1)) for i in range(NA)])
w = np.hanning(2 * 9 + 1); w /= w.sum()
rs = np.array([sum(rd[(i + j) % NA] * w[j + 9] for j in range(-9, 10)) for i in range(NA)])
rs = np.maximum(rs, r_skin + C["clear_m"])
print("FIT r front %.3f side %.3f back %.3f  (skin front %.3f hair front %.3f)" % (rs[0], rs[NA // 4], rs[NA // 2], r_skin[0], r_hair[0]))


def loop_pt(th):
    i = (th % (2 * math.pi)) / (2 * math.pi) * NA; i0 = int(i) % NA; f = i - int(i)
    rr = rs[i0] * (1 - f) + rs[(i0 + 1) % NA] * f
    return Vector((cx + math.sin(th) * rr, cy - math.cos(th) * rr, zm - dz * math.cos(th)))


def loop_frame(th):
    p = loop_pt(th); t = (loop_pt(th + 0.01) - loop_pt(th - 0.01)).normalized()
    up = Vector((0, 0, 1)); up = (up - t * up.dot(t)).normalized()
    # tilt the band face with the loop plane: up = the plane normal component
    n = t.cross(up).normalized()     # outward
    if n.dot(Vector((math.sin(th), -math.cos(th), 0))) < 0:
        n = -n
    up = n.cross(t).normalized() if n.cross(t).z > 0 else -n.cross(t).normalized()
    return p, t, n, up


root = bpy.data.objects.new("HP_root", None); sc.collection.objects.link(root); root.empty_display_size = 0.05
root.location = Vector((cx, cy, zm)); root["glow"] = 0.0
bpy.context.view_layer.update()


def link(o):
    sc.collection.objects.link(o); o.parent = root; o.matrix_parent_inverse = root.matrix_world.inverted()
    return o


# band: segments with gaps; each a curved box, UV u along the band, v across the height (front face only)
def band_obj():
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    S = C["segments"]; H = C["band_h"]; T = C["band_t"]; gap = C["gap_m"]
    total = sum((loop_pt(TH[i]) - loop_pt(TH[(i + 1) % NA])).length for i in range(NA))
    gth = gap / total * 2 * math.pi
    for s in range(S):
        t0 = s / S * 2 * math.pi + gth / 2; t1 = (s + 1) / S * 2 * math.pi - gth / 2
        K = 8; rows = []
        for j in range(K + 1):
            th = t0 + (t1 - t0) * j / K; p, t, n, up = loop_frame(th)
            rows.append([bm.verts.new(p + up * h + n * d) for (h, d) in ((-H / 2, 0), (H / 2, 0), (H / 2, -T), (-H / 2, -T))])
        for j in range(K):
            for q in range(4):
                f = bm.faces.new((rows[j][q], rows[j + 1][q], rows[j + 1][(q + 1) % 4], rows[j][(q + 1) % 4]))
                f.material_index = 0 if q == 0 else 1
                for lp in f.loops:
                    jj = j + (1 if lp.vert in rows[j + 1] else 0)
                    u = (s + jj / K) / S * C.get("band_tex_repeat", 4)
                    v = 1.0 if lp.vert in (rows[j][1], rows[j + 1][1]) else 0.0
                    lp[uvl].uv = (u, v)
        bm.faces.new(rows[0][::-1]); bm.faces.new(rows[K])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("hp_band"); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("hp_band", me); o.data.materials.append(M_BAND); o.data.materials.append(M_GOLD)
    bv = o.modifiers.new("bev", "BEVEL"); bv.width = 0.0012; bv.segments = 2; bv.harden_normals = False
    return link(o)


def oval(name, cx_, w_, h_, t_, mat, th=0.0, lift=0.0, proud=0.0, seg=48, uv_planar=True):
    p, t, n, up = loop_frame(th)
    c = p + up * lift + n * proud
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    ph = math.pi / 4 if seg == 4 else 0.0; sq = math.sqrt(2) if seg == 4 else 1.0
    front = [bm.verts.new(c + t * (math.cos(2 * math.pi * i / seg + ph) * sq * w_ / 2) + up * (math.sin(2 * math.pi * i / seg + ph) * sq * h_ / 2)) for i in range(seg)]
    back = [bm.verts.new(v.co - n * t_) for v in front]
    ff = bm.faces.new(front); bm.faces.new(back[::-1])
    for i in range(seg):
        bm.faces.new((front[i], back[i], back[(i + 1) % seg], front[(i + 1) % seg]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        for lp in f.loops:
            d = lp.vert.co - c; lp[uvl].uv = (0.5 + d.dot(t) / w_, 0.5 + d.dot(up) / h_)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); o.data.materials.append(mat)
    bv = o.modifiers.new("bev", "BEVEL"); bv.width = min(0.002, t_ / 3); bv.segments = 2; bv.limit_method = "ANGLE"
    return link(o)


band = band_obj()
mw, mh, mt, ml = C["medallion"]
rim = oval("hp_medallion_rim", 0, mw + 0.008, mh + 0.008, mt * 0.7, M_GOLD, lift=ml, proud=0.0)
med = oval("hp_medallion", 0, mw, mh, mt * 0.7, M_MED, lift=ml, proud=mt * 0.45)
for i, (deg, size) in enumerate(C["plates"]):
    for sgn in (1, -1):
        oval("hp_plate_%d%s" % (i, "L" if sgn > 0 else "R"), 0, size, size, 0.003, M_BAND if "band" in TEX else M_INLAY,
             th=math.radians(deg * sgn), proud=0.0025, seg=4 if C.get("square_plates", True) else 32).rotation_mode = "XYZ"

# feathers: leaf cards hinged on the band top; local +Z = along the feather when standing
fn, fl, fw, span = C["feathers"]
feathers = []
for i in range(fn):
    th = math.radians(-span / 2 + span * i / max(fn - 1, 1))
    p, t, n, up = loop_frame(th)
    base = p + up * (C["band_h"] / 2 + C["medallion"][3] * 0.6) - n * 0.004
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    L_ = fl * (1.0 - 0.18 * abs(i - (fn - 1) / 2) / max((fn - 1) / 2, 1))
    prof = [(0, 0.15), (0.15, 0.7), (0.4, 1.0), (0.7, 0.85), (0.9, 0.45), (1.0, 0.0)]
    vs = []
    for (z, wv) in prof:
        bend = -0.10 * L_ * z * z          # curls back
        vs.append((bm.verts.new((-wv * fw / 2, bend, z * L_)), bm.verts.new((wv * fw / 2, bend, z * L_)), z))
    for j in range(len(vs) - 1):
        a0, b0, z0 = vs[j]; a1, b1, z1 = vs[j + 1]
        f = bm.faces.new((a0, b0, b1, a1)) if a1 is not b1 else bm.faces.new((a0, b0, b1))
        for lp in f.loops:
            co = lp.vert.co; lp[uvl].uv = (0.5 + co.x / fw, co.z / L_)
    me = bpy.data.meshes.new("hp_feather_%d" % i); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("hp_feather_%d" % i, me); o.data.materials.append(M_FEA)
    sm = o.modifiers.new("thick", "SOLIDIFY"); sm.thickness = 0.0012
    # orient: local Z along "up" tilted outward a little and fanned
    fan = (i - (fn - 1) / 2) / max((fn - 1) / 2, 1)
    tl = math.radians(C.get("feather_tilt_deg", 12))
    zdir = (up * math.cos(tl) + n * math.sin(tl) + t * fan * C.get("feather_fan", 0.35)).normalized()
    xdir = t.normalized(); ydir = zdir.cross(xdir).normalized(); xdir = ydir.cross(zdir).normalized()
    R = Matrix((xdir, ydir, zdir)).transposed()
    o.matrix_world = Matrix.Translation(base) @ R.to_4x4()
    sc.collection.objects.link(o)
    hinge = bpy.data.objects.new("hp_hinge_%d" % i, None); sc.collection.objects.link(hinge); hinge.empty_display_size = 0.01
    hinge.matrix_world = o.matrix_world.copy(); bpy.context.view_layer.update(); hinge.parent = root; hinge.matrix_parent_inverse = root.matrix_world.inverted(); bpy.context.view_layer.update()
    o.parent = hinge; o.matrix_parent_inverse = hinge.matrix_world.inverted()
    hinge.rotation_mode = "XYZ"; hinge["fold"] = 0.0
    feathers.append(hinge)

# bead chain + pendant: a sagging loop under the front half (as drawn, hanging below the band)
nb, drop, br = C["chain"]
bm = bmesh.new()
pts = []
for i in range(nb):
    u = i / (nb - 1); th = math.radians(-70 + 140 * u)
    p, t, n, up = loop_frame(th)
    pts.append(p - up * (C["band_h"] / 2 + drop * math.sin(math.pi * u)) + n * 0.002)
for p in pts:
    bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=br, matrix=Matrix.Translation(p))
me = bpy.data.meshes.new("hp_chain"); bm.to_mesh(me); bm.free()
chain = link(bpy.data.objects.new("hp_chain", me)); chain.data.materials.append(M_BEAD)
pp = pts[nb // 2]; p0, t0, n0, up0 = loop_frame(0)
pend = oval("hp_pendant", 0, 0.018, 0.022, 0.004, M_BAND if "band" in TEX else M_INLAY, lift=-(C["band_h"] / 2 + drop + 0.016), proud=0.004, seg=4)
pend.parent = chain; pend.matrix_parent_inverse = chain.matrix_world.inverted()
chain_pivot = loop_pt(0)

for o in [ob for ob in sc.objects if ob.name.startswith("hp_")]:
    if o.type == "MESH":
        o.lineart.usage = "INCLUDE"

# fold state helper (0 = folded back flat, dormant; 1 = standing)
FOLD_DEG = C.get("fold_deg", -105)


def set_fold(v):
    for h in feathers:
        h.rotation_euler.x = math.radians(FOLD_DEG) * (1 - v)


set_fold(0.0)
root["fit"] = json.dumps({"cy": cy, "zm": zm, "front": rs[0], "side": rs[NA // 4], "back": rs[NA // 2]})
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, C["out_blend"]), copy=True)
print("HP_SAVED", os.path.join(OUT, C["out_blend"]))

if "--render" in a:
    tag = a[a.index("--render") + 1]
    cd = bpy.data.cameras.new("hp_cam"); cam = bpy.data.objects.new("hp_cam", cd); sc.collection.objects.link(cam); sc.camera = cam
    sc.render.resolution_x = sc.render.resolution_y = 900
    tgt = Vector((0, cy, zm - 0.01))
    for v, (az, el, dist, fold) in {"front": (0, 4, 0.75, 1.0), "q34": (-35, 8, 0.75, 1.0), "side": (-90, 3, 0.75, 1.0),
                                    "back": (180, 8, 0.75, 1.0), "q34_dormant": (-35, 8, 0.75, 0.0)}.items():
        set_fold(fold); chain.hide_render = fold > 0.5; pend.hide_render = fold > 0.5; dg.update()
        cd.lens = 85; aa, ee = math.radians(az), math.radians(el)
        cam.location = tgt + Vector((math.sin(aa) * math.cos(ee), -math.cos(aa) * math.cos(ee), math.sin(ee))) * dist
        cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = os.path.join(OUT, "%s_%s.png" % (tag, v)); bpy.ops.render.render(write_still=True)
        print("RENDER", sc.render.filepath)
