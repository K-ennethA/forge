"""vampwarrior_v10b_headblend.py -- <spec.json> (Blender python, for mathutils.BVHTree) : reshape ONLY the head's lower neck band so it meets
the body's neck surface (no step, no flare, no notch); the face / ears / jaw line are untouched (byte-identical positions + normals).
Everything is read / written with vampwarrior_v10b_glb.Glb (no Blender import / export round trip), so the new head glb differs from the
LOCKED one only in the POSITION / NORMAL values of the band vertices (+ the POSITION min / max).

Frame: Blender body frame (front -y, up +z). The locked head glb goes there by Blender(glTF) then the placement matrix (uniform scale +
translation). Polar coordinates about the head neck ring's centre; s = height above the ring plane zh.
1. tables over theta (spec.n_theta bins):
   r_h   head ring radius (outermost crossing of the ring polyline);
   r_b   the body's outer neck surface radius just below the plane (z = zh - spec.probe_dz H): the outermost body hit of a ray from the
         axis inside [spec.r_lo, spec.r_hi] x r_h (inner shells and the collar / trapezius further out are ignored);
   d0    = min(0, r_b + margin - r_h) where the body has a neck surface there, else 0 (the head is only ever narrowed: the flare);
   d     = an upper envelope of d0 (running max over +-spec.env_deg, Gaussian sigma spec.smooth_deg, then max(d, d0) again):
           the ring never ends up inside the body's surface (no slit);
   d_lf  = d smoothed over spec.lf_deg: the band above the lowest spec.hf_h H follows only d_lf (no wobble / wrinkles up the neck);
   B     = band height: spec.band_frac x (jaw line - zh), clipped to [band_min, band_max] H and smoothed; the jaw line per theta = the
           lowest head vertex whose radius exceeds spec.jaw_r x r_h (the chin / jaw underside);
   c     = G1 term: the head neck's slope at the ring is bent to the body neck's slope just below (dr/ddepth), clipped to +-spec.g1_max,
           smoothed (sigma spec.g1_smooth_deg); 0 where the body has no neck surface.
2. per head vertex with 0 <= s <= B(theta):  t = s / B,  w = 1 - smootherstep(t),
       r' = r + w d_lf + w_hf (d - d_lf) + c(theta) s (1 - t)^2   (w_hf = 1 - smootherstep(s / hf_h))           (radial, horizontal; z and UVs unchanged; s > B: no change at all)
   + (spec.ext_h > 0) the lowest ext_h H blends onto the body's surface continued upward with its own slope (tangent continuity).
3. normals: n' = normalize(n + (g' - g)), g / g' = area-weighted geometric normals of the welded mesh before / after (the original
   shading detail is kept, the deformation's rotation added); in the lowest spec.nblend_h H the normal blends to the body's interpolated
   normal at the nearest body point (only where that point is within spec.nblend_dist H): no shading step at the seam. nblend_target
   "smooth" (default): the body's smooth geometric normal there (the patch gives the body's seam rows the same smooth normals).
4. jobs: apply the same field to each copy (the locked head glb -> a NEW head version; the head mesh inside an assembled glb, patched in
   place). Reports: drift above the band (must be 0), band moves, the ring-to-body gap (head ring vertex -> nearest body surface), and a
   ring-inside-body check (ray from the axis at the ring height).
spec: {"placement": json, "body": glb (the body the head meets: clean master or the LOD), "head_ref": locked head glb (tables come from it),
       "params": {...}, "jobs": [{"name", "glb", "mesh": name|null(first), "frame": "head"|"body", "out": glb}], "report": json,
       "tables_npz": path}"""
