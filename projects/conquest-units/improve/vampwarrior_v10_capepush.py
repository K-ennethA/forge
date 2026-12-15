"""vampwarrior_v10_capepush.py -- <spec.json> : push ONLY the cape region that sits inside the body out to a small clearance.
Geometry (probe vampwarrior_v10_capeprobe.py): the cape's side sheet slices lengthwise through the A-pose upper arms and dips into
the shoulder tops. The sheet in the character sheet drapes OVER the arms, and the inward exit (toward the torso) is twice as far and
often through the torso, so every offender exits OUTWARD: candidate directions r (horizontal radial from the torso axis),
r + 0.5z, r + z, z; the one with the shortest exact exit (ray march to the first point outside the body with >= clearance).
Inside = nearest-face winding sign confirmed by a 7-ray parity majority (raw winding is flipped in places).
Displacement field (no per-vertex projection, so the sheet never tears to two sides):
  directions smoothed over offenders within dir_r x H, exit recomputed along the smoothed direction;
  magnitude m(p) = max_q need_q * w(|p0 - q0| / R_q), R_q = max(r_min, r_k * need_q) x H, w = (1 - s^2)^2 (rest-pose distances, so the
  cape's two walls and adjacent folds move together); direction = need*w weighted mean of the offenders' directions;
  rounds: re-measure from the moved positions, add the increment; light spatial smoothing between rounds (not after the last).
spec: {"body": glb, "cape": glb, "out_glb": abs, "report": abs json, "H": .., "z0": .., "clearance": 0.003 (x H),
       "r_min": 0.025, "r_k": 1.5, "dir_r": 0.02, "rounds": 6, "smooth_r": 0.006, "y_axis": 0.0,
       "heat": {"frame": frame.json, "out_prefix": abs prefix, "views": [[name, az, el, [fx,fy,fz] | null, r | null], ...]} | null}"""
import bpy, bmesh, sys, os, json, math, time, numpy as np, mathutils
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_v10_common import import_glb, export_glb
SP = json.load(open(sys.argv[sys.argv.index("--") + 1]))
H = SP["H"]; Z0 = SP["z0"]; C = SP.get("clearance", 0.003) * H
T0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
bodies = import_glb(SP["body"])
bb = bmesh.new()
for o in bodies:
    t = bmesh.new(); t.from_mesh(o.data); t.transform(o.matrix_world); m = bpy.data.meshes.new("t"); t.to_mesh(m); bb.from_mesh(m); t.free()
bmesh.ops.remove_doubles(bb, verts=bb.verts, dist=1e-6); bb.normal_update()
BT = BVHTree.FromBMesh(bb)
cape = import_glb(SP["cape"])[0]
cape.data.transform(cape.matrix_world); cape.matrix_world.identity()
me = cape.data
Vs = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", Vs); Vs = Vs.reshape(-1, 3)
uk, grp = np.unique(np.round(Vs * 1e6).astype(np.int64), axis=0, return_inverse=True); grp = grp.ravel()
P0 = np.zeros((len(uk), 3)); np.add.at(P0, grp, Vs); P0 /= np.bincount(grp)[:, None]
NV = len(P0)
PAR = [mathutils.Vector(d).normalized() for d in ((0, 0, 1), (0.3, 0.2, 1), (1, 0.1, 0.05), (-1, 0.1, 0.05), (0.1, 1, 0.05), (0.1, -1, 0.05), (0.2, 0.1, -1))]


def parity_inside(p):
    odd = 0
    for d in PAR:
        o = p.copy(); n = 0
        for _ in range(64):
            h = BT.ray_cast(o, d, 10.0)
            if h[0] is None:
                break
            n += 1; o = h[0] + d * 1e-6
        odd += n % 2
    return odd * 2 > len(PAR)


def sdist(p, robust=True):
    p = mathutils.Vector(p); loc, n, i, d = BT.find_nearest(p)
    if (p - loc).dot(n) >= 0:
        return d
    if robust and not parity_inside(p):
        return d
    return -d


