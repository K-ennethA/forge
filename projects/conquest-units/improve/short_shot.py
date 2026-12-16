"""short_shot.py: the Mateo transformation short (animatic v1), keyed on the control rig and rendered in the
illustrated look.

    blender -b <mateo_hp blend> --python short_shot.py -- <shot.json> [--stills f,f,...] [--frames a-b] [--step 2]

The blend is Mateo (toon look, control rig) + the headpiece (prop_headpiece.py). Everything is baked per frame in
Python, in world space, so no constraint stack has to be trusted:
  HP_root     held in front of the chest (beat 1), carried up on an arc and set on the head (beat 2), then rides
              the head bone (its rest offset from the head bone = how it was fitted)
  hand_ik.L/R follow grip frames on the band's sides while he holds it, then ease to a relaxed pose
  head/neck/chest  keyed rotations from the shot json (pitch down = look at the prop, bow when it locks)
  glow, feather fold, chain retract, energy front radius, aura: keyed values from the shot json
FX: every Mateo toon material gets a green "circuit line" emission (Voronoi cell edges on world position) masked by a
front that spreads from the headpiece (energy_r), plus an overall green tint (energy_tint); an aura shell (fx_aura)
with rising noise flames. Renders <out_dir>/f_####.png + f_####_mask.png (head mask for the post ink).
Optional (v4): fx.line_mode "contour" (organic noise-contour markings instead of Voronoi cells); feather_lift (m);
"guardian": the transformed form appended from its toon rig blend, swapped in at swap_frame (Mateo + headpiece hidden),
posed by copying Mateo's game-rig bones, procedural tail sway, keyable eye glow, its own aura key.
"""
import bpy, sys, os, json, math
from mathutils import Vector, Matrix, Quaternion

a = sys.argv[sys.argv.index("--") + 1:]
S = json.load(open(a[0])); OUT = S["out_dir"]; os.makedirs(OUT, exist_ok=True)
sc = bpy.context.scene; FPS = S.get("fps", 24); sc.render.fps = FPS
sc.frame_start, sc.frame_end = 1, S["frames"]
ctrl = bpy.data.objects[S["ctrl"]]; game = bpy.data.objects[S["rig"]]
root = bpy.data.objects["HP_root"]
P = ctrl.pose.bones


def curve(key, f):
    """piecewise smoothstep through [[frame, value], ...]; values may be numbers or lists"""
    k = S["keys"][key]
    if f <= k[0][0]:
        return k[0][1]
    for (f0, v0), (f1, v1) in zip(k, k[1:]):
        if f <= f1:
            u = (f - f0) / max(f1 - f0, 1e-6); u = u * u * (3 - 2 * u)
            if isinstance(v0, list):
                return [x0 + (x1 - x0) * u for x0, x1 in zip(v0, v1)]
            return v0 + (v1 - v0) * u
    return k[-1][1]


for side in ("L", "R"):
    b = P.get("upperarm_parent." + side)
    if b is not None and "IK_FK" in b.keys():
        b["IK_FK"] = 0.0
# ------------------------------------------------------------------ rest references
bpy.context.view_layer.update()
HEAD_REST = game.matrix_world @ game.data.bones["head"].matrix_local
HP_REST = root.matrix_world.copy()
HP_OFF = HEAD_REST.inverted() @ HP_REST
fit = json.loads(root["fit"]); R_SIDE = fit["side"] + 0.006
HAND_REST = {s: ctrl.matrix_world @ ctrl.data.bones["hand_ik." + s].matrix_local for s in ("L", "R")}


def hand_target(hp, s, f):
    """grip on the band's side: palm toward the band centre, fingers forward-up along the band"""
    sg = 1 if s == "L" else -1
    hp3 = hp.to_3x3()
    pos = hp @ Vector((sg * R_SIDE, 0.0, -0.004)) + hp3 @ Vector(curve("grip_off", f)) * 1.0 * Vector((sg, 1, 1))
    pd = Vector(curve("palm_dir", f)) if "palm_dir" in S["keys"] else Vector((-1, 0, 0))
    palm = (hp3 @ Vector((pd.x * sg, pd.y, pd.z))).normalized()
    fing = (hp3 @ Vector(curve("finger_dir", f))).normalized()
    fing = (fing - palm * fing.dot(palm)).normalized()
    Rr = HAND_REST[s].to_3x3().normalized()
    # the rest palms face backward (+Y world) on this sheet's A-pose
    yl = Vector((0, 1, 0)); pl = Rr.transposed() @ Vector(S.get("rest_palm_world", [0, 1, 0])); pl = (pl - yl * pl.dot(yl)).normalized()
    Lf = Matrix((yl, pl, yl.cross(pl))).transposed(); Wf = Matrix((fing, palm, fing.cross(palm))).transposed()
    Rd = Wf @ Lf.transposed()
    pos = pos - fing * S.get("wrist_back_m", 0.05) - palm * S.get("palm_out_m", 0.012)
    return Matrix.Translation(pos) @ Rd.to_4x4()


