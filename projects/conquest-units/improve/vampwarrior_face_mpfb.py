# vampwarrior face v3 step 1 (Blender + MPFB2): the MPFB human with the v8 body's macros / race / targets PLUS the face
# dials (vampwarrior_face_cfg.FACE_TARGETS, overridable by face_v3/work/face_overrides.json), evaluated (mask modifiers off).
#   blender -b --factory-startup --python vampwarrior_face_mpfb.py -- <tag> [probe]
# -> work/<tag>_mpfb.npz: V (19158,3) metres, Blender frame (z up, front -y), MPFB order == hm08 base.obj order;
#    VPLAIN (the same human WITHOUT the face dials = the v8 body's own head); VBL / VBR (the face + MPFB's own
#    eye-left / eye-right-closure expression units, race-mixed = the blink targets); g_<group> helper index arrays.
# With "probe": fast workbench clay of the head subset + helper-sphere eyeballs at 0 / 35 / 90 -> renders/<tag>_probe_*.png
import bpy, addon_utils, sys, os, json, time, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vampwarrior_face_cfg as C

argv = sys.argv[sys.argv.index("--") + 1:]
TAG = argv[0]; PROBE = "probe" in argv[1:]
t0 = time.time()
assert addon_utils.enable("bl_ext.user_default.mpfb", default_set=True, handle_error=None) is not None
from bl_ext.user_default.mpfb.services.humanservice import HumanService      # noqa: E402
from bl_ext.user_default.mpfb.services.targetservice import TargetService    # noqa: E402
from bl_ext.user_default.mpfb.services.locationservice import LocationService  # noqa: E402

FT = C.load_overrides()
tdir = LocationService.get_mpfb_data("targets")


def load_rel(hb, rel, w):
    """'expr:<unit>' = the MPFB expression unit mixed over the race weights (each race folder at w x race weight)."""
    if rel.startswith("expr:"):
        for race, rw in C.V8_RACE.items():
            p_ = os.path.join(tdir, "expression", "units", race, rel[5:] + ".target.gz")
            assert os.path.exists(p_), p_
            TargetService.load_target(hb, p_, weight=w * rw)
        return
    p_ = os.path.join(tdir, rel + ".target.gz")
    assert os.path.exists(p_), p_
    TargetService.load_target(hb, p_, weight=w)


def build(face, extra=None):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    macro = TargetService.get_default_macro_info_dict()
    macro.update(C.V8_MACRO); macro["race"] = dict(C.V8_RACE)
    hb = HumanService.create_human(macro_detail_dict=macro)
    tg = dict(C.V8_TARGETS)
    if face:
        tg.update(FT)
    if extra:
        tg.update(extra)
    for rel, w in tg.items():
        load_rel(hb, rel, w)
    for m in hb.modifiers:
        if m.type == "MASK":
            m.show_viewport = False; m.show_render = False
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = hb.evaluated_get(dg); me_ = ev.to_mesh()
    V = np.empty(len(me_.vertices) * 3); me_.vertices.foreach_get("co", V); V = V.reshape(-1, 3)
    ev.to_mesh_clear()
    mw = np.array(hb.matrix_world); V = V @ mw[:3, :3].T + mw[:3, 3]
    grp = {}
    names = {g.index: g.name for g in hb.vertex_groups}
    for v in hb.data.vertices:
        for g in v.groups:
            nm = names[g.group]
            if (nm.startswith("helper-") or nm in ("lips", "ears", "eyebrows", "scalp")) and g.weight > 0.5:
                grp.setdefault(nm, []).append(v.index)
    return V, grp


VPLAIN, _ = build(False)
VBL, _ = build(True, {"expr:eye-left-closure": 1.0})
VBR, _ = build(True, {"expr:eye-right-closure": 1.0})
V, GRP = build(True)
np.savez_compressed(os.path.join(C.WORK, TAG + "_mpfb.npz"), V=V, VPLAIN=VPLAIN, VBL=VBL, VBR=VBR,
                    **{"g_" + k.replace("-", "_"): np.array(v, np.int64) for k, v in GRP.items()})
json.dump({"targets": FT, "digest": C.digest(FT), "groups": {k: len(v) for k, v in GRP.items()},
           "seconds": round(time.time() - t0, 1)}, open(os.path.join(C.WORK, TAG + "_mpfb.json"), "w"), indent=1)
print("MPFB", TAG, "groups", {k: len(v) for k, v in GRP.items()}, round(time.time() - t0, 1), "s", flush=True)

if PROBE:
    ZB = np.load(C.MPFB_BASE)
    Vb, Fb, isb = ZB["V"], ZB["F"], ZB["isbody"]
    fm = isb[Fb].all(1) & (Vb[Fb][:, :, 1].min(1) > 5.65)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene

    def mk(name, P, F):
        me = bpy.data.meshes.new(name)
        me.from_pydata(P.tolist(), [], [list(dict.fromkeys(f)) for f in F.tolist()])
        me.update()
        ob = bpy.data.objects.new(name, me); sc.collection.objects.link(ob)
        ob.data.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
        return ob

    mk("head", V, Fb[fm])
    for side in ("l", "r"):
        idx = GRP.get("helper-%s-eye" % side, [])
        if not idx:
            continue
        P = V[idx]
        A = np.c_[2 * P, np.ones(len(P))]; b = (P ** 2).sum(1)
        sol = np.linalg.lstsq(A, b, rcond=None)[0]; c = sol[:3]; r = math.sqrt(sol[3] + c @ c)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=tuple(c), segments=32, ring_count=16)
        bpy.ops.object.shade_smooth()
    hv = np.unique(Fb[fm]); top = V[hv]
    zc = 0.5 * (top[:, 2].max() + np.percentile(top[:, 2], 40)); hz = top[:, 2].max() - np.percentile(top[:, 2], 40)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
    cam.data.type = "ORTHO"; sc.render.resolution_x = sc.render.resolution_y = 640
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading; sh.light = "STUDIO"; sh.color_type = "SINGLE"; sh.single_color = (0.75, 0.75, 0.75)
    sh.background_type = "VIEWPORT"; sh.background_color = (0.08, 0.08, 0.09)
    for tagv, ang, scl, dz in (("0", 0, 1.25, 0.0), ("35", 35, 1.25, 0.0), ("90", 90, 1.25, 0.0), ("f", 0, 0.75, -0.08)):
        a = math.radians(ang)
        cam.location = (3.0 * math.sin(a), -3.0 * math.cos(a), zc + dz * hz)
        cam.rotation_euler = (math.radians(90), 0, a)
        cam.data.ortho_scale = scl * hz
        sc.render.filepath = os.path.join(C.RENDERS, "%s_probe_%s.png" % (TAG, tagv))
        bpy.ops.render.render(write_still=True)
    print("PROBE rendered", round(time.time() - t0, 1), "s")