import sys, os, json, math, numpy as np, mathutils
from mathutils.bvhtree import BVHTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_v10b_glb import Glb, to_blender, to_gltf, smooth_normals
SP = json.load(open(sys.argv[sys.argv.index("--") + 1]))
PL = json.load(open(SP["placement"])); H = PL["body_H"]; z0 = PL["body_z0"]
M = np.array(PL["matrix"]); sM = float(PL["scale"]); A = M[:3, :3]; tM = M[:3, 3]
P_ = dict(n_theta=1440, probe_dz=0.001, r_lo=0.6, r_hi=1.03, margin=0.0003, env_deg=3.0, smooth_deg=3.0, band_frac=0.7, band_min=0.012,
          band_max=0.035, band_smooth_deg=10.0, jaw_r=1.2, g1=True, g1_dz=(0.001, 0.006), g1_max=0.5, g1_smooth_deg=10.0,
          nblend_h=0.005, nblend_dist=0.0015, lf_deg=8.0, hf_h=0.004, ext_h=0.0, ext_dz=(0.0003, 0.003), ext_k=(-0.6, 1.0), ext_smooth_deg=6.0)
P_.update(SP.get("params", {})); PR = P_
REP = {"params": PR}


def mesh_arrays(g, mesh):
    mi = 0 if mesh is None else g.mesh_index(mesh); pr = g.prim(mi)
    return mi, pr, g.acc(pr["attributes"]["POSITION"]).astype(np.float64), g.acc(pr["attributes"]["NORMAL"]).astype(np.float64), \
        g.acc(pr["indices"]).astype(np.int64).reshape(-1, 3)


def head_to_body(P):
    return to_blender(P) @ A.T + tM


def body_to_head(Pb):
    return to_gltf((Pb - tM) @ np.linalg.inv(A).T)


def weld(P):
    k = np.round(P * 1e7).astype(np.int64); u, inv = np.unique(k, axis=0, return_inverse=True); return inv.ravel(), len(u)


def geo_normals(P, T, inv, nu):
    fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]); vn = np.zeros((nu, 3))
    for k in range(3):
        np.add.at(vn, inv[T[:, k]], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1), 1e-20)[:, None]; return vn[inv]


def boundary_loops(T, inv):
    """boundary edges of the welded mesh -> list of welded-vertex loops"""
    E = np.sort(np.c_[inv[T[:, [0, 1]]], inv[T[:, [1, 2]]], inv[T[:, [2, 0]]]].reshape(-1, 2), 1)
    u, c = np.unique(E, axis=0, return_counts=True); be = u[c == 1]
    adj = {}
    for a, b in be:
        adj.setdefault(a, []).append(b); adj.setdefault(b, []).append(a)
    seen = set(); loops = []
    for s in adj:
        if s in seen:
            continue
        lp = [s]; seen.add(s); cur = s
        while True:
            nx = [n for n in adj[cur] if n not in seen]
            if not nx:
                break
            cur = nx[0]; seen.add(cur); lp.append(cur)
        loops.append(lp)
    return loops


def circ_gauss(v, sigma_bins):
    n = len(v); k = int(max(1, round(4 * sigma_bins))); x = np.arange(-k, k + 1); w = np.exp(-0.5 * (x / max(sigma_bins, 1e-9)) ** 2); w /= w.sum()
    vv = np.concatenate([v[-k:], v, v[:k]]); return np.convolve(vv, w, mode="valid")[:n]


def circ_max(v, half):
    n = len(v); out = v.copy()
    for j in range(1, half + 1):
        out = np.maximum(out, np.maximum(np.roll(v, j), np.roll(v, -j)))
    return out


def interp_theta(TH, tab, th):
    n = len(TH); d = TH[1] - TH[0]; f = (th - TH[0]) / d; i0 = np.floor(f).astype(int); a = f - i0
    return tab[i0 % n] * (1 - a) + tab[(i0 + 1) % n] * a


# ---------------- body
gb = Glb(SP["body"]); _, _, PBg, NBg, TB = mesh_arrays(gb, None)
PB = to_blender(PBg); NB = to_blender(NBg)
if PR.get("nblend_target", "smooth") == "smooth":
    # the seam target = the body's smooth GEOMETRIC normal (the shipped body normals are noisy near the cut row; the body side of the
    # seam gets the same smooth normals in vampwarrior_v10b_patch.py)
    NB = to_blender(smooth_normals(PBg, TB))