def relaxed_target(s, f):
    sg = 1 if s == "L" else -1
    p = Vector(curve("hand_rest_pos", f)); p.x *= sg
    return Matrix.Translation(p) @ HAND_REST[s].to_3x3().normalized().to_4x4()


def lerp_m(m0, m1, u):
    l = m0.to_translation().lerp(m1.to_translation(), u)
    q = m0.to_quaternion().slerp(m1.to_quaternion(), u)
    return Matrix.Translation(l) @ q.to_matrix().to_4x4()


def hold_matrix(f):
    loc = Vector(curve("hp_hold_loc", f)); rot = [math.radians(x) for x in curve("hp_hold_rot", f)]
    from mathutils import Euler
    return Matrix.Translation(loc) @ Euler(rot, "XYZ").to_matrix().to_4x4()


def set_rot(name, deg):
    pb = P[name]; pb.rotation_mode = "XYZ"; pb.rotation_euler = [math.radians(x) for x in deg]


# ------------------------------------------------------------------ transformed form (optional)
G = S.get("guardian"); GOBJ = []; grig = None
if G:
    with bpy.data.libraries.load(G["blend"]) as (src_, dst_):
        dst_.objects = [n for n in src_.objects if n.startswith("gd_") or n == G.get("rig", "mateo_rig")]
    for o in dst_.objects:
        sc.collection.objects.link(o)
        if o.type == "ARMATURE":
            grig = o; o.name = "guardian_rig"
        else:
            GOBJ.append(o)
    grig.matrix_world = game.matrix_world.copy()
    for pb in grig.pose.bones:
        if pb.name in game.pose.bones and not pb.constraints:
            c_ = pb.constraints.new("COPY_TRANSFORMS"); c_.target = game; c_.subtarget = pb.name
    GTAIL = sorted([pb for pb in grig.pose.bones if pb.name.startswith("tail_")], key=lambda b: b.name)
    for pb in GTAIL:
        pb.rotation_mode = "XYZ"
    EYE = [m for m in bpy.data.materials if m.name.startswith(G.get("eye_material", "guardian_eye_glow")) and m.use_nodes and "glow" in m.node_tree.nodes]
    CIV = [o for o in sc.objects if o.parent == game] + [o for o in sc.objects if o.name.startswith(("hp_", "HP_"))]
    print("GUARDIAN", len(GOBJ), "objects, tail", len(GTAIL), "eyes", len(EYE))
for h in [o for o in bpy.data.objects if o.name.startswith("hp_hinge_")]:
    h.location.z += S.get("feather_lift", 0.0)

# ------------------------------------------------------------------ FX materials
def hex_lin(h):
    def c(v):
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (c(int(h[1:3], 16)), c(int(h[3:5], 16)), c(int(h[5:7], 16)), 1.0)