def sd_all(P, robust=True):
    return np.array([sdist(p, robust) for p in P])


def exit_need(p, u, maxd=0.2):
    """distance along u to the first point outside the body with clearance >= C (None if > maxd x H)."""
    p = mathutils.Vector(p); u = mathutils.Vector(u).normalized(); t = 0.0
    for _ in range(48):
        s = sdist(p + u * t)
        if s >= C:
            return t
        if s < 0:
            h = BT.ray_cast(p + u * (t + 1e-6), u, maxd * H)
            if h[0] is None:
                return None
            t += h[3] + 1e-5
        else:
            t += (C - s) + 1e-5
        if t > maxd * H:
            return None
    return None


def candidates(p):
    r = np.array([p[0], p[1] - SP.get("y_axis", 0.0), 0.0]); nr = np.linalg.norm(r)
    r = r / nr if nr > 1e-9 else np.array([1.0, 0, 0])
    z = np.array([0, 0, 1.0])
    return [r, (r + 0.5 * z) / np.linalg.norm(r + 0.5 * z), (r + z) / np.linalg.norm(r + z), z]


KD0 = KDTree(NV)
for i, p in enumerate(P0):
    KD0.insert(p, i)
KD0.balance()
SR = SP.get("smooth_r", 0.006) * H
D = np.zeros((NV, 3)); hist = []
rounds = int(SP.get("rounds", 6))
sd0 = None
for rd in range(rounds):
    P = P0 + D
    # only verts near the body can offend: test all (cheap: nearest query), parity only on negatives
    sd = sd_all(P)
    if sd0 is None:
        sd0 = sd.copy()
    O = np.nonzero(sd < C)[0]
    rec = {"round": rd, "inside": int((sd < 0).sum()), "below_clearance": int(len(O)), "min_sd_over_H": float(sd.min() / H)}
    if len(O):
        newo = sd0[O] >= C
        rec["new_offenders"] = int(newo.sum()); rec["new_z_over_H"] = [round(float(np.percentile((P0[O[newo], 2] - Z0) / H, q)), 3) for q in (0, 50, 100)] if newo.any() else None
    hist.append(rec); print("ROUND", rec, round(time.time() - T0, 1), flush=True)
    if not len(O):
        break
    # verts that were CLEAR at rest and that our own falloff pushed into the body (the sheet below the upper arm running into the
    # forearm): never chase them outward (that cascades down the arm); scale their displacement back instead (bisection on
    # s in [0,1], s = 0 is the clear rest position), as a smooth attenuation field of radius att_r x H
    On = O[sd0[O] >= C]
    if len(On):
        AR = SP.get("att_r", 0.012) * H
        A = np.ones(NV)
        for i in On:
            lo, hi = 0.0, 1.0
            for _ in range(10):
                mid = 0.5 * (lo + hi)
                if sdist(P0[i] + mid * D[i]) >= C:
                    lo = mid
                else:
                    hi = mid
            s_ = lo * 0.95
            hits = KD0.find_range(P0[i], AR)
            idx = np.array([h[1] for h in hits]); dd = np.array([h[2] for h in hits]); w = (1 - (dd / AR) ** 2) ** 2
            A[idx] = np.minimum(A[idx], 1 - (1 - s_) * w)
        A[sd0 < C] = 1.0          # rest offenders keep their push
        D *= A[:, None]
        rec["attenuated"] = int(len(On))
        P = P0 + D; sd = sd_all(P)
    O = np.nonzero((sd < C) & (sd0 < C))[0]
    if not len(O):
        continue
    # per-offender best outward direction
    U = np.zeros((len(O), 3)); NEED = np.zeros(len(O)); ok = np.zeros(len(O), bool)
    for j, i in enumerate(O):
        best = None
        for u in candidates(P[i]):
            e = exit_need(P[i], u)
            if e is not None and (best is None or e < best[0]):
                best = (e, u)
        if best is None:      # fallback: nearest body normal
            loc, n, _, d = BT.find_nearest(mathutils.Vector(P[i])); u = np.array(n[:]); e = exit_need(P[i], u, 0.5)
            best = (e if e is not None else 0.0, u)
        NEED[j], U[j] = best; ok[j] = True
    # smooth directions over offenders (rest positions), re-measure along the smoothed direction
    kdo = KDTree(len(O))
    for j, i in enumerate(O):
        kdo.insert(P0[i], j)
    kdo.balance()
    DR = SP.get("dir_r", 0.02) * H
    U2 = np.zeros_like(U)
    for j, i in enumerate(O):
        acc = np.zeros(3)
        for co, k, d in kdo.find_range(P0[i], DR):
            acc += (1 - (d / DR) ** 2) ** 2 * (NEED[k] + 1e-4 * H) * U[k]
        n_ = np.linalg.norm(acc); U2[j] = acc / n_ if n_ > 1e-12 else U[j]
    for j, i in enumerate(O):
        e = exit_need(P[i], U2[j])
        if e is not None and e <= 1.5 * NEED[j] + 0.002 * H:
            NEED[j] = e; U[j] = U2[j]
    rec["need_max_over_H"] = float(NEED.max() / H); rec["need_p95_over_H"] = float(np.percentile(NEED, 95) / H)
    # displacement field: max-envelope magnitude, need-weighted direction
    M = np.zeros(NV); DIR = np.zeros((NV, 3))
    for j, i in enumerate(O):
        R = max(SP.get("r_min", 0.025) * H, SP.get("r_k", 1.5) * NEED[j])
        hits = KD0.find_range(P0[i], R)
        if not hits:
            continue
        idx = np.array([h[1] for h in hits]); dd = np.array([h[2] for h in hits])
        w = (1 - (dd / R) ** 2) ** 2
        M[idx] = np.maximum(M[idx], NEED[j] * w)
        DIR[idx] += (NEED[j] * w + 1e-9)[:, None] * U[j]
    nd = np.linalg.norm(DIR, axis=1); mv = nd > 0
    DIR[mv] /= nd[mv][:, None]
    # the offender itself must receive its full need along its own direction: scale for the angle to the blended direction
    cosj = np.clip((DIR[O] * U).sum(1), 0.3, 1.0)
    M[O] = np.maximum(M[O], NEED / cosj)
    inc = M[:, None] * DIR
    if rd < rounds - 1:
        # light spatial smoothing of the increment (rest neighbours within smooth_r), only where it moves
        S = inc.copy(); act = np.nonzero(M > 1e-7)[0]
        for i in act:
            hits = KD0.find_range(P0[i], SR)
            idx = np.array([h[1] for h in hits]); dd = np.array([h[2] for h in hits]); w = (1 - (dd / SR) ** 2) ** 2
            S[i] = (w[:, None] * inc[idx]).sum(0) / w.sum()
        # keep at least the offenders' own increment (smoothing never under-shoots a constraint by more than half)
        inc = np.where((np.linalg.norm(S, axis=1) < np.linalg.norm(inc, axis=1) * 0.5)[:, None], inc, S)
    D += inc
