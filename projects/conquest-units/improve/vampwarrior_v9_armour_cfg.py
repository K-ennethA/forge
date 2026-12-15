# vampwarrior v9 ARMOUR PROOF: paths + the DESIGN of every authored proof plate (one variable vs v8: how the armour
# pieces are made). Starts from the LOCKED v8 build (v8_forms/vampwarrior_v8_forms.blend + work/body.npz); swaps only
# bodice + gem, gauntlet.R/L, boot.R/L + knee_plate.R/L. Frame = v8's (sheet units, z up, soles z 0, front -y, x 0
# mirror plane). Angles: theta in degrees round the region axis, 0 = front (forearm: 0 = the elbow point / back of the
# forearm), + toward +x (her left); her right side = negative theta. Heights are world z (torso, leg) or v = distance
# from the elbow along the forearm (v_e = the elbow joint).
# The outlines are traced from the sheet (front / side views: crops in v9_armour_proof/crops) and re-proportioned onto
# the locked v8 body by its own landmarks (gem 6.42, under-bust crease ~5.85, belt top 5.03-5.135, knee 2.49, ankle 0.38,
# crotch 4.26): the sheet's px rows do not map 1:1 (the v8 body is not the sheet's proportions; the body is locked).
import os, json, hashlib

HERE = os.path.dirname(os.path.abspath(__file__))
UNIT_DIR = os.path.normpath(os.path.join(HERE, ".."))
REF = os.path.join(UNIT_DIR, "design", "reference", "vampwarrior")
V8 = os.path.join(REF, "v8_forms")
V8_BLEND = os.path.join(V8, "vampwarrior_v8_forms.blend")
V8_BODY = os.path.join(V8, "work", "body.npz")
OUT = os.path.join(REF, "v9_armour_proof")
WORK = os.path.join(OUT, "work")
RENDERS = os.path.join(OUT, "renders")
SHEET = os.path.join(UNIT_DIR, "design", "reference", "vampwarrior-character-sheet.png")
PALETTE = os.path.join(UNIT_DIR, "palettes", "vampwarrior", "v8_forms.json")
REMOVE = ["bodice", "gem", "gauntlet.L", "gauntlet.R", "boot.L", "boot.R", "knee_plate.L", "knee_plate.R"]

