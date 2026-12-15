"""vampwarrior_v10_headjoin.py -- <spec.json> : RE-RUNNABLE join of the look-only head onto the finished (headless) body.
1. head glb placed by the placement json (vampwarrior_v10_headplace.py: similarity ICP onto the locked body's placeholder head);
2. head neck ring = its boundary loop nearest the placed ring plane (zh); body neck edge = the body's boundary edges lying ON that plane
   (made by vampwarrior_v10_clean.py's bisect; it may be several arcs where the collar is fused to the neck);
3. blend band on the BODY side only, polar about the head-ring centre:
   geometry - each body neck-edge vertex goes exactly onto the head ring (same angle, same z); the per-angle radial correction (periodic
   interpolation over angles without a body edge) is applied to body verts within spec.band x H below the plane, reached from the
   neck edge through body edges and inside spec.r_factor x the ring radius (so the collar is not dragged), with a smootherstep falloff;
   colour  - the band's texels of a COPY of the body texture are blended toward the head ring colour at that angle (sampled at the
   ring corners, smoothed over angle) with the same falloff (texel = head colour at the seam; dark collar texels below skin_lum/2 untouched; written next to the output glb);
   normals - band corner normals blend from the raw normal (band bottom) to the head ring's normal (seam): no shading step;
   the head is not touched;
4. one glb with two objects (body, head) + a report (ring-to-ring gap, band moves, colour gains).
   g1 (spec.g1): the band's radial slope at the seam is bent to the head neck's slope (no crease at the ring);
   tube faces (spec.tube_r x ring radius): the head's skin colour also fades into DARK neck-tube texels (no hard skin / dark line
   where the head's wider neck base meets the placeholder's dark back neck).
spec: {"body": glb, "head": glb, "placement": json, "band": 0.02, "r_factor": 1.6, "colour": true, "g1": false, "g1_delta": 0.008,
       "tube_r": null | 1.2, "out_glb": abs, "report": abs}"""
import bpy, bmesh, sys, os, json, math, numpy as np, mathutils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_v10_common import import_glb, export_glb
SP = json.load(open(sys.argv[sys.argv.index("--") + 1]))
PL = json.load(open(SP["placement"])); H = PL["body_H"]; z0 = PL["body_z0"]
bpy.ops.wm.read_factory_settings(use_empty=True)
body = import_glb(SP["body"]); assert len(body) == 1; body = body[0]
body.data.transform(body.matrix_world); body.matrix_world.identity()
head = import_glb(SP["head"])[0]
head.matrix_world = mathutils.Matrix(PL["matrix"]) @ head.matrix_world
head.data.transform(head.matrix_world); head.matrix_world.identity()
zr = z0 + PL["ring_z_over_H"] * H
REP = {}


def base_image(ob):
    for n in ob.data.materials[0].node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.outputs[0].links and n.outputs[0].links[0].to_socket.name == "Base Color":
            return n
    return None


def pixels(img):
    W, Hh = img.size; P = np.empty(W * Hh * 4, np.float32); img.pixels.foreach_get(P); return P.reshape(Hh, W, 4)


def sample(PX, uv):
    Hh, W = PX.shape[:2]
    return PX[np.clip((uv[:, 1] % 1) * Hh, 0, Hh - 1).astype(int), np.clip((uv[:, 0] % 1) * W, 0, W - 1).astype(int), :3]


def ordered_loops(edges):
    adj = {}
    for e in edges:
        a, b = e.verts
        adj.setdefault(a, []).append(b); adj.setdefault(b, []).append(a)
    seen = set(); out = []
    for s in adj:
        if s in seen:
            continue
        lp = [s]; seen.add(s); cur = s
        while True:
            nx = [n for n in adj[cur] if n not in seen]
            if not nx:
                break
            cur = nx[0]; seen.add(cur); lp.append(cur)
        out.append(lp)
    return out