FX = []      # (material, energy_r value node, tint value node)
hp_c = Vector((0, 0, 0))
for o in [ob for ob in sc.objects if ob.type == "MESH" and ob.parent == game and ob.name not in S["fx"].get("skip", [])]:
    for sl in o.material_slots:
        m = sl.material
        if m is None or m.get("fx_done"):
            continue
        m["fx_done"] = 1
        N = m.node_tree.nodes; L = m.node_tree.links
        out = next(n for n in N if n.type == "OUTPUT_MATERIAL"); src = out.inputs["Surface"].links[0].from_socket
        geo = N.new("ShaderNodeNewGeometry")
        cen = N.new("ShaderNodeCombineXYZ"); cen.name = "fx_centre"
        dist = N.new("ShaderNodeVectorMath"); dist.operation = "DISTANCE"; L.new(geo.outputs["Position"], dist.inputs[0]); L.new(cen.outputs[0], dist.inputs[1])
        er = N.new("ShaderNodeValue"); er.name = "energy_r"; er.outputs[0].default_value = 0.0
        front = N.new("ShaderNodeMapRange"); L.new(dist.outputs["Value"], front.inputs["Value"])
        sub = N.new("ShaderNodeMath"); sub.operation = "SUBTRACT"; L.new(er.outputs[0], sub.inputs[0]); sub.inputs[1].default_value = 0.06
        L.new(sub.outputs[0], front.inputs["From Min"]); L.new(er.outputs[0], front.inputs["From Max"])
        front.inputs["To Min"].default_value = 1.0; front.inputs["To Max"].default_value = 0.0
        if S["fx"].get("line_mode") == "contour":     # organic markings: thin contour lines of a stretched noise field
            mp_ = N.new("ShaderNodeMapping"); L.new(geo.outputs["Position"], mp_.inputs["Vector"]); mp_.inputs["Scale"].default_value = S["fx"].get("contour_scale", [7, 7, 2.5])
            nz_ = N.new("ShaderNodeTexNoise"); nz_.inputs["Detail"].default_value = S["fx"].get("contour_detail", 2.0); L.new(mp_.outputs[0], nz_.inputs["Vector"])
            d0 = N.new("ShaderNodeMath"); d0.operation = "SUBTRACT"; L.new(nz_.outputs["Fac"], d0.inputs[0]); d0.inputs[1].default_value = 0.5
            d1 = N.new("ShaderNodeMath"); d1.operation = "ABSOLUTE"; L.new(d0.outputs[0], d1.inputs[0])
            ln = N.new("ShaderNodeMapRange"); L.new(d1.outputs[0], ln.inputs["Value"])
        else:
            vor = N.new("ShaderNodeTexVoronoi"); vor.feature = "DISTANCE_TO_EDGE"; vor.inputs["Scale"].default_value = S["fx"]["line_scale"]
            L.new(geo.outputs["Position"], vor.inputs["Vector"])
            ln = N.new("ShaderNodeMapRange"); L.new(vor.outputs["Distance"], ln.inputs["Value"])
        ln.inputs["From Min"].default_value = 0.0; ln.inputs["From Max"].default_value = S["fx"]["line_width"]
        ln.inputs["To Min"].default_value = 1.0; ln.inputs["To Max"].default_value = 0.0
        mul0 = N.new("ShaderNodeMath"); mul0.operation = "MULTIPLY"; L.new(ln.outputs["Result"], mul0.inputs[0]); L.new(front.outputs["Result"], mul0.inputs[1])
        # leading edge glows brighter
        edge = N.new("ShaderNodeMapRange"); L.new(dist.outputs["Value"], edge.inputs["Value"])
        L.new(sub.outputs[0], edge.inputs["From Min"]); L.new(er.outputs[0], edge.inputs["From Max"])
        edge.interpolation_type = "SMOOTHSTEP"
        # break the cell network into branching runs (noise mask), and keep the face clear (head: grazing angles only)
        nz = N.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = S["fx"].get("branch_scale", 5.0); L.new(geo.outputs["Position"], nz.inputs["Vector"])
        br = N.new("ShaderNodeMapRange"); L.new(nz.outputs["Fac"], br.inputs["Value"]); br.inputs["From Min"].default_value = S["fx"].get("branch_lo", 0.48); br.inputs["From Max"].default_value = S["fx"].get("branch_lo", 0.48) + 0.06
        mul1 = N.new("ShaderNodeMath"); mul1.operation = "MULTIPLY"; L.new(mul0.outputs[0], mul1.inputs[0]); L.new(br.outputs["Result"], mul1.inputs[1])
        mul = mul1
        if o.name in S["fx"].get("face_clear", []):
            lw = N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.5
            fc = N.new("ShaderNodeMapRange"); L.new(lw.outputs["Facing"], fc.inputs["Value"]); fc.inputs["From Min"].default_value = 0.35; fc.inputs["From Max"].default_value = 0.6
            mul = N.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; L.new(mul1.outputs[0], mul.inputs[0]); L.new(fc.outputs["Result"], mul.inputs[1])
        tint = N.new("ShaderNodeValue"); tint.name = "energy_tint"; tint.outputs[0].default_value = 0.0
        tf = N.new("ShaderNodeMath"); tf.operation = "MULTIPLY"; L.new(tint.outputs[0], tf.inputs[0]); L.new(front.outputs["Result"], tf.inputs[1])
        if o.name in S["fx"].get("face_clear", []):
            tf2 = N.new("ShaderNodeMath"); tf2.operation = "MULTIPLY"; L.new(tf.outputs[0], tf2.inputs[0]); L.new(fc.outputs["Result"], tf2.inputs[1]); tf = tf2
        te = N.new("ShaderNodeEmission"); te.inputs["Color"].default_value = hex_lin(S["fx"]["tint"])
        ms0 = N.new("ShaderNodeMixShader"); L.new(tf.outputs[0], ms0.inputs[0]); L.new(src, ms0.inputs[1]); L.new(te.outputs[0], ms0.inputs[2])
        ge = N.new("ShaderNodeEmission"); ge.inputs["Color"].default_value = hex_lin(S["fx"]["line"]); ge.inputs["Strength"].default_value = S["fx"]["line_strength"]
        ms = N.new("ShaderNodeMixShader"); L.new(mul.outputs[0], ms.inputs[0]); L.new(ms0.outputs[0], ms.inputs[1]); L.new(ge.outputs[0], ms.inputs[2])
        L.new(ms.outputs[0], out.inputs["Surface"])
        FX.append((m, er, tint, cen))