DESIGN = {
    "stage": "v9_armour_proof",
    "method": "authored hard-surface plates: traced outline in a region (u, v) space -> conformed to max(skin + clear, "
              "plates below + gap) -> designed form (concave envelope = straight facets, convex rows, inflate-only "
              "smoothing) -> solid with thickness, chamfer bevel, wall, inner surface; ridges / tips as sharp edges",
    # ---------------------------------------------------------------- torso (horizontal slices round the torso axis)
    "torso": {"Rn": 0.45, "z_range": [4.85, 6.75],
              # lower corset band: belt top -> under the upper band (wraps the waist; a centre keel)
              "band_lower": {"clear": 0.006, "thick": 0.018, "belt_gap": 0.016, "overlap": 0.075,
                             "keel_h": 0.010, "keel_w": 9.0},
              # upper corset band: the sheet's chevron (V pointing down at the front) up under the bust plates; a
              # pointed tongue up between the cups (the sheet's pointed central transition)
              "band_upper": {"clear": 0.006, "gap": 0.005, "thick": 0.018,
                             "lo": [[-180, 5.63], [-90, 5.61], [-50, 5.57], [0, 5.45], [50, 5.57], [90, 5.61], [180, 5.63]],
                             "hi": [[-180, 5.84], [-100, 5.86], [-60, 5.86], [-14, 5.86], [-5, 5.90], [0, 5.93],
                                    [5, 5.90], [14, 5.86], [60, 5.86], [100, 5.86], [180, 5.84]]},
              # bust plate (her right; mirrored): rounded top following the bust, straight underside facet (concave
              # envelope), pointed bottom tip under the cup (silver tip), a crisp keel from the apex to the tip
              "bust": {"clear": 0.014, "gap": 0.008, "thick": 0.026,
                       "th": [-1.8, -62.0],
                       "hi": [[-62, 6.02], [-50, 6.17], [-36, 6.27], [-24, 6.30], [-13, 6.26], [-5, 6.17], [-1.8, 6.11]],
                       "lo": [[-62, 5.90], [-48, 5.86], [-36, 5.80], [-25, 5.69], [-15, 5.80], [-6, 5.86], [-1.8, 5.89]],
                       "tip_th": -25.0, "keel_h": 0.0, "keel_w": 12.0,
                       "trim_tip": [[-30.5, 5.80], [-25, 5.69], [-19.5, 5.80], [-25, 5.77]]},
              # sternum gem setting: a winged diamond (leaf tips up-outward along the neckline) with a faceted
              # pyramid top (4 creases) and a silver chamfer; the red gem on top
              "setting": {"gap": 0.006, "clear": 0.010, "thick": 0.020, "apex_h": 0.010,
                          # the collar fastening: the diamond core sits where the collar's front edges meet, the
                          # silver leaves point down-outward onto the bust plates' upper edges
                          "core": [[0, 6.33], [9, 6.465], [0, 6.565], [-9, 6.465]], "centre": [0, 6.46],
                          "leaf": [[6.0, 6.43], [10.0, 6.45], [18.0, 6.33], [9.0, 6.395]]},
              "gem": {"w": 0.044, "h_up": 0.066, "h_dn": 0.082, "crown": 0.030}},
    # ---------------------------------------------------------------- forearm (her right; axis elbow -> wrist)
    "forearm": {"Rn": 0.11, "ext_elbow": 0.30, "ext_wrist": 0.40,
                "guard": {"clear": 0.008, "thick": 0.022,
                          # elbow-end chain (v from the elbow joint, + toward the wrist): the back (theta 0 = elbow
                          # point) runs PAST the elbow into the pointed cuff; the crook side stops short (bend room)
                          "elbow": [[-180, 0.27], [-120, 0.24], [-70, 0.15], [-30, 0.06], [0, -0.02], [30, 0.06],
                                    [70, 0.15], [120, 0.24], [180, 0.27]],
                          "wrist_back": 0.0, "wrist_gap": 0.15, "wrist_flare": 0.010,   # wrist end: 0.11 before the wrist joint, the
                          #                                         back-of-hand side 0.04 further (a small point)
                          "flare": 0.018, "flare_from": 0.30,      # the cuff flares out toward the elbow end
                          "tip_lift": 0.006,
                          "keel_h": 0.014, "keel_w": 26.0, "side_h": 0.006, "side_th": 75.0, "side_w": 18.0},
                "hand": {"clear": 0.006, "gap": 0.006, "thick": 0.018}},
    # ---------------------------------------------------------------- leg (her right; horizontal slices)
    "leg": {"Rn": 0.20,
            "shaft": {"clear": 0.010, "thick": 0.024, "n_theta": 48, "knee_room": 0.028,
                      # designed minimum radius below the knee: r = a + b * (-cos th) + c * cos 2th  (calf peak at
                      # the back, a substantial ankle) -- the sheet's calf / ankle (front ~0.34 u wide below the
                      # knee, side view calf depth ~0.45 u, ankle ~0.26 u)
                      "rmin": [[0.55, 0.136, 0.010, 0.004], [1.20, 0.168, 0.025, 0.008], [1.85, 0.188, 0.034, 0.012],
                               [2.30, 0.186, 0.012, 0.006], [2.55, 0.0, 0.0, 0.0]],
                      # the top edge: one strong point at the front (the sheet's V; the skin's boot region rises
                      # there too), lower round the sides / back; never below the recessed skin + 0.04
                      "top": [[-180, 3.60], [-120, 3.61], [-70, 3.68], [-25, 3.84], [0, 3.93], [25, 3.84], [70, 3.70],
                              [120, 3.66], [180, 3.60]],
                      "trim_v": [[-6.5, 3.875], [6.5, 3.875], [0, 3.71]],
                      # foot: horizontal slices blending the ankle ring into a teardrop sole (pointed toe), a straight
                      # raised instep (the approved flat wedge: sole flat at z 0)
                      "z_ankle": 0.55, "foot_z": [0.47, 0.39, 0.31, 0.24, 0.17, 0.11, 0.06, 0.025],
                      # build 4: narrow pointed toe, an arch waist, a distinct rounded heel block; a domed toe box
                      "sole": [[-0.19, 0.0], [-0.18, 0.06], [-0.12, 0.095], [-0.04, 0.088], [0.08, 0.068],
                               [0.30, 0.100], [0.45, 0.108], [0.65, 0.074], [0.82, 0.030], [0.96, 0.0]],
                      "instep_pow": 0.78, "zs_front": 0.62, "zs_back": 0.30, "dome": 0.5},
            "thigh_plate": {"gap": 0.006, "thick": 0.020,
                            "lo": [[-36, 3.06], [0, 2.80], [36, 3.06]], "hi": [[-36, 3.22], [0, 3.18], [36, 3.22]],
                            "keel_h": 0.010, "keel_w": 14.0},
            "knee_plate": {"gap": 0.006, "thick": 0.022,
                           # Y-ridged faceted chevron (the sheet's silver Y): apex C raised, arms to the top corners,
                           # stem to the bottom point (theta deg, z, height)
                           "pts": {"B": [0, 2.20, 0.012], "R": [42, 2.44, 0.0], "TR": [48, 2.68, 0.004],
                                   "TC": [0, 2.585, 0.0], "TL": [-48, 2.68, 0.004], "L": [-42, 2.44, 0.0],
                                   "C": [0, 2.43, 0.030]},
                           "trim_w": 0.012},
            "shin_plate": {"gap": 0.006, "thick": 0.020,
                           "rows": [[2.31, 15], [2.20, 22], [1.90, 26], [1.40, 22], [1.00, 18], [0.86, 12], [0.74, 0]],
                           "keel_h": 0.016, "trim_w": 3.2},
            "ankle_plate": {"gap": 0.006, "thick": 0.020,
                            "top": [[-62, 0.64], [0, 0.98], [62, 0.64]], "bot": [[-50, 0.55], [0, 0.84], [50, 0.55]],
                            "apex_h": 0.014, "mid_h": 0.006}},
}


def digest(extra=None):
    d = dict(DESIGN)
    if extra:
        d["_inputs"] = extra
    return hashlib.sha256(json.dumps(d, sort_keys=True).encode()).hexdigest()[:16]


def file_sha(p, n=12):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:n]


for _d in (OUT, WORK, RENDERS):
    os.makedirs(_d, exist_ok=True)