P = P0 + D
sd = sd_all(P); sd_plain = sd_all(P, robust=False)
mvn = np.linalg.norm(D, axis=1)
REP = {"clearance_over_H": SP.get("clearance", 0.003), "params": {k: SP.get(k) for k in ("r_min", "r_k", "dir_r", "rounds", "smooth_r", "att_r")},
       "rounds": hist, "n_welded": int(NV),
       "rest": {"inside": int((sd0 < 0).sum()), "below_clearance": int((sd0 < C).sum()), "min_sd_over_H": float(sd0.min() / H)},
       "final": {"inside": int((sd < 0).sum()), "below_clearance": int((sd < C).sum()), "min_clearance_over_H": float(sd.min() / H),
                 "plain_sign_inside": int((sd_plain < 0).sum()), "plain_sign_min_over_H": float(sd_plain.min() / H)},
       "moved_verts": int((mvn > 1e-7).sum()), "moved_max_over_H": float(mvn.max() / H),
       "moved_hist_over_H": dict(zip(["<.002", "<.005", "<.01", "<.02", "<.03", "<.05", ">=.05"],
                                     np.histogram(mvn[mvn > 1e-7] / H, bins=[0, 0.002, 0.005, 0.01, 0.02, 0.03, 0.05, 1])[0].tolist())),
       "moved_region_z_over_H": [float((P0[mvn > 1e-7][:, 2].min() - Z0) / H), float((P0[mvn > 1e-7][:, 2].max() - Z0) / H)] if (mvn > 1e-7).any() else None,
       "residual_inside_at_over_H": [[round(float(P[i, 0] / H), 3), round(float(P[i, 1] / H), 3), round(float((P[i, 2] - Z0) / H), 3), round(float(sd[i] / H), 4)]
                                     for i in np.nonzero(sd < 0)[0][:30]]}
