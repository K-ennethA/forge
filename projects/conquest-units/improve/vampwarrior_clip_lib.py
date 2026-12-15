"""vampwarrior_clip_lib.py : mocap -> rig_v1b clip helpers (numpy only at import; the bpy helpers import bpy lazily).

BVH: read_bvh() + fk() (vectorised forward kinematics, end sites kept as '<parent>_end' joints).
Retarget (retarget()): WORLD-SPACE, REST-ALIGNED rotation transfer, independent of either skeleton's bone rolls:
  every mapped target bone gets   R_world(t) = Rs(t) . A_b . Rrest_b
  with Rs(t) the source joint's global rotation (the BVH rest pose = identity) expressed in the target frame (Blender
  z-up, facing -Y, her left = +X), A_b the minimal rotation taking the target rest bone direction onto the source rest
  bone direction (A-pose -> the source T-pose), Rrest_b the target rest frame. So each target bone points exactly along
  the source bone, and its twist follows the source joint (no roll mismatch can splay a limb). Translation: the source
  hips scaled by the leg-length ratio.
Target FK / local keys: tgt_fk() + to_local() (pose-bone quaternions; pelvis location), leg IK (ik_leg()),
chain sim (ChainSim: verlet + capsule collisions + shape memory), loop seam blend (seam_blend()).
"""
import math, json
import numpy as np