btree = BVHTree.FromPolygons([tuple(p) for p in PB], [tuple(t) for t in TB], all_triangles=True)

# ---------------- reference head (tables)
gh = Glb(SP["head_ref"]); _, _, PHg, NHg, TH_ = mesh_arrays(gh, None)
PH = head_to_body(PHg)
inv, nu = weld(PH)
zr = z0 + PL["ring_z_over_H"] * H
loops = [lp for lp in boundary_loops(TH_, inv) if len(lp) > 20]
Pu = np.zeros((nu, 3)); Pu[inv] = PH
loops.sort(key=lambda lp: abs(Pu[lp, 2].mean() - zr))
ring = Pu[loops[0]]; zh = float(ring[:, 2].mean()); ctr = ring[:, :2].mean(0)
REP["ring_n"] = len(ring); REP["ring_planarity_over_H"] = float(np.ptp(ring[:, 2]) / H); REP["zh_over_H"] = (zh - z0) / H
TH = np.linspace(-math.pi, math.pi, PR["n_theta"], endpoint=False); dth = TH[1] - TH[0]


def ring_radius(theta):
    Aa = ring[:, :2]; Bb = np.roll(Aa, -1, 0); e = Bb - Aa; q = Aa - ctr; out = np.empty(len(theta))
    for i, t in enumerate(theta):
        u = np.array([math.cos(t), math.sin(t)]); den = -u[0] * e[:, 1] + u[1] * e[:, 0]
        with np.errstate(divide="ignore", invalid="ignore"):
            s = (-q[:, 0] * e[:, 1] + q[:, 1] * e[:, 0]) / den; w = (u[0] * q[:, 1] - u[1] * q[:, 0]) / den
        ok = (w >= -1e-9) & (w <= 1 + 1e-9) & (s > 0) & np.isfinite(s); out[i] = s[ok].max()
    return out


def hits(tree, z, t, rmax):
    u = mathutils.Vector((math.cos(t), math.sin(t), 0)); o = mathutils.Vector((ctr[0], ctr[1], z)); out = []; d0 = 0.0
    for _ in range(16):
        h = tree.ray_cast(o + u * (d0 + 1e-7), u, rmax - d0)
        if h[0] is None:
            break
        d0 = d0 + 1e-7 + h[3]; out.append(d0)
    return out


rh = ring_radius(TH)


def body_r(z):
    rb = np.full(len(TH), np.nan)
    for i, t in enumerate(TH):
        hs = [r for r in hits(btree, z, t, PR["r_hi"] * rh[i] * 1.5) if PR["r_lo"] * rh[i] <= r <= PR["r_hi"] * rh[i]]
        if hs:
            rb[i] = max(hs)
    return rb


rb = body_r(zh - PR["probe_dz"] * H)
valid = ~np.isnan(rb)
d0 = np.where(valid, np.minimum(0.0, np.nan_to_num(rb) + PR["margin"] * H - rh), 0.0)
half = int(round(math.radians(PR["env_deg"]) / dth))
d = circ_gauss(circ_max(d0, half), math.radians(PR["smooth_deg"]) / dth)
d = np.maximum(d, d0)
d = circ_gauss(d, 1.0); d = np.maximum(d, d0)
REP["valid_body_deg"] = float(valid.mean() * 360); REP["d0_min_over_H"] = float(d0.min() / H); REP["d_min_over_H"] = float(d.min() / H)
REP["flare_removed_deg"] = float((d < -1e-4 * H).mean() * 360)