me.vertices.foreach_set("co", P[grp].astype(np.float32).ravel()); me.update()
cb = bmesh.new(); cb.from_mesh(me); bmesh.ops.remove_doubles(cb, verts=cb.verts, dist=1e-6)
REP["final"]["intersecting_face_pairs"] = len(BT.overlap(BVHTree.FromBMesh(cb))); cb.free()
os.makedirs(os.path.dirname(SP["out_glb"]), exist_ok=True)
export_glb(cape, SP["out_glb"])
np.save(os.path.splitext(SP["report"])[0] + "_disp.npy", D)
REP["seconds"] = round(time.time() - T0, 1)
json.dump(REP, open(SP["report"], "w"), indent=1)
print("PUSH", json.dumps({k: v for k, v in REP.items() if k != "residual_inside_at_over_H"}))

hs = SP.get("heat")
if hs:
    FR = json.load(open(hs["frame"]))
    cl = SP.get("clearance", 0.003)
    sdv = sd[grp] / H; mvv = mvn[grp] / H
    col = np.zeros((len(sdv), 4)); col[:, 3] = 1
    # grey = untouched; blue ramp = moved (light -> dark with distance); red inside; orange below clearance
    col[:, :3] = 0.6
    s = mvv > 1e-6; f = np.clip(mvv[s] / 0.04, 0, 1)[:, None]
    col[s, :3] = (1 - f) * np.array([0.6, 0.75, 0.95]) + f * np.array([0.05, 0.15, 0.7])
    col[sdv < cl * 0.999, :3] = (1, 0.45, 0); col[sdv < 0, :3] = (1, 0, 0)
    at = me.color_attributes.new("heat", "FLOAT_COLOR", "POINT"); at.data.foreach_set("color", col.astype(np.float32).ravel())
    me.color_attributes.active_color = at
    for o in bodies:
        ca = o.data.color_attributes.new("heat", "FLOAT_COLOR", "POINT")
        ca.data.foreach_set("color", np.tile([0.25, 0.25, 0.3, 1.0], len(o.data.vertices)).astype(np.float32))
        o.data.color_attributes.active_color = ca
    sc = bpy.context.scene; sc.render.engine = "BLENDER_WORKBENCH"; sc.render.resolution_x = sc.render.resolution_y = 1000
    shd = sc.display.shading; shd.light = "STUDIO"; shd.color_type = "VERTEX"; shd.show_cavity = False
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.lens = 70; cam.data.clip_start = 0.001
    blo, bhi = FR["body_lo"], FR["body_hi"]; BH = bhi[2] - blo[2]
    for name, az, el, c, rr in hs["views"]:
        a = math.radians(az); d = mathutils.Vector((math.sin(a), -math.cos(a), el))
        if c is None:
            ctr = mathutils.Vector(FR["ctr"]); R = FR["R"]
        else:
            ctr = mathutils.Vector([blo[i] + c[i] * (bhi[i] - blo[i]) for i in range(3)]); R = rr * BH
        cam.location = ctr + d * R * 2.05; cam.rotation_euler = (ctr - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = "%s_%s.png" % (hs["out_prefix"], name); bpy.ops.render.render(write_still=True)
print("PUSH_DONE")