print("FX materials", len(FX))

# aura: an inflated copy of the body + hair, transparent with rising noise flames on the rim
aura_objs = []
for nm in S["fx"]["aura_from"]:
    src = bpy.data.objects[nm]
    o = bpy.data.objects.new("fx_aura_" + nm, src.data.copy()); sc.collection.objects.link(o)
    o.parent = src.parent; o.matrix_parent_inverse = src.matrix_parent_inverse.copy(); o.matrix_world = src.matrix_world.copy()
    for g in src.vertex_groups:
        o.vertex_groups.new(name=g.name)
    o.data.materials.clear()
    am = next(md for md in src.modifiers if md.type == "ARMATURE"); m2 = o.modifiers.new("Armature", "ARMATURE"); m2.object = am.object
    d = o.modifiers.new("inflate", "DISPLACE"); d.strength = S["fx"]["aura_offset"]; d.mid_level = 0.0
    mat = bpy.data.materials.new("fx_aura_m"); mat.use_nodes = True; mat.blend_method = "BLEND" if hasattr(mat, "blend_method") else None
    try:
        mat.surface_render_method = "BLENDED"
    except Exception:
        pass
    N = mat.node_tree.nodes; L = mat.node_tree.links; N.clear()
    out = N.new("ShaderNodeOutputMaterial"); tr = N.new("ShaderNodeBsdfTransparent")
    em = N.new("ShaderNodeEmission"); em.inputs["Color"].default_value = hex_lin(S["fx"]["aura"]); em.inputs["Strength"].default_value = 2.5
    lw = N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = S["fx"].get("aura_blend", 0.45)
    geo = N.new("ShaderNodeNewGeometry"); mp = N.new("ShaderNodeMapping"); mp.name = "aura_map"
    L.new(geo.outputs["Position"], mp.inputs["Vector"]); mp.inputs["Scale"].default_value = S["fx"].get("aura_scale", (9, 9, 3.5))
    nz = N.new("ShaderNodeTexNoise"); nz.inputs["Detail"].default_value = 3; L.new(mp.outputs[0], nz.inputs["Vector"])
    th = N.new("ShaderNodeMapRange"); L.new(nz.outputs["Fac"], th.inputs["Value"]); th.inputs["From Min"].default_value = S["fx"].get("aura_th", 0.5); th.inputs["From Max"].default_value = S["fx"].get("aura_th", 0.5) + 0.1
    mm = N.new("ShaderNodeMath"); mm.operation = "MULTIPLY"; L.new(th.outputs["Result"], mm.inputs[0]); L.new(lw.outputs["Facing"], mm.inputs[1])
    av = N.new("ShaderNodeValue"); av.name = "aura"; av.outputs[0].default_value = 0.0
    m3 = N.new("ShaderNodeMath"); m3.operation = "MULTIPLY"; L.new(mm.outputs[0], m3.inputs[0]); L.new(av.outputs[0], m3.inputs[1])
    ms = N.new("ShaderNodeMixShader"); L.new(m3.outputs[0], ms.inputs[0]); L.new(tr.outputs[0], ms.inputs[1]); L.new(em.outputs[0], ms.inputs[2])
    L.new(ms.outputs[0], out.inputs["Surface"])
    o.data.materials.append(mat); o.lineart.usage = "EXCLUDE"; o.visible_shadow = False
    aura_objs.append((o, mat, S["fx"].get("aura_keys", {}).get(nm, "aura")))