# ------------------------------------------------------------------------------------------------------------ BVH
def read_bvh(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        toks = f.read().split()
    i = 0
    names, parent, offset, chans = [], [], [], []
    stack = []
    pending = None
    while i < len(toks):
        t = toks[i]
        if t in ("ROOT", "JOINT"):
            names.append(toks[i + 1]); parent.append(stack[-1] if stack else -1); offset.append(None); chans.append([])
            pending = len(names) - 1; i += 2
        elif t == "End":
            par = stack[-1]
            names.append(names[par] + "_end"); parent.append(par); offset.append(None); chans.append([])
            pending = len(names) - 1; i += 2
        elif t == "{":
            stack.append(pending); i += 1
        elif t == "}":
            stack.pop(); i += 1
        elif t == "OFFSET":
            offset[stack[-1]] = np.array([float(x) for x in toks[i + 1:i + 4]]); i += 4
        elif t == "CHANNELS":
            n = int(toks[i + 1]); chans[stack[-1]] = toks[i + 2:i + 2 + n]; i += 2 + n
        elif t == "MOTION":
            i += 1; break
        else:
            i += 1
    nf = int(toks[i + 1]); dt = float(toks[i + 4]); i += 5
    nch = sum(len(c) for c in chans)
    fr = np.array(toks[i:i + nf * nch], float).reshape(nf, nch)
    start, k = [], 0
    for c in chans:
        start.append(k); k += len(c)
    return {"names": names, "parent": np.array(parent), "offset": np.array(offset), "chans": chans, "start": start,
            "frames": fr, "dt": dt, "fps": 1.0 / dt, "idx": {n: j for j, n in enumerate(names)}, "path": path}


def _axis_mat(ax, a):
    c, s = np.cos(a), np.sin(a)
    o, z = np.ones_like(a), np.zeros_like(a)
    if ax == "X":
        m = [[o, z, z], [z, c, -s], [z, s, c]]
    elif ax == "Y":
        m = [[c, z, s], [z, o, z], [-s, z, c]]
    else:
        m = [[c, -s, z], [s, c, z], [z, z, o]]
    return np.moveaxis(np.array(m), [0, 1], [-2, -1])


def fk(b, fidx=None, rest=False):
    """-> P (F, J, 3) joint positions, G (F, J, 3, 3) global rotations, in the BVH's own frame / units."""
    fr = b["frames"] if fidx is None else b["frames"][fidx]
    F = 1 if rest else len(fr)
    J = len(b["names"])
    P = np.zeros((F, J, 3)); G = np.zeros((F, J, 3, 3))
    for j in range(J):
        R = np.broadcast_to(np.eye(3), (F, 3, 3)).copy()
        pos = np.zeros((F, 3))
        if not rest:
            for k, ch in enumerate(b["chans"][j]):
                col = fr[:, b["start"][j] + k]
                if ch.endswith("rotation"):
                    R = R @ _axis_mat(ch[0], np.radians(col))
                elif ch.endswith("position"):
                    pos[:, "XYZ".index(ch[0])] = col
        p = b["parent"][j]
        if p < 0:
            P[:, j] = pos + b["offset"][j]; G[:, j] = R
        else:
            P[:, j] = P[:, p] + np.einsum("fij,j->fi", G[:, p], b["offset"][j]); G[:, j] = G[:, p] @ R
    return P, G


# ------------------------------------------------------------------------------------------------------- mapping
# target bone: (source joint whose GLOBAL rotation drives it, source joint the bone points to)
MAP_CMU = {"pelvis": ("Hips", None), "spine_01": ("LowerBack", "Spine"), "spine_02": ("Spine", "Spine1"),
           "spine_03": ("Spine1", "Neck"), "neck_01": ("Neck", "Neck1"), "head": ("Head", "Head_end")}
MAP_100 = {"pelvis": ("Hips", None), "spine_01": ("Chest", "Chest2"), "spine_02": ("Chest2", "Chest3"),
           "spine_03": ("Chest4", "Neck"), "neck_01": ("Neck", "Head"), "head": ("Head", "Head_end")}
for S, s in (("Left", "_l"), ("Right", "_r")):
    MAP_CMU.update({"clavicle" + s: (S + "Shoulder", S + "Arm"), "upperarm" + s: (S + "Arm", S + "ForeArm"),
                    "lowerarm" + s: (S + "ForeArm", S + "Hand"), "hand" + s: (S + "Hand", S + "HandIndex1"),
                    "thigh" + s: (S + "UpLeg", S + "Leg"), "calf" + s: (S + "Leg", S + "Foot"),
                    "foot" + s: (S + "Foot", S + "ToeBase"), "ball" + s: (S + "ToeBase", S + "ToeBase_end")})
    MAP_100.update({"clavicle" + s: (S + "Collar", S + "Shoulder"), "upperarm" + s: (S + "Shoulder", S + "Elbow"),
                    "lowerarm" + s: (S + "Elbow", S + "Wrist"), "hand" + s: (S + "Wrist", S + "Wrist_end"),
                    "thigh" + s: (S + "Hip", S + "Knee"), "calf" + s: (S + "Knee", S + "Ankle"),
                    "foot" + s: (S + "Ankle", S + "Toe"), "ball" + s: (S + "Toe", S + "Toe_end")})
LEG_J = {"cmu": ("LeftUpLeg", "LeftLeg", "LeftFoot"), "100style": ("LeftHip", "LeftKnee", "LeftAnkle")}
HIP_LR = {"cmu": ("LeftUpLeg", "RightUpLeg"), "100style": ("LeftHip", "RightHip")}
HEADJ = {"cmu": "Head", "100style": "Head"}


def unit(v):
    v = np.asarray(v, float); n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-12)


def rot_between(a, b):
    """minimal rotation matrix taking unit a onto unit b (vectorised over leading dims)"""
    a = unit(a); b = unit(b)
    v = np.cross(a, b); c = np.sum(a * b, -1)
    s = np.linalg.norm(v, axis=-1)
    if np.ndim(a) == 1:
        if s < 1e-9:
            if c > 0:
                return np.eye(3)
            p = np.cross(a, [1, 0, 0]) if abs(a[0]) < 0.9 else np.cross(a, [0, 1, 0])
            return axis_angle(unit(p), math.pi)
        return axis_angle(v / s, math.atan2(s, c))
    out = np.empty(a.shape[:-1] + (3, 3))
    for i in np.ndindex(a.shape[:-1]):
        out[i] = rot_between(a[i], b[i])
    return out


def axis_angle(ax, ang):
    ax = unit(ax); x, y, z = ax
    c, s = math.cos(ang), math.sin(ang); C = 1 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                     [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                     [z * x * C - y * s, z * y * C + x * s, c + z * z * C]])


def yaw_mat(deg):
    return axis_angle([0, 0, 1], math.radians(deg))


