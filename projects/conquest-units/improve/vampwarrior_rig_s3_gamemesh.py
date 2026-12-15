"""vampwarrior_rig_s3_gamemesh.py (Blender, background; heavy) : the Dungeon Diver GAME MESH from the game-frame master copy.

Per part: duplicate the master geometry, Decimate COLLAPSE (triangulated) straight to the tri target (no remesh, UVs kept),
then bake a tangent-space normal map from the master part (Cycles CPU, selected-to-active, small cage) into the decimated
UVs so the crease lines the decimation softens come back. Game materials: base colour (2k copy of the master's), the
master's metal / rough map (2k copy) and the baked normal. The master copy is never modified.
  in : work/s1_master_gf.blend
  out: work/s3_game_mesh.blend (objects vw_body / vw_cape / vw_head / vw_hair / vw_hair_cap, game materials),
       textures/<part>_{basecolor,orm,normal}.png, work/s3_gamemesh.json (tris split, bake settings, surface deviation)
args: -- [--nobake]
"""
import sys, os, json, time
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import numpy as np
import bpy, bmesh
import vampwarrior_rig_common as C
import vampwarrior_rig_lib as L

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
NOBAKE = "--nobake" in ARGS
TEX = C.OUT + "/textures"
os.makedirs(TEX, exist_ok=True)
CAGE = 0.006          # m, cage extrusion (small: the low sits within a few mm of the master)
RAYD = 0.012          # m, max ray distance
# hair: the bake hits the neighbouring locks (overlapping strands -> dark streaks, work/bust_cmp r2); the master's own
# tangent-space map on the kept UVs reads like the master (test hv_sheet '22000_clear'), so the hair reuses it
MASTER_NORMAL = ("vw_hair",)
t0 = time.time()
bpy.ops.wm.open_mainfile(filepath=C.WORK + "/s1_master_gf.blend")
sc = bpy.context.scene
rep = {"parts": {}, "cage_m": CAGE, "max_ray_m": RAYD, "tex_res": C.TEX_RES}

# base colour / orm images of each master material (node walk: the Principled inputs)
def find_imgs(mat):
    out = {}
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    def src(sock):
        if not sock.is_linked:
            return None
        n = sock.links[0].from_node
        seen = 0
        while n.type != "TEX_IMAGE" and seen < 6:
            ins = [i for i in n.inputs if i.is_linked]
            if not ins:
                return None
            n = ins[0].links[0].from_node; seen += 1
        return n.image if n.type == "TEX_IMAGE" else None
    out["basecolor"] = src(bsdf.inputs["Base Color"])
    out["orm"] = src(bsdf.inputs["Roughness"]) or src(bsdf.inputs["Metallic"])
    out["normal"] = src(bsdf.inputs["Normal"])
    return out


def save_scaled(img, path, res):
    im = img.copy()
    im.name = os.path.basename(path)
    if im.size[0] != res:
        im.scale(res, res)
    im.filepath_raw = path; im.file_format = "PNG"
    im.save()
    im2 = bpy.data.images.load(path, check_existing=False)
    im2.name = os.path.basename(path)
    bpy.data.images.remove(im)
    return im2


