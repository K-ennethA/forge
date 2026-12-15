# vampwarrior v8: the costume map on the hm08 TEMPLATE (base.obj, f-frame decimetres: z up, front -y; crotch ~-0.5,
# waist ~2.7, nipple 3.8, shoulder ~5.2, neck cut 5.65, knee ~-3.9, ankle ~-7.2). Because every vertex keeps its hm08
# identity, the map is the same on every fit / rebuild (no re-segmentation per build).
#   skin regions (painted on the skin mesh): face, skin (exposed: thighs + upper neck), suit (bodysuit / leotard /
#   sleeves / high neck), glove (hands)
#   armour coverage (separate shells built over the skin): bodice_chest, bodice_corset, belt, gauntlet, boot, pauldron
import numpy as np

NAMES = ["face", "skin", "suit", "glove", "boot", "gauntlet", "bodice_chest", "bodice_corset", "pauldron"]
CODE = {n: i for i, n in enumerate(NAMES)}
SHO = np.array([1.40, 5.20]); WRI = np.array([4.20, 2.40])           # template arm axis (|x|, z), A-pose


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def arm_s(T):
    d = WRI - SHO; L = np.linalg.norm(d); d = d / L
    q = np.stack([np.abs(T[:, 0]), T[:, 2]], 1) - SHO
    s = (q @ d) / L
    perp = q[:, 0] * (-d[1]) + q[:, 1] * d[0]          # + = above the arm axis (toward the head)
    return s, perp


def leotard_cut_z(T):
    """the high-cut leg line: z above which the thigh / hip is leotard (suit)."""
    ax = np.abs(T[:, 0])
    front = smoothstep(0.4, -0.6, T[:, 1])               # 1 at the front of the thigh, 0 at the back
    zf = np.clip(-0.55 + 1.30 * (ax - 0.25), -0.55, 1.75)   # front: crotch -> up to the hip bone (very high cut)
    zb = np.clip(-0.45 + 0.35 * (ax - 0.25), -0.45, 0.30)   # back: under the buttock
    return front * zf + (1 - front) * zb


def boot_top_z(T):
    """the thigh-high boot top: pointed up at the front of the thigh (the sheet's V), lower at the sides / back."""
    cx = 1.05 * np.sign(T[:, 0])                         # thigh centre (template |x| ~1.05 at z -1.5)
    ang = np.arctan2(T[:, 0] - cx, -(T[:, 1] + 0.1))     # 0 = straight to the front of the thigh
    return -1.85 + 0.42 * np.exp(-(ang / 0.55) ** 2)


def regions(T, domn):
    n = len(T)
    R = np.full(n, CODE["suit"], np.int64)
    domn = np.asarray(domn)
    is_hand = np.array([d.startswith(("hand", "index", "middle", "ring", "pinky", "thumb")) for d in domn])
    is_arm = np.array([d.startswith(("upperarm", "lowerarm", "clavicle")) for d in domn]) | is_hand
    is_leg = np.array([d.startswith(("thigh", "calf", "foot", "ball")) for d in domn])
    z = T[:, 2]
    # face / head: the hybrid head above the high neck
    neck_top = 6.10 + 0.25 * smoothstep(-0.2, 0.3, T[:, 1])          # higher at the back of the neck
    R[(z > neck_top) & ~is_arm] = CODE["face"]
    # legs: exposed thigh between the leotard line and the boot top; boot below
    leg_zone = (is_leg | (domn == "pelvis")) & (z < 1.8)
    bt = boot_top_z(T)
    R[leg_zone & (z < leotard_cut_z(T)) & (z >= bt)] = CODE["skin"]
    R[(is_leg | (domn == "pelvis")) & (z < bt) & (np.abs(T[:, 0]) > 0.05)] = CODE["boot"]
    # arms: glove on the hand, gauntlet over the lower forearm, pauldron on the shoulder top
    s, perp = arm_s(T)
    R[is_hand] = CODE["glove"]
    R[is_arm & ~is_hand & (s > 0.60)] = CODE["gauntlet"]
    R[(is_arm & ~is_hand) & (s < 0.26) & (perp > -0.15) & (s > -0.12)] = CODE["pauldron"]
    # torso armour: bust plates + corset (front + sides of the ribcage / waist)
    tor = ~is_arm & ~is_leg & (z > 1.2) & (z < 5.5)
    # one continuous bodice (v8 build 2): from the belt up to the neckline at the front (under the gem), the armpits
    # at the sides, lower at the back (the cape covers it)
    front = smoothstep(0.2, -0.9, T[:, 1]); centre = np.exp(-(T[:, 0] / 0.9) ** 2)
    top = 3.45 + 0.75 * front + 0.55 * front * centre
    R[tor & (z >= 3.15) & (z < top)] = CODE["bodice_chest"]
    R[tor & (z >= 1.95) & (z < 3.15)] = CODE["bodice_corset"]       # above the belt (they abut, no overlap)
    return R


def clearance(R, CF):
    th = CF["thick"]
    c = np.full(len(R), CF["fit_clear_covered"] * 0.0)       # suit / skin / glove: the skin IS the surface
    c[R == CODE["boot"]] = th["boot"]
    c[R == CODE["gauntlet"]] = th["gauntlet"]
    c[R == CODE["bodice_chest"]] = th["bodice"]
    c[R == CODE["bodice_corset"]] = th["bodice"]
    c[R == CODE["pauldron"]] = th["pauldron"]
    return c