# --------------------------------------------------------------------------------------------- target rest data
def rest_from_blender(rig):
    """{bone: {parent, head, tail, M (4x4 armature-space rest), len}} + order (parents first)"""
    out = {}
    for b in rig.data.bones:
        out[b.name] = {"parent": b.parent.name if b.parent else None, "head": np.array(b.head_local),
                       "tail": np.array(b.tail_local), "M": np.array(b.matrix_local), "len": b.length}
    order = []
    def add(n):
        if n in order:
            return
        p = out[n]["parent"]
        if p:
            add(p)
        order.append(n)
    for n in out:
        add(n)
    return out, order


# ---------------------------------------------------------------------------------------------------- retarget
HEEL_REST_FEET = False          # clips_v1 w6+: True (set by the caller)
PELVIS_FROM_HIP_CENTRE = False  # clips_v1 w6+: True
WORLD_UP_AXIS = False           # clips_v1 run: True


def retarget(b, kind, rest, fidx=None):
    """-> {'Rw': {bone: (F,3,3)}, 'hips': (F,3), 'P': (F,J,3) scaled source joints (target frame), 'scale', 'C'}"""
    M = MAP_CMU if kind == "cmu" else MAP_100
    P0, _ = fk(b, rest=True); P0 = P0[0]
    ix = b["idx"]
    hl, hr = HIP_LR[kind]
    up = unit(P0[ix[HEADJ[kind]]] - P0[ix["Hips"]])
    if WORLD_UP_AXIS:
        # the BVH's own world up axis (the capture floor is level in it); the rest-pose hips -> head line leans ~2 deg
        # on CMU, which tilted the floor along a 3.5 m run stride by ~12 cm (one foot never reached the ground)
        k = int(np.argmax(np.abs(up))); e = np.zeros(3); e[k] = np.sign(up[k]); up = e
    lat = P0[ix[hl]] - P0[ix[hr]]; lat = unit(lat - up * (lat @ up))
    back = np.cross(up, lat)
    C = np.stack([lat, back, up])                          # source -> target frame
    a, k_, f_ = LEG_J[kind]
    Ls = np.linalg.norm(P0[ix[k_]] - P0[ix[a]]) + np.linalg.norm(P0[ix[f_]] - P0[ix[k_]])
    Lt = rest["thigh_l"]["len"] + rest["calf_l"]["len"]
    s = Lt / Ls
    P, G = fk(b, fidx)
    Pt = np.einsum("ij,fkj->fki", C, P) * s
    Gt = np.einsum("ij,fkjl,ml->fkim", C, G, C)            # C G C^T
    Rw, A = {}, {}
    for bone in rest_order_mapped(rest, M):
        j, ch = M[bone]
        Rr = rest[bone]["M"][:3, :3]
        dt_ = Rr[:, 1]
        Ab = None
        if ch is not None:
            ds = C @ (P0[ix[ch]] - P0[ix[j]])
            if np.linalg.norm(ds) > 1e-6:
                Ab = rot_between(dt_, unit(ds))
        if Ab is None:
            par = rest[bone]["parent"]
            Ab = A.get(par, np.eye(3))
        if HEEL_REST_FEET and bone.startswith(("foot", "ball")):
            # her boots are heeled (rest foot pitched ~37 deg toe-down): the source's standing foot maps onto HER
            # standing foot, so heel strike / roll / push-off are deltas from her rest, not a flattened boot
            Ab = np.eye(3)
        A[bone] = Ab
        Rw[bone] = Gt[:, ix[j]] @ (Ab @ Rr)
    hips = Pt[:, ix["Hips"]].copy()
    if PELVIS_FROM_HIP_CENTRE:
        # her pelvis bone head sits 0.15 m below her hip sockets; the source root is at its hip-joint height. Place the
        # pelvis so HER hip-socket centre lands on the source hip-joint centre (scaled), carried by the pelvis rotation
        hc_src = 0.5 * (Pt[:, ix[hl]] + Pt[:, ix[hr]])
        hc_rest = 0.5 * (rest["thigh_l"]["head"] + rest["thigh_r"]["head"]) - rest["pelvis"]["head"]
        Rd = np.einsum("fij,jk->fik", Rw["pelvis"], rest["pelvis"]["M"][:3, :3].T)
        hips = hc_src - np.einsum("fij,j->fi", Rd, hc_rest)
    return {"Rw": Rw, "hips": hips, "P": Pt, "scale": s, "C": C, "names": b["names"],
            "parent": b["parent"], "fps": b["fps"]}