# jaw line / band height
thv = np.arctan2(PH[:, 1] - ctr[1], PH[:, 0] - ctr[0]); rv = np.linalg.norm(PH[:, :2] - ctr, axis=1); sv = PH[:, 2] - zh
rhv = interp_theta(TH, rh, thv)
jaw = np.full(len(TH), np.inf); bins = np.floor((thv - TH[0]) / dth).astype(int) % len(TH)
sel = (rv > PR["jaw_r"] * rhv) & (sv > 0.004 * H)
np.minimum.at(jaw, bins[sel], sv[sel])
jaw_s = circ_max(np.where(np.isinf(jaw), -np.inf, -jaw), int(round(math.radians(4) / dth)))   # lowest jaw nearby (conservative)
jaw_s = -jaw_s; jaw_s[np.isinf(jaw_s)] = PR["band_max"] * H / PR["band_frac"]
B = np.clip(PR["band_frac"] * jaw_s, PR["band_min"] * H, PR["band_max"] * H)
B = circ_gauss(B, math.radians(PR["band_smooth_deg"]) / dth); B = np.minimum(B, np.clip(PR["band_frac"] * jaw_s, PR["band_min"] * H, None))
REP["band_over_H"] = [float(B.min() / H), float(np.median(B) / H), float(B.max() / H)]
REP["jaw_s_over_H"] = [float(jaw_s.min() / H), float(np.median(jaw_s) / H)]

# G1 slope term
c = np.zeros(len(TH))
if PR["g1"]:
    dz1, dz2 = PR["g1_dz"]
    rb1 = body_r(zh - dz1 * H); rb2 = body_r(zh - dz2 * H)
    htree = BVHTree.FromPolygons([tuple(p) for p in PH], [tuple(t) for t in TH_], all_triangles=True)
    def head_r(z):
        out = np.full(len(TH), np.nan)
        for i, t in enumerate(TH):
            hs = [r for r in hits(htree, z, t, 2 * rh[i]) if r > 0.5 * rh[i]]
            if hs:
                out[i] = max(hs)
        return out
    hr1 = head_r(zh + dz1 * H); hr2 = head_r(zh + dz2 * H)
    kb = (rb2 - rb1) / ((dz2 - dz1) * H)            # dr / d(depth) of the body below the ring
    kh = (hr1 - hr2) / ((dz2 - dz1) * H)            # dr / d(depth) of the head above the ring
    cc = kh - kb                                    # added d r / d s at the ring
    okc = np.isfinite(cc) & valid & (d0 < 0)
    cc = np.where(okc, np.clip(cc, -PR["g1_max"], PR["g1_max"]), 0.0)
    c = circ_gauss(cc, math.radians(PR["g1_smooth_deg"]) / dth)
    REP["g1_ok_deg"] = float(okc.mean() * 360); REP["g1_c_minmax"] = [float(c.min()), float(c.max())]
d_lf = circ_gauss(d, math.radians(PR["lf_deg"]) / dth)          # smooth part (whole band); d - d_lf only in the lowest hf_h (meets the body exactly)
np.savez(SP["tables_npz"], TH=TH, rh=rh, rb=rb, d0=d0, d=d, d_lf=d_lf, B=B, c=c, jaw=jaw_s, H=H, zh=zh, ctr=ctr)


# body-slope extension (spec.ext_h > 0): the lowest ext_h H of the head band is pulled onto the body's neck surface continued upward
# with the body's own slope just below the ring (r_ext = ring + d - kb s), so the head meets the body tangent-continuous (no lip / crease
# from the raw head's slightly flared cut row); only where the body has a neck surface (validity smoothed over theta)
kb_ext = np.zeros(len(TH)); vs = np.zeros(len(TH))
if PR["ext_h"] > 0:
    e1, e2 = PR["ext_dz"]; ra = body_r(zh - e1 * H); rb_ = body_r(zh - e2 * H)
    kk = (rb_ - ra) / ((e2 - e1) * H); okk = np.isfinite(kk) & valid & (d0 < 0)
    kk = np.where(okk, np.clip(kk, *PR["ext_k"]), 0.0)
    wv = circ_gauss(okk.astype(float), math.radians(PR["ext_smooth_deg"]) / dth)
    kb_ext = circ_gauss(kk, math.radians(PR["ext_smooth_deg"]) / dth) / np.maximum(wv, 1e-6) * (wv > 1e-3)
    vs = np.clip(circ_gauss(okk.astype(float), 2.0), 0, 1)
    REP["ext_ok_deg"] = float(okk.mean() * 360); REP["ext_kb_minmax"] = [float(kb_ext.min()), float(kb_ext.max())]
