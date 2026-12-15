"""vampwarrior_v10b_patch.py -- <spec.json> (venv python) : the v10b body inside an assembled glb (binary patch, nothing else touched).
vw_body: v10's head join had pulled the body's neck band out to the old (flared) head ring and set custom normals there; v10b's head now
meets the body's own neck instead, so the band vertices go back to the body the join started from (clean/body_clean.glb for the master,
final/body_t12000.glb for Conquest) as v10's join pipeline exports it WITHOUT its band edits (vampwarrior_v10b_bodyref.py): positions =
the clean body's, normals = what v10 has around the band (continuous shading at the band edge). Matching: same UV (exact float32),
nearest position, then nearest normal.
Only vertices inside the neck box (z in [zh - box_below H, zh + box_above H], radius < box_r x 0.03 H about the ring centre) may change;
outside it every vertex must already equal the clean one (counted, must be 0).
The restored vertices within spec.seam_h H below the ring blend their normal to the smooth geometric normal at the ring (matching the
head's lowest band, vampwarrior_v10b_headblend.py nblend_target "smooth").
The body base colour image is replaced by the v10b skin recolour (vampwarrior_v10b_skin.py).
spec: {"in_glb", "out_glb", "clean_body", "skin_png", "tables": headblend npz (ctr, zh, H), "box_below": 0.045, "box_above": 0.012, "box_r": 2.0,
       "report"}"""
import sys, os, json, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vampwarrior_v10b_glb import Glb, to_blender, smooth_normals
SP = json.load(open(sys.argv[1])); REP = {}
tb = np.load(SP["tables"]); ctr = tb["ctr"]; zh = float(tb["zh"]); H = float(tb["H"])
g = Glb(SP["in_glb"]); pr = g.prim("vw_body"); A = pr["attributes"]
P = g.acc(A["POSITION"]); N = g.acc(A["NORMAL"]); U = g.acc(A["TEXCOORD_0"])
c = Glb(SP["clean_body"]); pc = c.prim(0); Pc = c.acc(pc["attributes"]["POSITION"]); Nc = c.acc(pc["attributes"]["NORMAL"]); Uc = c.acc(pc["attributes"]["TEXCOORD_0"])
REP["verts"] = int(len(P)); REP["clean_verts"] = int(len(Pc))
idx = {}
for i, u in enumerate(Uc):
    idx.setdefault(u.tobytes(), []).append(i)
match = np.full(len(P), -1)
for i, u in enumerate(U):
    cand = idx.get(u.tobytes())
    if cand:
        cand = np.array(cand); dd = np.linalg.norm(Pc[cand] - P[i], axis=1); cc = cand[dd <= dd.min() + 1e-9]
        match[i] = cc[np.argmax(Nc[cc] @ N[i])]
REP["unmatched"] = int((match < 0).sum())
Pb = to_blender(P); r = np.linalg.norm(Pb[:, :2] - ctr, axis=1)
inbox = (Pb[:, 2] >= zh - SP.get("box_below", 0.045) * H) & (Pb[:, 2] <= zh + SP.get("box_above", 0.012) * H) & (r < SP.get("box_r", 2.0) * 0.03 * H)
ok = match >= 0
dpos = np.zeros(len(P), bool); dnrm = np.zeros(len(P), bool)
dpos[ok] = (P[ok] != Pc[match[ok]]).any(1); dnrm[ok] = np.abs(N[ok] - Nc[match[ok]]).max(1) > 1e-6
REP["differ_pos_in_box"] = int((dpos & inbox).sum()); REP["differ_nrm_in_box"] = int((dnrm & inbox).sum())
REP["differ_pos_outside_box"] = int((dpos & ~inbox).sum()); REP["differ_nrm_outside_box"] = int((dnrm & ~inbox).sum())
REP["unmatched_outside_box"] = int((~ok & ~inbox).sum())
fix = ok & inbox & (dpos | dnrm)
mv = np.linalg.norm(P[fix] - Pc[match[fix]], axis=1)
REP["restored_verts"] = int(fix.sum()); REP["restored_move_max_over_H"] = float(mv.max() / H) if len(mv) else 0.0
Pn = P.copy(); Nn = N.copy(); Pn[fix] = Pc[match[fix]]; Nn[fix] = Nc[match[fix]]
# seam rows: the restored vertices within seam_h H below the ring blend from the shipped (v10-style) normal to the smooth geometric
# normal of the restored body at the ring (the head's lowest band blends to the same smooth normal: no shading line at the seam)
seam_h = SP.get("seam_h", 0.006)
if seam_h > 0:
    Sm = smooth_normals(Pn, g.acc(pr["indices"]).astype(np.int64).reshape(-1, 3))
    dep = np.clip((zh - to_blender(Pn)[:, 2]) / (seam_h * H), 0, 1); ws = 1 - dep * dep * (3 - 2 * dep)
    sel = fix & (ws > 0)
    v = (1 - ws[sel, None]) * Nn[sel] + ws[sel, None] * Sm[sel]; Nn[sel] = v / np.linalg.norm(v, axis=1, keepdims=True)
    REP["seam_normals_blended"] = int(sel.sum())
g.set_acc(A["POSITION"], Pn); g.set_acc(A["NORMAL"], Nn)
mat = pr["material"]; ii = g.image_index_of_material(mat)
REP["body_image_replaced"] = g.json["images"][ii].get("name")
g.set_image_bytes(ii, open(SP["skin_png"], "rb").read(), name="vampwarrior_body_basecolor_v10b")
g.save(SP["out_glb"])
# post-check: every vw_body vertex now equals its clean match (positions), outside the box untouched
g2 = Glb(SP["out_glb"]); P2 = g2.acc(g2.prim("vw_body")["attributes"]["POSITION"])
REP["post_differ_from_clean_pos"] = int((P2[ok] != Pc[match[ok]]).any(1).sum())
REP["post_outside_box_changed_vs_in"] = int((P2[~inbox] != P[~inbox]).any(1).sum())
g0 = Glb(SP["in_glb"])
for m in ("vw_head", "vw_cape"):
    a0 = g0.prim(m)["attributes"]; a2 = g2.prim(m)["attributes"]
    REP[m + "_identical_to_input"] = bool(all(np.array_equal(g2.acc(a2[k]), g0.acc(a0[k])) for k in ("POSITION", "NORMAL", "TEXCOORD_0")) and
                                          np.array_equal(g2.acc(g2.prim(m)["indices"]), g0.acc(g0.prim(m)["indices"])))
json.dump(REP, open(SP["report"], "w"), indent=1); print("PATCH", json.dumps(REP))