def rest_order_mapped(rest, M):
    order = []
    def add(n):
        if n in order:
            return
        p = rest[n]["parent"]
        if p in M:
            add(p)
        order.append(n)
    for n in M:
        add(n)
    return order


def apply_yaw(rt, R3):
    rt["Rw"] = {k: np.einsum("ij,fjk->fik", R3, v) for k, v in rt["Rw"].items()}
    rt["hips"] = rt["hips"] @ R3.T
    rt["P"] = np.einsum("ij,fkj->fki", R3, rt["P"])


# ------------------------------------------------------------------------------------------------- target FK
def tgt_fk(rest, order, Rw, pelvis_head):
    """Rw: {bone: (F,3,3)} armature-space orientations for driven bones (others inherit their parent's delta);
    pelvis_head (F,3). -> {bone: (F,4,4)} posed armature-space matrices."""
    F = len(pelvis_head)
    Mp = {}
    for n in order:
        r = rest[n]; p = r["parent"]
        if p is None:
            Mp[n] = np.broadcast_to(r["M"], (F, 4, 4)).copy(); continue
        Mparent = Mp[p]
        loc = np.linalg.inv(rest[p]["M"]) @ r["M"]          # rest local
        Mdef = Mparent @ loc                                 # rigid follow
        M = Mdef.copy()
        if n in Rw:
            M[:, :3, :3] = Rw[n]
        if n == "pelvis":
            M[:, :3, 3] = pelvis_head
        Mp[n] = M
    return Mp


def to_local(rest, order, Mp):
    """posed armature-space matrices -> pose-bone (quaternion wxyz (F,4), location (F,3)) per bone"""
    out = {}
    for n in order:
        r = rest[n]; p = r["parent"]
        if p is None:
            continue
        loc_rest = np.linalg.inv(rest[p]["M"]) @ r["M"]
        loc_pose = np.linalg.inv(Mp[p]) @ Mp[n]
        basis = np.linalg.inv(loc_rest) @ loc_pose
        out[n] = (mat2quat(basis[:, :3, :3]), basis[:, :3, 3].copy())
    return out


def mat2quat(R):
    R = np.asarray(R); F = R.shape[0]
    q = np.zeros((F, 4))
    for i in range(F):
        m = R[i]
        # orthonormalise (numerical)
        u, _, vt = np.linalg.svd(m); m = u @ vt
        tr = m[0, 0] + m[1, 1] + m[2, 2]
        if tr > 0:
            S = math.sqrt(tr + 1.0) * 2
            q[i] = [0.25 * S, (m[2, 1] - m[1, 2]) / S, (m[0, 2] - m[2, 0]) / S, (m[1, 0] - m[0, 1]) / S]
        elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
            S = math.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
            q[i] = [(m[2, 1] - m[1, 2]) / S, 0.25 * S, (m[0, 1] + m[1, 0]) / S, (m[0, 2] + m[2, 0]) / S]
        elif m[1, 1] > m[2, 2]:
            S = math.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
            q[i] = [(m[0, 2] - m[2, 0]) / S, (m[0, 1] + m[1, 0]) / S, 0.25 * S, (m[1, 2] + m[2, 1]) / S]
        else:
            S = math.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
            q[i] = [(m[1, 0] - m[0, 1]) / S, (m[0, 2] + m[2, 0]) / S, (m[1, 2] + m[2, 1]) / S, 0.25 * S]
    # hemisphere continuity
    for i in range(1, F):
        if q[i] @ q[i - 1] < 0:
            q[i] = -q[i]
    return q


def quat2mat(q):
    q = unit(q); w, x, y, z = q[..., 0], q[..., 1], q[..., 2], q[..., 3]
    return np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1),
                     np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
                     np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1)], -2)