np.savez(SP["tables_npz"].replace(".npz", "_ext.npz"), kb_ext=kb_ext, vs=vs)


def field(Pb):
    """body-frame positions -> deformed positions, band mask, weight w"""
    th = np.arctan2(Pb[:, 1] - ctr[1], Pb[:, 0] - ctr[0]); s = Pb[:, 2] - zh
    Bv = interp_theta(TH, B, th); band = (s >= -1e-9 * H) & (s <= Bv)
    t = np.clip(s / Bv, 0, 1); w = 1 - t * t * t * (t * (6 * t - 15) + 10)
    th_ = np.clip(s / (PR["hf_h"] * H), 0, 1); w_hf = 1 - th_ * th_ * th_ * (th_ * (6 * th_ - 15) + 10)
    dlf = interp_theta(TH, d_lf, th)
    dr = w * dlf + w_hf * (interp_theta(TH, d, th) - dlf) + interp_theta(TH, c, th) * np.clip(s, 0, None) * (1 - t) ** 2
    if PR["ext_h"] > 0:
        r0 = np.linalg.norm(Pb[:, :2] - ctr, axis=1); rc = r0 + dr
        r_ext = interp_theta(TH, rh + d, th) - interp_theta(TH, kb_ext, th) * np.clip(s, 0, None)
        te = np.clip(s / (PR["ext_h"] * H), 0, 1); we = (1 - te * te * te * (te * (6 * te - 15) + 10)) * interp_theta(TH, vs, th)
        dr = dr + we * (r_ext - rc)
    dr = np.where(band, dr, 0.0)
    out = Pb.copy(); out[:, 0] += dr * np.cos(th); out[:, 1] += dr * np.sin(th)
    return out, band, np.where(band, w, 0.0), s


def body_normal_at(p):
    loc, fn, fi, dist = btree.find_nearest(mathutils.Vector(p))
    if loc is None:
        return None, None
    tri = TB[fi]; a, b, cpt = PB[tri]; l = np.array(loc)
    v0, v1, v2 = b - a, cpt - a, l - a; d00 = v0 @ v0; d01 = v0 @ v1; d11 = v1 @ v1; d20 = v2 @ v0; d21 = v2 @ v1
    den = d00 * d11 - d01 * d01
    if abs(den) < 1e-30:
        return np.array(fn), dist
    vb = (d11 * d20 - d01 * d21) / den; wb = (d00 * d21 - d01 * d20) / den; ub = 1 - vb - wb
    n = ub * NB[tri[0]] + vb * NB[tri[1]] + wb * NB[tri[2]]; return n / max(np.linalg.norm(n), 1e-20), dist