HPM = [m for m in bpy.data.materials if m.name.startswith("hp_") and m.use_nodes and "glow" in m.node_tree.nodes]
feathers = sorted([o for o in bpy.data.objects if o.name.startswith("hp_hinge_")], key=lambda o: o.name)
FOLD0 = {h.name: h.rotation_euler.x for h in feathers}
chain = bpy.data.objects["hp_chain"]; CH_REST = chain.matrix_local.copy()
FOLD_DEG = S.get("fold_deg", -105)

# ------------------------------------------------------------------ cameras (cuts via markers)
cams = {}
for name, c in S["cameras"].items():
    cd = bpy.data.cameras.new(name); cd.lens = c["lens"]; co = bpy.data.objects.new(name, cd); sc.collection.objects.link(co); cams[name] = (co, c)
    mk = sc.timeline_markers.new(name, frame=c["start"]); mk.camera = co


def place_cams(f):
    for name, (co, c) in cams.items():
        u = min(max((f - c["start"]) / max(c["end"] - c["start"], 1), 0), 1); u = u * u * (3 - 2 * u)
        tgt = Vector(c["target"][0]).lerp(Vector(c["target"][1]), u); pos = Vector(c["pos"][0]).lerp(Vector(c["pos"][1]), u)
        co.location = pos; co.rotation_euler = (tgt - pos).to_track_quat("-Z", "Y").to_euler()
        if f >= c["start"]:
            sc.camera = co


# ------------------------------------------------------------------ bake per frame
LAND = S["land_frame"]; LIFT = S["lift_frame"]; RELEASE = S["release"]


def pose_frame(f):
    sc.frame_set(f)
    for bn, key in S["rot_keys"].items():
        set_rot(bn, curve(key, f))
    bpy.context.view_layer.update()
    head_now = game.matrix_world @ game.pose.bones["head"].matrix
    worn = head_now @ HP_OFF
    if f <= LIFT:
        hp = hold_matrix(f)
    elif f < LAND:
        u = (f - LIFT) / (LAND - LIFT); u = u * u * (3 - 2 * u)
        h0 = hold_matrix(LIFT); apex = Vector(S["lift_apex"])
        # quadratic arc: hold -> apex -> worn
        l0, l2 = h0.to_translation(), worn.to_translation()
        loc = (1 - u) ** 2 * l0 + 2 * (1 - u) * u * apex + u * u * l2
        q = h0.to_quaternion().slerp(worn.to_quaternion(), min(1.0, u * 1.3))
        hp = Matrix.Translation(loc) @ q.to_matrix().to_4x4()
    else:
        sq = curve("lock_squash", f); hp = worn @ Matrix.Diagonal((sq, sq, sq, 1))
    root.matrix_world = hp
    bpy.context.view_layer.update()
    for s in ("L", "R"):
        g = hand_target(hp, s, f); r = relaxed_target(s, f)
        ro = S.get("release_offset", {}).get(s, 0)
        rel = min(max((f - RELEASE[0] - ro) / (RELEASE[1] - RELEASE[0]), 0), 1); rel = rel * rel * (3 - 2 * rel)
        M = lerp_m(g, r, rel)
        pb = P["hand_ik." + s]; pb.rotation_mode = "QUATERNION"
        pb.matrix = ctrl.matrix_world.inverted() @ M
        bpy.context.view_layer.update()
        cu = curve("finger_curl", f)
        for fb in ("fingers_01_master." + s, "thumb_01_master." + s):
            if fb in P:
                P[fb].rotation_mode = "XYZ"; P[fb].rotation_euler = (math.radians(cu * (1 if "fingers" in fb else S.get("thumb_curl_k", 0.6))), 0, 0)
    # prop + fx values
    gl = curve("glow", f)
    for m in HPM:
        m.node_tree.nodes["glow"].outputs[0].default_value = gl
    fo = curve("fold", f)
    for i, h in enumerate(feathers):
        st = S.get("fold_stagger", 3) * i
        fi = curve("fold", f - st)
        h.rotation_euler.x = math.radians(FOLD_DEG) * (1 - fi)
    cs = curve("chain", f); chain.matrix_local = CH_REST @ Matrix.Diagonal((max(cs, 1e-3),) * 3 + (1,)); chain.hide_render = cs < 0.02
    c = hp.to_translation()
    for m, er, tint, cen in FX:
        er.outputs[0].default_value = curve("energy_r", f); tint.outputs[0].default_value = curve("energy_tint", f)
        cen.inputs[0].default_value, cen.inputs[1].default_value, cen.inputs[2].default_value = c.x, c.y, c.z
    for o, mat, ak in aura_objs:
        mat.node_tree.nodes["aura"].outputs[0].default_value = curve(ak, f)
        mat.node_tree.nodes["aura_map"].inputs["Location"].default_value = (0, 0, -f * S["fx"]["aura_rise"])
        o.hide_render = curve(ak, f) < 0.01
    if G:
        sw = f >= G["swap_frame"]
        for o in CIV:
            o.hide_render = sw or (o.name == "hp_chain" and curve("chain", f) < 0.02)
        for o in GOBJ:
            o.hide_render = not sw
        for m in EYE:
            m.node_tree.nodes["glow"].inputs["Strength"].default_value = curve("eye_glow", f)
        T = G.get("tail", {}); t = (f - G["swap_frame"]) / FPS
        boost = 1 + T.get("whip", 2.0) * math.exp(-max(t, 0) / T.get("whip_decay_s", 0.8))
        for i, pb in enumerate(GTAIL):
            ph = 2 * math.pi * (t / T.get("period_s", 2.2)) - i * T.get("lag", 0.45)
            w = (i + 1) / len(GTAIL)
            pb.rotation_euler = (math.radians(T.get("amp_x", 3.0) * w * boost * math.sin(ph + 1.3)), 0.0, math.radians(T.get("amp_z", 6.0) * w * boost * math.sin(ph)))
    place_cams(f)