def slerp(q0, q1, t):
    q0 = unit(q0); q1 = unit(q1)
    d = np.sum(q0 * q1, -1, keepdims=True)
    q1 = np.where(d < 0, -q1, q1); d = np.abs(d)
    t = np.asarray(t, float)
    if t.ndim < q0.ndim:
        t = t[..., None]
    th = np.arccos(np.clip(d, -1, 1)); s = np.sin(th)
    w0 = np.where(s > 1e-6, np.sin((1 - t) * th) / np.maximum(s, 1e-9), 1 - t)
    w1 = np.where(s > 1e-6, np.sin(t * th) / np.maximum(s, 1e-9), t)
    return unit(w0 * q0 + w1 * q1)


def qmul(a, b):
    w1, x1, y1, z1 = np.moveaxis(a, -1, 0); w2, x2, y2, z2 = np.moveaxis(b, -1, 0)
    return np.stack([w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
                     w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2], -1)


def qinv(q):
    return q * np.array([1, -1, -1, -1])


# ------------------------------------------------------------------------------------------------------ leg IK
SOFT_IK_START = 0.965   # w6+: 0.998 (0.965 kept every knee >= ~18 deg bent: "knees always bent")


def ik_leg(H, T, a, b, pole):
    """hip H, ankle target T (F,3), lengths a, b, pole points (F,3) (the knee should lie toward it) -> knee (F,3), ankle"""
    d = T - H; L = np.linalg.norm(d, axis=1, keepdims=True)
    # soft IK: approach full extension asymptotically (no knee snap when the target is at / past reach)
    Lmax = (a + b) * 0.9995; Ls = SOFT_IK_START * Lmax
    Lc = np.where(L > Ls, Lmax - (Lmax - Ls) * np.exp(-(L - Ls) / (Lmax - Ls)), L)
    u = d / np.maximum(L, 1e-9)
    pv = pole - H; pv = pv - u * np.sum(pv * u, 1, keepdims=True); pv = unit(pv)
    ca = (a * a + Lc * Lc - b * b) / (2 * a * Lc)
    ang = np.arccos(np.clip(ca, -1, 1))
    K = H + a * (u * np.cos(ang) + pv * np.sin(ang))
    return K, H + u * Lc


# ------------------------------------------------------------------------------------------------------- loops
def seam_blend(X, closed_extra):
    """X (N, ...) one cycle (frame N == frame 0 is NOT included); closed_extra = the value the cycle should reach at
    frame N (the next cycle's frame 0). Spreads the residual linearly so X[N] == X[0]."""
    N = len(X)
    res = closed_extra - X[0]          # what frame N would be minus frame 0
    w = (np.arange(N) / N).reshape((N,) + (1,) * (X.ndim - 1))
    return X - w * res


# -------------------------------------------------------------------------------------------------- chain sim
def seg_closest(P, A, B):
    """P (n,3), segment A-B (3,) -> closest points (n,3), distances (n,)"""
    d = B - A; t = np.clip((P - A) @ d / max(float(d @ d), 1e-12), 0, 1)
    C = A + np.outer(t, d)
    return C, np.linalg.norm(P - C, axis=1)