def game_material(name, base, orm, nrm, colorspace_fix=True):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(b.outputs[0], out.inputs[0])
    if base is not None:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = base
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    if orm is not None:
        orm.colorspace_settings.name = "Non-Color"
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = orm
        s = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(t.outputs["Color"], s.inputs[0])
        nt.links.new(s.outputs["Green"], b.inputs["Roughness"])
        nt.links.new(s.outputs["Blue"], b.inputs["Metallic"])
    else:
        b.inputs["Roughness"].default_value = 0.62; b.inputs["Metallic"].default_value = 0.0
    if nrm is not None:
        nrm.colorspace_settings.name = "Non-Color"
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = nrm
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(t.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    return m


sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = 1
sc.render.bake.use_selected_to_active = True
sc.render.bake.use_cage = False
sc.render.bake.cage_extrusion = CAGE
sc.render.bake.max_ray_distance = RAYD
sc.render.bake.margin = 6
sc.render.bake.normal_space = "TANGENT"

for name in C.PARTS:
    hi = bpy.data.objects[name]
    hi.name = name + "_hi"
    n_hi = L.ntris(hi)
    lo = hi.copy(); lo.data = hi.data.copy(); lo.name = name; lo.data.name = name
    sc.collection.objects.link(lo)
    target = C.TRI_TARGET[name]
    dm = lo.modifiers.new("dec", "DECIMATE"); dm.decimate_type = "COLLAPSE"
    dm.ratio = min(1.0, target / n_hi); dm.use_collapse_triangulate = True
    bpy.context.view_layer.objects.active = lo
    for o in sc.objects:
        o.select_set(o is lo)
    bpy.ops.object.modifier_apply(modifier="dec")
    # the master's per-corner custom normals do not survive the collapse (streaks on thin locks, test hv_sheet):
    # clear them -> smooth vertex normals; the baked normal map carries the master's shading (custom normals included)
    bpy.ops.mesh.customdata_custom_splitnormals_clear()
    # the Pixal3D meshes are split along every UV seam: plain smooth normals then stop at each island border (one-sided
    # normals -> specular pinpricks along the seams with any normal map, Codex review 1). Weld a temp copy, take its smooth
    # (seam-continuous) normals back as custom normals; the bake below is made against these same normals.
    wcp = lo.copy(); wcp.data = lo.data.copy(); sc.collection.objects.link(wcp)
    bmw = bmesh.new(); bmw.from_mesh(wcp.data)
    bmesh.ops.remove_doubles(bmw, verts=bmw.verts, dist=1e-5)
    for f in bmw.faces:
        f.smooth = True
    bmw.to_mesh(wcp.data); bmw.free()
    dt = lo.modifiers.new("seamnormals", "DATA_TRANSFER"); dt.object = wcp
    dt.use_loop_data = True; dt.data_types_loops = {"CUSTOM_NORMAL"}; dt.loop_mapping = "POLYINTERP_NEAREST"
    for o in sc.objects:
        o.select_set(o is lo)
    bpy.context.view_layer.objects.active = lo
    bpy.ops.object.modifier_apply(modifier="seamnormals")
    bpy.data.objects.remove(wcp, do_unlink=True)
    n_lo = L.ntris(lo)
    imgs = find_imgs(hi.data.materials[0])
    part = name.replace("vw_", "")
    base = save_scaled(imgs["basecolor"], TEX + "/%s_basecolor.png" % part, C.TEX_RES) if imgs["basecolor"] else None
    # the master 'orm' maps carry R = baked occlusion (unused by the master's shading), G = roughness (constant), B = metal 0:
    # the game material takes the constant roughness and drops the image (one 2k texture less per part)
    rough = None
    if imgs["orm"] is not None:
        px = np.empty(imgs["orm"].size[0] * imgs["orm"].size[1] * 4, dtype=np.float32); imgs["orm"].pixels.foreach_get(px)
        rough = float(px[1::4].mean()); metal = float(px[2::4].mean())
    orm = None
    nrm = None
    bake_s = 0.0
    if name in MASTER_NORMAL and imgs["normal"] is not None:
        nrm = save_scaled(imgs["normal"], TEX + "/%s_normal.png" % part, C.TEX_RES)
    elif not NOBAKE and name != "vw_hair_cap":
        nrm = bpy.data.images.new("%s_normal" % part, C.TEX_RES, C.TEX_RES, alpha=False, float_buffer=False)
        nrm.colorspace_settings.name = "Non-Color"
        # temporary bake material on the low: one image node, active
        bm = game_material("bake_" + part, base, None, None)
        tn = bm.node_tree.nodes.new("ShaderNodeTexImage"); tn.image = nrm
        bm.node_tree.nodes.active = tn
        lo.data.materials.clear(); lo.data.materials.append(bm)
        for o in sc.objects:
            o.select_set(o in (lo, hi))
        bpy.context.view_layer.objects.active = lo
        tb = time.time()
        bpy.ops.object.bake(type="NORMAL")
        bake_s = time.time() - tb
        p = TEX + "/%s_normal.png" % part
        nrm.filepath_raw = p; nrm.file_format = "PNG"; nrm.save()
        bpy.data.materials.remove(bm)
    elif name != "vw_hair_cap" and os.path.exists(TEX + "/%s_normal.png" % part):
        nrm = bpy.data.images.load(TEX + "/%s_normal.png" % part)
    gm = game_material("vw_%s_game" % part, base, orm, nrm)
    if rough is not None:
        gb = next(n for n in gm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        gb.inputs["Roughness"].default_value = rough; gb.inputs["Metallic"].default_value = metal
    if name == "vw_hair_cap":
        src = hi.data.materials[0].node_tree.nodes.get("Principled BSDF")
        if src is not None:
            gb = next(n for n in gm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            gb.inputs["Base Color"].default_value = src.inputs["Base Color"].default_value
            gb.inputs["Roughness"].default_value = src.inputs["Roughness"].default_value
    # specular 0: EEVEE shows white pinpricks where the decimated shading normal grazes the view (gone with specular off,
    # diagnosis in rig_v1/digest.json); roughness is ~1.0 on body / cape anyway, so the master's 0.5 specular added no visible sheen
    gbs = next(n for n in gm.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    gbs.inputs["Specular IOR Level"].default_value = 0.0
    lo.data.materials.clear(); lo.data.materials.append(gm)
    # surface deviation low -> high (closest point on the high, sampled)
    Vl = L.verts(lo)
    idx = np.random.default_rng(0).choice(len(Vl), min(4000, len(Vl)), replace=False)
    from mathutils.bvhtree import BVHTree
    bvh = BVHTree.FromObject(hi, bpy.context.evaluated_depsgraph_get())
    d = np.array([(bvh.find_nearest(tuple(Vl[i]))[0] - __import__("mathutils").Vector(Vl[i])).length for i in idx])
    rep["parts"][name] = {"tris_master": n_hi, "tris_game": n_lo, "ratio": dm.ratio if False else round(n_lo / n_hi, 4),
                          "dev_p50_mm": round(float(np.median(d)) * 1000, 3), "dev_p99_mm": round(float(np.percentile(d, 99)) * 1000, 3),
                          "dev_max_mm": round(float(d.max()) * 1000, 3), "bake_s": round(bake_s, 1), "normal_source": "master map" if name in MASTER_NORMAL else ("none" if nrm is None else "baked from master"),
                          "images": {k: (v.filepath_raw if v else None) for k, v in (("basecolor", base), ("orm", orm), ("normal", nrm))}}
    print("PART", name, json.dumps(rep["parts"][name]), flush=True)

# drop the master copies from the game file
for name in C.PARTS:
    bpy.data.objects.remove(bpy.data.objects[name + "_hi"], do_unlink=True)
bpy.ops.outliner.orphans_purge(do_recursive=True)
rep["tris_total_game"] = sum(p["tris_game"] for p in rep["parts"].values())
rep["tris_total_master"] = sum(p["tris_master"] for p in rep["parts"].values())
rep["seconds"] = round(time.time() - t0, 1)
bpy.ops.wm.save_as_mainfile(filepath=C.WORK + "/s3_game_mesh.blend", compress=False)
C.jsave(C.WORK + "/s3_gamemesh.json", rep)
print("S3", json.dumps({k: v for k, v in rep.items() if k != "parts"}))