def mask_render(path):
    def flat(name, c):
        m = bpy.data.materials.get(name) or bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
        e = nt.nodes.new("ShaderNodeEmission"); e.inputs["Color"].default_value = c; nt.links.new(e.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
        return m
    W_, K_ = flat("mask_white", (1, 1, 1, 1)), flat("mask_black", (0, 0, 0, 1))
    meshes = [o for o in sc.objects if o.type == "MESH" and not o.hide_render and not o.name.startswith(("WGT-", "fx_"))]
    hid = [o for o in sc.objects if (o.type == "GREASEPENCIL" or o.name.startswith("fx_")) and not o.hide_render]
    for o in hid:
        o.hide_render = True
    saved = {o.name: [s_.material for s_ in o.material_slots] for o in meshes}
    for o in meshes:
        for s_ in o.material_slots:
            s_.material = W_ if o.name in S["mask_objects"] else K_
    wc = sc.world; sc.world = None
    fp = sc.render.filepath; sc.render.filepath = path; bpy.ops.render.render(write_still=True); sc.render.filepath = fp
    sc.world = wc
    for o in meshes:
        for s_, m in zip(o.material_slots, saved[o.name]):
            s_.material = m
    for o in hid:
        o.hide_render = False


sc.render.resolution_x, sc.render.resolution_y = S["res"]; sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = "PNG"
if "--stills" in a:
    frames = [int(x) for x in a[a.index("--stills") + 1].split(",")]
else:
    r0, r1 = (int(x) for x in a[a.index("--frames") + 1].split("-")) if "--frames" in a else (1, S["frames"])
    step = int(a[a.index("--step") + 1]) if "--step" in a else 1
    frames = list(range(r0, r1 + 1, step))
import time
for f in frames:
    t0 = time.time()
    pose_frame(f)
    sc.render.filepath = os.path.join(OUT, "f_%04d.png" % f); bpy.ops.render.render(write_still=True)
    mask_render(os.path.join(OUT, "f_%04d_mask.png" % f))
    print("FRAME", f, "%.1fs" % (time.time() - t0), flush=True)
if "--save" in a:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "shot_v1.blend"), copy=True)