class ChainSim:
    """Verlet sim of several chains of points (root point driven by its anchor bone). Distance constraints along the
    chains, optional sheet constraints between neighbour columns (min / max of the rest spacing), a shape-memory pull
    toward the rest shape carried rigidly by the anchor (strong at the top, weak at the tips), gravity, drag against
    still air (the character travels at v_world), capsule collisions (joints + mid points + between-column samples)."""

    def __init__(self, rest_pts, sheet=False, mem=(0.25, 0.04), damping=0.06, grav=9.81, caps_rest=None, rfloor=0.75):
        self.R = [np.array(p, float) for p in rest_pts]           # list of (n_i, 3) rest points
        self.L = [np.linalg.norm(np.diff(p, axis=0), axis=1) for p in self.R]
        self.sheet = sheet
        self.mem = mem; self.damp = damping; self.g = grav
        self.X = [p.copy() for p in self.R]; self.Xp = [p.copy() for p in self.R]
        self.rfloor = rfloor
        # per chain, per capsule: the rest clearance of every point / bone mid / sheet sample (a point that sits closer
        # than the capsule radius at rest may stay that close, down to rfloor * r)
        self.rc = None
        if caps_rest is not None:
            self.rc = []
            for c, P in enumerate(self.R):
                M = 0.5 * (P[1:] + P[:-1])
                row = []
                for (A, B, r) in caps_rest:
                    row.append((seg_closest(P, A, B)[1], seg_closest(M, A, B)[1]))
                self.rc.append(row)
            if sheet:
                n = min(len(p) for p in self.R)
                self.rcs = []
                for c in range(len(self.R) - 1):
                    row = []
                    for (A, B, r) in caps_rest:
                        row.append([seg_closest(self.R[c][1:n] * (1 - u) + self.R[c + 1][1:n] * u, A, B)[1]
                                    for u in (0.25, 0.5, 0.75)])
                    self.rcs.append(row)
        if sheet:
            n = min(len(p) for p in self.R)
            self.W = [np.linalg.norm(self.R[c + 1][:n] - self.R[c][:n], axis=1) for c in range(len(self.R) - 1)]

    def _reff(self, r, rc):
        return np.maximum(np.minimum(r, rc), self.rfloor * r)

    def reset(self, anchors):
        for c, (Rm, t) in enumerate(anchors):
            P = self.R[c] @ Rm.T + t
            self.X[c] = P.copy(); self.Xp[c] = P.copy()

    def step(self, anchors, caps, dt, iters=6, travel=np.zeros(3)):
        """anchors: per chain (R (3,3), t (3,)) = the rigid transform of the anchor bone from rest; caps: list of
        (A, B, r) world capsules. travel: world displacement of the character this step (air drag reference)."""
        g = np.array([0, 0, -self.g])
        for c in range(len(self.X)):
            X, Xp = self.X[c], self.Xp[c]
            v = X - Xp
            Xn = X + v * (1 - self.damp) - travel * self.damp + g * dt * dt
            Rm, t = anchors[c]
            tgt = self.R[c] @ Rm.T + t
            n = len(X)
            m = np.interp(np.arange(n), [0, n - 1], self.mem)[:, None]
            Xn = Xn + (tgt - Xn) * m
            Xn[0] = tgt[0]
            self.Xp[c] = X; self.X[c] = Xn
        for _ in range(iters):
            for c in range(len(self.X)):
                X = self.X[c]
                for k in range(1, len(X)):
                    d = X[k] - X[k - 1]; l = np.linalg.norm(d)
                    X[k] = X[k - 1] + d / max(l, 1e-9) * self.L[c][k - 1]
            if self.sheet:
                n = min(len(p) for p in self.R)
                for c in range(len(self.X) - 1):
                    A, B = self.X[c], self.X[c + 1]
                    d = B[1:n] - A[1:n]; l = np.linalg.norm(d, axis=1)
                    w = self.W[c][1:n]
                    tgt_l = np.clip(l, 0.55 * w, 1.04 * w)
                    corr = (d / np.maximum(l, 1e-9)[:, None]) * ((l - tgt_l) * 0.5)[:, None]
                    A[1:n] += corr; B[1:n] -= corr
            self.collide(caps)
        for c in range(len(self.X)):           # re-apply exact lengths last
            X = self.X[c]
            for k in range(1, len(X)):
                d = X[k] - X[k - 1]; l = np.linalg.norm(d)
                X[k] = X[k - 1] + d / max(l, 1e-9) * self.L[c][k - 1]

    def collide(self, caps):
        for c in range(len(self.X)):
            X = self.X[c]
            for k, (A, B, r) in enumerate(caps):
                rp = self._reff(r, self.rc[c][k][0][1:]) if self.rc is not None else np.full(len(X) - 1, r)
                Cp, d = seg_closest(X[1:], A, B)
                m = d < rp
                if m.any():
                    nrm = (X[1:][m] - Cp[m]) / np.maximum(d[m], 1e-9)[:, None]
                    X[1:][m] = Cp[m] + nrm * rp[m][:, None]
                rm = self._reff(r, self.rc[c][k][1]) if self.rc is not None else np.full(len(X) - 1, r)
                M = 0.5 * (X[1:] + X[:-1])
                Cp, d = seg_closest(M, A, B)
                m = d < rm
                if m.any():
                    nrm = (M[m] - Cp[m]) / np.maximum(d[m], 1e-9)[:, None]
                    push = nrm * (rm[m] - d[m])[:, None]
                    idx = np.where(m)[0] + 1
                    X[idx] += push * 1.6
            if self.sheet and c + 1 < len(self.X):
                n = min(len(p) for p in self.R)
                A_, B_ = self.X[c], self.X[c + 1]
                for ui, u in enumerate((0.25, 0.5, 0.75)):
                    S = A_[1:n] * (1 - u) + B_[1:n] * u
                    for k, (A, B, r) in enumerate(caps):
                        rs = self._reff(r, self.rcs[c][k][ui]) if self.rc is not None else np.full(n - 1, r)
                        Cp, d = seg_closest(S, A, B)
                        m = d < rs
                        if m.any():
                            nrm = (S[m] - Cp[m]) / np.maximum(d[m], 1e-9)[:, None]
                            push = nrm * (rs[m] - d[m])[:, None]
                            idx = np.where(m)[0] + 1
                            A_[idx] += push * (1 - u) * 1.5; B_[idx] += push * u * 1.5