REP["jobs"] = {}
for job in SP["jobs"]:
    g = Glb(job["glb"]); mi, pr, Pg, Ng, T = mesh_arrays(g, job.get("mesh"))
    if job["frame"] == "head":
        Pb = head_to_body(Pg); Nb = to_blender(Ng) @ (A / sM).T
    else:
        Pb = to_blender(Pg); Nb = to_blender(Ng)
    Pn, band, w, s = field(Pb)
    iv, nuv = weld(Pb)
    g_old = geo_normals(Pb, T, iv, nuv); g_new = geo_normals(Pn, T, iv, nuv)
    Nn = Nb.copy()
    nn = Nb[band] + (g_new[band] - g_old[band]); Nn[band] = nn / np.maximum(np.linalg.norm(nn, axis=1), 1e-20)[:, None]
    nbl = 0
    low = np.nonzero(band & (s <= PR["nblend_h"] * H))[0]
    for i in low:
        nb_, dist = body_normal_at(Pn[i])
        if nb_ is None or dist > PR["nblend_dist"] * H:
            continue
        tt = s[i] / (PR["nblend_h"] * H); wn = 1 - tt * tt * (3 - 2 * tt)
        v = (1 - wn) * Nn[i] + wn * nb_; Nn[i] = v / max(np.linalg.norm(v), 1e-20); nbl += 1
    mv = np.linalg.norm(Pn - Pb, axis=1)
    # ring checks (welded ring of this copy)
    lps = [lp for lp in boundary_loops(T, iv) if len(lp) > 20]
    Pu2 = np.zeros((nuv, 3)); Pu2[iv] = Pn
    lps.sort(key=lambda lp: abs(Pu2[lp, 2].mean() - zh)); rg = Pu2[lps[0]]
    gaps = np.array([btree.find_nearest(mathutils.Vector(p))[3] for p in rg])
    inside = 0
    for p in rg:
        t_ = math.atan2(p[1] - ctr[1], p[0] - ctr[0]); r_ = math.hypot(p[0] - ctr[0], p[1] - ctr[1])
        hs = [r for r in hits(btree, p[2] - PR["probe_dz"] * H, t_, 1.03 * r_ * 1.2) if 0.6 * r_ <= r <= 1.03 * r_]
        if hs and max(hs) > r_ + 1e-5 * H:
            inside += 1
    # back to the file frame
    if job["frame"] == "head":
        Pout = body_to_head(Pn); Nout = to_gltf(Nn @ np.linalg.inv(A / sM).T)
    else:
        Pout = to_gltf(Pn); Nout = to_gltf(Nn)
    Pf = Pg.astype(np.float32).copy(); Nf = Ng.astype(np.float32).copy()
    Pf[band] = Pout[band].astype(np.float32); Nf[band] = Nout[band].astype(np.float32)
    Nf[band] /= np.linalg.norm(Nf[band], axis=1, keepdims=True)
    unchanged = ~band
    drift_pos = int((Pf[unchanged] != g.acc(pr["attributes"]["POSITION"])[unchanged]).any(1).sum())
    drift_nrm = int((Nf[unchanged] != g.acc(pr["attributes"]["NORMAL"])[unchanged]).any(1).sum())
    g.set_acc(pr["attributes"]["POSITION"], Pf); g.set_acc(pr["attributes"]["NORMAL"], Nf)
    os.makedirs(os.path.dirname(job["out"]), exist_ok=True); g.save(job["out"])
    above = Pb[:, 2] > zh + B.max() + 1e-9
    REP["jobs"][job["name"]] = {"out": job["out"], "verts": int(len(Pb)), "band_verts": int(band.sum()), "moved_verts": int((mv > 1e-9 * H).sum()),
                                "move_max_over_H": float(mv.max() / H), "move_median_moved_over_H": float(np.median(mv[mv > 1e-9 * H]) / H) if (mv > 1e-9 * H).any() else 0,
                                "highest_moved_s_over_H": float(s[mv > 1e-9 * H].max() / H) if (mv > 1e-9 * H).any() else 0,
                                "drift_outside_band_pos": drift_pos, "drift_outside_band_nrm": drift_nrm, "verts_above_band_max": int(above.sum()),
                                "normals_blended_to_body": nbl, "ring_n": len(rg), "ring_gap_over_H": [float(np.median(gaps) / H), float(np.percentile(gaps, 95) / H), float(gaps.max() / H)],
                                "ring_verts_inside_body": inside}
    print("JOB", job["name"], json.dumps(REP["jobs"][job["name"]]))
json.dump(REP, open(SP["report"], "w"), indent=1)
print("HEADBLEND", json.dumps({k: v for k, v in REP.items() if k != "jobs"}))