# ---- head ring
hb = bmesh.new(); hb.from_mesh(head.data); bmesh.ops.remove_doubles(hb, verts=hb.verts, dist=1e-7)
hl = [lp for lp in ordered_loops([e for e in hb.edges if e.is_boundary]) if len(lp) > 20]
hl.sort(key=lambda lp: abs(np.mean([v.co.z for v in lp]) - zr))
hring_v = hl[0]; ring = np.array([v.co[:] for v in hring_v]); ctr = ring[:, :2].mean(0); zh = float(ring[:, 2].mean())
huv = hb.loops.layers.uv.active
ring_loops_uv = [[l[huv].uv[:] for l in v.link_loops] for v in hring_v]
REP["head_ring_n"] = len(ring); REP["head_ring_z_over_H"] = (zh - z0) / H; REP["head_ring_planarity_over_H"] = float(np.ptp(ring[:, 2]) / H)

# ---- body neck edge
bm = bmesh.new(); bm.from_mesh(body.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
tol = SP.get("plane_tol", 0.0015) * H
nedge = [e for e in bm.edges if e.is_boundary and all(abs(v.co.z - zh) < tol for v in e.verts)
         and all(np.linalg.norm(np.array(v.co[:2]) - ctr) < 3 * np.linalg.norm(ring[:, :2] - ctr, axis=1).max() for v in e.verts)]
nverts = list({v for e in nedge for v in e.verts})
REP["body_neck_edges"] = len(nedge); REP["body_neck_arcs"] = len(ordered_loops(nedge))


def polar(P2):
    d = P2 - ctr; return np.arctan2(d[:, 1], d[:, 0]), np.linalg.norm(d, axis=1)


rth, rr = polar(ring[:, :2]); ro = np.argsort(rth)


def periodic(th_known, val, th):
    o = np.argsort(th_known); t = th_known[o]; v = val[o]
    tt = np.concatenate([t - 2 * np.pi, t, t + 2 * np.pi]); vv = np.concatenate([v, v, v])
    if vv.ndim == 1:
        return np.interp(th, tt, vv)
    return np.stack([np.interp(th, tt, vv[:, k]) for k in range(vv.shape[1])], 1)


def ring_point(theta):
    """outermost crossing of the ray from ctr at theta with the head ring polyline."""
    A = ring[:, :2]; B = np.roll(A, -1, 0); e = B - A; q = A - ctr; out = np.empty((len(theta), 2))
    for i, t in enumerate(theta):
        u = np.array([math.cos(t), math.sin(t)]); den = -u[0] * e[:, 1] + u[1] * e[:, 0]
        with np.errstate(divide="ignore", invalid="ignore"):
            s = (-q[:, 0] * e[:, 1] + q[:, 1] * e[:, 0]) / den; w = (u[0] * q[:, 1] - u[1] * q[:, 0]) / den
        ok = (w >= -1e-9) & (w <= 1 + 1e-9) & (s > 0) & np.isfinite(s)
        out[i] = ctr + (s[ok].max() if ok.any() else periodic(rth, rr, np.array([t]))[0]) * u
    return out


NP = np.array([v.co[:] for v in nverts]); nth, nr = polar(NP[:, :2])
tgt = ring_point(nth); dr = np.linalg.norm(tgt - ctr, axis=1) - nr; dz = zh - NP[:, 2]
REP["neck_radial_change_over_H"] = [float(dr.min() / H), float(np.median(dr) / H), float(dr.max() / H)]
REP["neck_angle_coverage_deg"] = float(len(np.unique(np.round(np.degrees(nth) / 5))) * 5)

# band
band = SP.get("band", 0.02) * H; rf = SP.get("r_factor", 1.6)
inband = set(nverts); st = list(nverts)
while st:
    v = st.pop()
    for e in v.link_edges:
        w = e.other_vert(v)
        if w in inband or not (zh - band <= w.co.z <= zh + tol):
            continue
        d2 = np.array(w.co[:2]) - ctr; t = math.atan2(d2[1], d2[0])
        if np.linalg.norm(d2) > rf * periodic(rth, rr, np.array([t]))[0]:
            continue
        inband.add(w); st.append(w)
bv = list(inband); BP = np.array([v.co[:] for v in bv]); bth, br = polar(BP[:, :2])
cdr = periodic(nth, dr, bth); cdz = periodic(nth, dz, bth)
t = np.clip((BP[:, 2] - (zh - band)) / band, 0, 1); wgt = t * t * t * (t * (6 * t - 15) + 10)
radial = wgt * cdr
if SP.get("g1", False):
    # G1 at the seam: the band's radial slope just below the ring is bent to the head neck's slope just above it (per angle),
    # d(s) = w(s) cdr + dslope * s * (1 - s/band)^2  (s = depth below the plane; w'(0) = 0 so d'(0) = dslope; 0 at the band bottom)
    from mathutils.bvhtree import BVHTree as _BVH
    htr = _BVH.FromBMesh(hb); btr = _BVH.FromBMesh(bm)
    dl = SP.get("g1_delta", 0.008) * H; ths = np.linspace(-np.pi, np.pi, 72, endpoint=False)
    def radial_at(tree, z, th, rmax):
        out = np.full(len(th), np.nan)
        for i, t_ in enumerate(th):
            u = mathutils.Vector((math.cos(t_), math.sin(t_), 0.0))
            h = tree.ray_cast(mathutils.Vector((ctr[0], ctr[1], z)), u, rmax)
            if h[0] is not None:
                out[i] = h[3]
        return out
    rring = np.linalg.norm(ring_point(ths) - ctr, axis=1)
    r_up = radial_at(htr, zh + dl, ths, 3 * rring.max())
    r_dn = radial_at(btr, zh - dl, ths, 3 * rring.max())
    r_b0 = periodic(nth, nr, ths)
    hs = (rring - r_up) / dl; bs = (r_dn - r_b0) / dl            # dr/ds (s = depth, positive down)
    dsl = hs - bs; okk = np.isfinite(dsl) & (np.abs(dsl) < 3.0) & (r_dn < 1.3 * rring) & (r_up < 1.3 * rring)
    REP["g1_angles_ok"] = int(okk.sum()); REP["g1_dslope_median_abs"] = float(np.median(np.abs(dsl[okk]))) if okk.any() else None
    if okk.sum() > 8:
        ds_b = periodic(ths[okk], dsl[okk], bth)
        sdep = np.clip(zh - BP[:, 2], 0, band)
        radial = radial + ds_b * sdep * (1 - sdep / band) ** 2
newP = BP.copy(); newP[:, :2] += radial[:, None] * np.c_[np.cos(bth), np.sin(bth)]; newP[:, 2] += wgt * cdz
idx = {v: i for i, v in enumerate(bv)}
for v, p in zip(nverts, tgt):
    newP[idx[v], :2] = p; newP[idx[v], 2] = zh
for v, p in zip(bv, newP):
    v.co = p
mv = np.linalg.norm(newP - BP, axis=1)
REP["band_verts"] = len(bv); REP["band_move_max_over_H"] = float(mv.max() / H)

# ---- colour band (copy of the body texture)
if SP.get("colour", True):
    hn = base_image(head); bn = base_image(body)
    HPX = pixels(hn.image); BPX = pixels(bn.image)
    buv = bm.loops.layers.uv.active
    # colours: every corner of the vertex sampled separately (corners can sit on different UV islands), averaged in colour;
    # body side: only corners of faces below the plane whose colour is skin-like (luminance > skin_lum)
    c_head = np.array([sample(HPX, np.array(u)).mean(0) for u in ring_loops_uv])
    skin_t = SP.get("skin_lum", 0.55); c_body = []
    for v in nverts:
        cs = []
        for l in v.link_loops:
            if l.face.calc_center_median().z < zh:
                c = sample(BPX, np.array([l[buv].uv[:]]))[0]
                if 0.3 * c[0] + 0.59 * c[1] + 0.11 * c[2] > skin_t:
                    cs.append(c)
        c_body.append(np.mean(cs, 0) if cs else np.full(3, np.nan))
    c_body = np.array(c_body); okc = ~np.isnan(c_body[:, 0])
    REP["colour_body_samples"] = int(okc.sum())
    k = 9  # angular smoothing: average over neighbours in angle
    def smooth_ang(th, C):
        o = np.argsort(th); Cs = C[o]; n = len(Cs); out = np.empty_like(Cs)
        for i in range(n):
            out[i] = Cs[[(i + j) % n for j in range(-k, k + 1)]].mean(0)
        R = np.empty_like(C); R[o] = out; return R
    ch = smooth_ang(rth, c_head); cb = smooth_ang(nth[okc], c_body[okc])
    gain_k = np.clip(periodic(rth, ch, nth[okc]) / np.maximum(cb, 1e-3), 0.7, 1.5)
    gain_n = periodic(nth[okc], gain_k, nth)
    REP["colour_gain_rgb_median"] = np.median(gain_n, 0).round(3).tolist(); REP["colour_gain_rgb_minmax"] = [gain_n.min(0).round(3).tolist(), gain_n.max(0).round(3).tolist()]
    # paint model: texel = lerp(texel, head ring colour at that angle, falloff) -- the seam texels equal the head's, fading down the band
    vg = periodic(rth, ch, bth)                    # per band vert target colour
    vw = wgt.copy()
    for v in nverts:
        vw[idx[v]] = 1.0
    OUTPX = BPX.copy(); Hh, W = BPX.shape[:2]
    bandset = set(bv); nf = 0; ntube = 0
    for f in bm.faces:
        if not all(v in bandset for v in f.verts):
            continue
        nf += 1
        ls = list(f.loops)
        tube_face = False
        if SP.get("tube_r"):
            fc = np.array([[v.co.x - ctr[0], v.co.y - ctr[1]] for v in f.verts])
            ft = np.arctan2(fc[:, 1], fc[:, 0]); fr = np.linalg.norm(fc, axis=1)
            tube_face = bool(np.all(fr < SP["tube_r"] * periodic(rth, rr, ft)) and max(v.co.z for v in f.verts) <= zh + 1e-6)
            ntube += tube_face
        for a in range(1, len(ls) - 1):
            tri = [ls[0], ls[a], ls[a + 1]]
            U = np.array([[l[buv].uv.x * W, l[buv].uv.y * Hh] for l in tri])
            G = np.array([np.r_[vw[idx[l.vert]], vg[idx[l.vert]]] for l in tri])
            x0, y0 = np.floor(U.min(0) - 2).astype(int); x1, y1 = np.ceil(U.max(0) + 2).astype(int)
            x0, y0 = max(x0, 0), max(y0, 0); x1, y1 = min(x1, W - 1), min(y1, Hh - 1)
            if x1 < x0 or y1 < y0:
                continue
            X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            T = np.array([[U[0, 0] - U[2, 0], U[1, 0] - U[2, 0]], [U[0, 1] - U[2, 1], U[1, 1] - U[2, 1]]])
            if abs(np.linalg.det(T)) < 1e-9:
                continue
            Ti = np.linalg.inv(T); l1 = Ti[0, 0] * (X - U[2, 0]) + Ti[0, 1] * (Y - U[2, 1]); l2 = Ti[1, 0] * (X - U[2, 0]) + Ti[1, 1] * (Y - U[2, 1]); l3 = 1 - l1 - l2
            pad = 1.5 / max(np.ptp(U[:, 0]), np.ptp(U[:, 1]), 1.0)
            m = (l1 >= -pad) & (l2 >= -pad) & (l3 >= -pad)
            if not m.any():
                continue
            L = np.clip(np.stack([l1, l2, l3], -1), 0, 1); L /= L.sum(-1, keepdims=True)
            g = L @ G
            ys, xs = np.nonzero(m)
            src = BPX[ys + y0, xs + x0, :3]; lt = src @ np.array([0.3, 0.59, 0.11])
            sk = np.clip((lt - 0.5 * skin_t) / (0.5 * skin_t), 0, 1)[:, None]      # dark (collar) texels are left alone
            if tube_face:   # ...except on the neck tube itself: the head's skin fades into its dark texels (neck going into shadow)
                sk = np.ones_like(sk)
            al = g[ys, xs, :1] * sk; OUTPX[ys + y0, xs + x0, :3] = np.clip(BPX[ys + y0, xs + x0, :3] * (1 - al) + g[ys, xs, 1:] * al, 0, 1)
    REP["colour_band_faces"] = nf; REP["colour_tube_faces"] = int(ntube)
    img2 = bpy.data.images.new("vampwarrior_body_basecolor_neckblend", W, Hh, alpha=True)
    img2.pixels.foreach_set(OUTPX.ravel())
    tp = os.path.splitext(SP["out_glb"])[0] + "_body_basecolor.png"
    img2.filepath_raw = tp; img2.file_format = "PNG"; img2.save()
    bn.image = img2
    REP["body_texture"] = tp

bm.to_mesh(body.data); body.data.update()
# ---- normals: band corners -> blend of the new geometric normal and the head ring's normal at that angle (seamless shading)
hme = head.data; hn_c = np.array([c.vector[:] for c in hme.corner_normals])
hvi = np.empty(len(hme.loops), np.int64); hme.loops.foreach_get("vertex_index", hvi)
HV = np.empty(len(hme.vertices) * 3); hme.vertices.foreach_get("co", HV); HV = HV.reshape(-1, 3)
hk = np.round(HV * 1e6).astype(np.int64)
ringkeys = {tuple(np.round(p * 1e6).astype(np.int64)): i for i, p in enumerate(ring)}
rn = np.zeros((len(ring), 3))
for li, vi in enumerate(hvi):
    j = ringkeys.get(tuple(hk[vi]))
    if j is not None:
        rn[j] += hn_c[li]
rn /= np.maximum(np.linalg.norm(rn, axis=1), 1e-9)[:, None]
me = body.data
bn_c = np.array([c.vector[:] for c in me.corner_normals])
bvi = np.empty(len(me.loops), np.int64); me.loops.foreach_get("vertex_index", bvi)
BV = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", BV); BV = BV.reshape(-1, 3)
# geometric smooth vertex normals of the deformed body
me.calc_loop_triangles()
T = np.empty(len(me.loop_triangles) * 3, np.int64); me.loop_triangles.foreach_get("vertices", T); T = T.reshape(-1, 3)
fn = np.cross(BV[T[:, 1]] - BV[T[:, 0]], BV[T[:, 2]] - BV[T[:, 0]])
bk = np.round(BV * 1e6).astype(np.int64); ukb, gb = np.unique(bk, axis=0, return_inverse=True); gb = gb.ravel()
vn = np.zeros((len(ukb), 3))
for k in range(3):
    np.add.at(vn, gb[T[:, k]], fn)
vn /= np.maximum(np.linalg.norm(vn, axis=1), 1e-12)[:, None]
bandw = {tuple(np.round(np.array(p) * 1e6).astype(np.int64)): (w_, th_) for p, w_, th_ in zip(newP, wgt, bth)}
for v in nverts:
    bandw[tuple(np.round(np.array(v.co[:]) * 1e6).astype(np.int64))] = (1.0, math.atan2(v.co.y - ctr[1], v.co.x - ctr[0]))
newn = bn_c.copy(); nb = 0
for li, vi in enumerate(bvi):
    r_ = bandw.get(tuple(bk[vi]))
    if r_ is None:
        continue
    w_, th_ = r_
    n_ring = periodic(rth, rn, np.array([th_]))[0]
    # original (raw) corner normal at the band's lower edge -> the head ring's normal at the ring
    n = (1 - w_) * bn_c[li] + w_ * n_ring
    newn[li] = n / max(np.linalg.norm(n), 1e-9); nb += 1
me.normals_split_custom_set([tuple(x) for x in newn]); me.update()
REP["band_corner_normals_set"] = nb


def seg_dist(P, Q):
    A = Q; B = np.roll(Q, -1, 0); e = B - A; out = np.empty(len(P))
    for i, p in enumerate(P):
        w = np.clip(((p - A) * e).sum(1) / np.maximum((e * e).sum(1), 1e-20), 0, 1); out[i] = np.linalg.norm(A + w[:, None] * e - p, axis=1).min()
    return out


g = seg_dist(np.array([v.co[:] for v in nverts]), ring)   # body edge verts -> head ring polyline (should be ~0)
REP["body_edge_to_head_ring_max_over_H"] = float(g.max() / H)
body.name = "vampwarrior_body"; head.name = "vampwarrior_head"
export_glb(body, SP["out_glb"], objs=[body, head])
json.dump(REP, open(SP["report"], "w"), indent=1)
print("JOIN", json.dumps(REP))