def chain_rots(rest, chain, pts, Ranchor, propagate=False):
    """chain bone names (root first), solved points (n+1, 3) per frame (F, n+1, 3), anchor rotation delta (F,3,3) ->
    {bone: (F,3,3)} armature-space orientations (minimal swing from the anchor-carried rest direction: twist follows the
    anchor)."""
    out = {}
    F = len(pts)
    for k, b in enumerate(chain):
        Rr = rest[b]["M"][:3, :3]
        d_new = unit(pts[:, k + 1] - pts[:, k])
        d0 = np.einsum("fij,j->fi", Ranchor, Rr[:, 1])
        if propagate:
            # frame-to-frame continuity (a chain hanging opposite to its anchor-carried rest direction flips its twist
            # under a minimal-rotation solve): frame 0 minimal from the carried rest, then each frame from the previous one
            R = np.empty((F, 3, 3))
            R[0] = rot_between(d0[0], d_new[0]) @ Ranchor[0] @ Rr
            for f in range(1, F):
                R[f] = rot_between(R[f - 1][:, 1], d_new[f]) @ R[f - 1]
            out[b] = R
            continue
        Rs = rot_between(d0, d_new)
        out[b] = Rs @ Ranchor @ Rr
    return out


def fk_local(rest, order, local, pelvis_loc=None):
    """local {bone: q (F,4)} (missing = identity), pelvis_loc (F,3) pose location of the pelvis -> {bone: (F,4,4)}"""
    F = len(next(iter(local.values())))
    Mp = {}
    for n in order:
        r = rest[n]; p = r["parent"]
        if p is None:
            Mp[n] = np.broadcast_to(r["M"], (F, 4, 4)).copy(); continue
        loc_rest = np.linalg.inv(rest[p]["M"]) @ r["M"]
        Bm = np.broadcast_to(np.eye(4), (F, 4, 4)).copy()
        if n in local:
            Bm[:, :3, :3] = quat2mat(local[n])
        if n == "pelvis" and pelvis_loc is not None:
            Bm[:, :3, 3] = pelvis_loc
        Mp[n] = Mp[p] @ loc_rest @ Bm
    return Mp


def twist_about_y(q):
    """swing-twist: the twist part of local quaternions q (F,4) about the bone's local Y"""
    t = np.stack([q[:, 0], np.zeros(len(q)), q[:, 2], np.zeros(len(q))], 1)
    return unit(t)


def qmean(q):
    q = q.copy()
    for i in range(1, len(q)):
        if q[i] @ q[0] < 0:
            q[i] = -q[i]
    return unit(q.mean(0))


def qangle(a, b):
    d = np.abs(np.sum(unit(a) * unit(b), -1))
    return np.degrees(2 * np.arccos(np.clip(d, -1, 1)))
