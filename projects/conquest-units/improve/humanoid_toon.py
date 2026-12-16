"""humanoid_toon.py (Blender, background): the illustrated "board" look for a humanoid asset (film + stylised game).

  dump : blender -b <asset.blend> --python humanoid_toon.py -- dump <style.json>
         -> <work>/tex/<image>.png (the base-colour textures, unpacked) + <work>/uv_<mesh>.npz (UV triangles + a body
            region label per triangle from the dominant deform bone) for humanoid_palette.py
  build: blender -b <asset.blend> --python humanoid_toon.py -- build <style.json> [--render <tag>]
         -> <work>/<out_blend>: base colours swapped to the palette-remapped textures (if present), every material
            replaced by a toon material, Line Art ink lines, a parchment background, one key sun; the source blend is
            never written. --render: EEVEE stills from the look-dev cameras (same framing as astra_lookdev.py).

Toon material: base colour (texture, no normal map) lit by one sun through Shader-to-RGB; the luminance picks one of
three bands: SHADOW = base with value x shadow_val and saturation x shadow_sat (hue kept, so skin shadows go warm brown
and the hoodie petrol), MID = base, HIGHLIGHT = base x highlight_gain on the narrow top band; emitted as is (no
specular, no AO). World: parchment to the camera only, no ambient light. Standard view transform.
Line Art (scene): contour + crease + intersections, ink colour, radius in style.json.
"""
import bpy, sys, os, json, math
import numpy as np
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
MODE = a[0]; ST = json.load(open(a[1]))
WORK = ST["work_dir"]; os.makedirs(WORK + "/tex", exist_ok=True)
sc = bpy.context.scene
MESHES = [o for o in sc.objects if o.type == "MESH" and not o.hide_render and not o.name.startswith("WGT-")]


def base_image(m):
    """the image feeding the base colour (first TEX_IMAGE upstream of Principled Base Color)"""
    if m is None or not m.use_nodes:
        return None, None
    bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return None, None
    stack = [l.from_node for l in bsdf.inputs["Base Color"].links]
    while stack:
        n = stack.pop()
        if n.type == "TEX_IMAGE" and n.image:
            return n.image, n
        for i in n.inputs:
            stack += [l.from_node for l in i.links]
    return None, None


ARM = next((ob for ob in bpy.data.objects if ob.type == "ARMATURE"), None)
BONES = [(b.name, ARM.matrix_world @ b.head_local, ARM.matrix_world @ b.tail_local) for b in ARM.data.bones] if ARM else []


def seg_dist(c, h, t):
    d = t - h; u = max(0.0, min(1.0, (c - h).dot(d) / max(d.length_squared, 1e-12)))
    return (c - (h + d * u)).length


def region_of(o):
    """per polygon: region label from the dominant deform group (ST['regions']: {label: [bone prefixes]})"""
    names = {g.index: g.name for g in o.vertex_groups}
    pref = [(lab, p) for lab, ps in ST["regions"].items() for p in ps]
    vlab = []
    anyw = ST.get("region_any", {})      # {label: [bone prefix, min weight]}: wins whenever such a group is that strong
    for v in o.data.vertices:
        hit = next((lab for lab, (pf, mw) in anyw.items() for g in v.groups if names.get(g.group, "").startswith(pf) and g.weight >= mw), None)
        if hit:
            vlab.append(hit); continue
        best = max(v.groups, key=lambda g: g.weight, default=None)
        n = names.get(best.group, "") if best else ""
        vlab.append(next((lab for lab, p in pref if n.startswith(p)), "other"))
    labs = sorted(set(ST["regions"]) | {sp["to"] for sp in ST.get("split", [])} | set(ST.get("region_any", {})) | set(ST.get("region_near", {}))) + ["other"]
    out = []
    for p in o.data.polygons:
        ls = [vlab[i] for i in p.vertices]
        lab = max(set(ls), key=ls.count)
        for nl, (pf, dmax) in ST.get("region_near", {}).items():   # faces within dmax of a bone segment (thin parts)
            c = o.matrix_world @ p.center
            if any(seg_dist(c, h, t) < dmax for bn, h, t in BONES if bn.startswith(pf)):
                lab = nl
        for sp in ST.get("split", []):      # height split of a region (e.g. the hoodie hem rides on the pelvis bones)
            if lab == sp["from"] and (o.matrix_world @ p.center).z > sp["above_z"]:
                lab = sp["to"]
        out.append(labs.index(lab))
    return np.array(out), labs


if MODE == "dump":
    for o in MESHES:
        for s in o.material_slots:
            img, _ = base_image(s.material)
            if img is None:
                continue
            path = WORK + "/tex/%s.png" % bpy.path.clean_name(img.name)
            if not os.path.exists(path):
                src = bpy.path.abspath(img.filepath) if img.filepath else ""
                if img.packed_file is None and src and os.path.exists(src):
                    import shutil; shutil.copy(src, path)          # an external file: copy it as is
                else:
                    im2 = img.copy(); im2.filepath_raw = path; im2.file_format = "PNG"; im2.save()
            uv = o.data.uv_layers.active.data
            reg, labs = region_of(o)
            tris, tlab, tmat = [], [], []
            for p in o.data.polygons:
                li = list(p.loop_indices)
                for k in range(1, len(li) - 1):
                    tris.append([uv[li[0]].uv[:], uv[li[k]].uv[:], uv[li[k + 1]].uv[:]]); tlab.append(reg[p.index]); tmat.append(p.material_index)
            np.savez_compressed(WORK + "/uv_%s.npz" % o.name, tris=np.array(tris, np.float32), lab=np.array(tlab), mat=np.array(tmat),
                                labels=np.array(labs), image=os.path.basename(path), slot=o.material_slots[:].index(s))
            print("DUMP", o.name, img.name, img.size[:], len(tris), dict(zip(labs, np.bincount(reg, minlength=len(labs)).tolist())))
    raise SystemExit(0)

# ------------------------------------------------------------------------------------------------ build
def hex_lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c) + (1.0,)


def toon_material(m, img, cfg):
    t = bpy.data.materials.new(m.name + "_toon"); t.use_nodes = True
    N = t.node_tree.nodes; L = t.node_tree.links; N.clear()
    out = N.new("ShaderNodeOutputMaterial")
    if img is not None:
        tex = N.new("ShaderNodeTexImage"); tex.image = img; base = tex.outputs["Color"]
    else:
        bsdf = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m and m.use_nodes else None
        rgb = N.new("ShaderNodeRGB"); rgb.outputs[0].default_value = tuple(bsdf.inputs["Base Color"].default_value) if bsdf else (0.5, 0.5, 0.5, 1)
        base = rgb.outputs[0]
    dif = N.new("ShaderNodeBsdfDiffuse"); dif.inputs["Color"].default_value = (1, 1, 1, 1)
    s2r = N.new("ShaderNodeShaderToRGB"); L.new(dif.outputs[0], s2r.inputs[0])
    bw = N.new("ShaderNodeRGBToBW"); L.new(s2r.outputs["Color"], bw.inputs[0])
    soft = cfg.get("band_soft", 0.03)
    def band(th):
        mr = N.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = th - soft; mr.inputs["From Max"].default_value = th + soft
        L.new(bw.outputs[0], mr.inputs["Value"]); return mr.outputs["Result"]
    hs = N.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = cfg["shadow_sat"]; hs.inputs["Value"].default_value = cfg["shadow_val"]
    L.new(base, hs.inputs["Color"])
    mix1 = N.new("ShaderNodeMix"); mix1.data_type = "RGBA"; L.new(band(cfg["shadow_th"]), mix1.inputs["Factor"])
    L.new(hs.outputs["Color"], mix1.inputs[6]); L.new(base, mix1.inputs[7])
    hi = N.new("ShaderNodeMix"); hi.data_type = "RGBA"; hi.blend_type = "MULTIPLY"; hi.inputs["Factor"].default_value = 1.0
    L.new(base, hi.inputs[6]); g = cfg["highlight_gain"]; hi.inputs[7].default_value = (g, g, g, 1)
    mix2 = N.new("ShaderNodeMix"); mix2.data_type = "RGBA"; L.new(band(cfg["highlight_th"]), mix2.inputs["Factor"])
    L.new(mix1.outputs[2], mix2.inputs[6]); L.new(hi.outputs[2], mix2.inputs[7])
    em = N.new("ShaderNodeEmission"); L.new(mix2.outputs[2], em.inputs["Color"])
    L.new(em.outputs[0], out.inputs["Surface"])
    return t


cfg = ST["shading"]
# weld the UV-seam splits (Line Art draws every open boundary as a contour); UVs are per loop, weights are shared,
# so the weld changes nothing else. This copy only: the game mesh keeps its split vertices.
import bmesh
for o in MESHES:
    if ST.get("weld_m", 0) <= 0:
        break
    bm = bmesh.new(); bm.from_mesh(o.data); n0 = len(bm.verts)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=ST["weld_m"])
    bnd = sum(1 for e in bm.edges if e.is_boundary); bm.to_mesh(o.data); bm.free(); o.data.update()
    print("WELD", o.name, n0, "->", len(o.data.vertices), "boundary edges left", bnd)
swap = {}
for o in MESHES:
    for s in o.material_slots:
        m = s.material; img, _ = base_image(m)
        if img is not None:
            p = WORK + "/tex_remap/%s.png" % bpy.path.clean_name(img.name)
            if ST.get("use_remap", True) and os.path.exists(p):
                img = bpy.data.images.load(p); img.colorspace_settings.name = "sRGB"; swap[o.name] = p
        mc = dict(cfg, **ST.get("per_mesh", {}).get(o.name, {}))
        em_ = ST.get("emissive_materials", {}).get(m.name if m else "")
        if em_:          # glowing parts stay pure emission (eyes, energy): [hex, strength]
            t = bpy.data.materials.new(m.name + "_glow"); t.use_nodes = True; nt = t.node_tree; nt.nodes.clear()
            e = nt.nodes.new("ShaderNodeEmission"); e.name = "glow"; e.inputs["Color"].default_value = hex_lin(em_[0]); e.inputs["Strength"].default_value = em_[1]
            nt.links.new(e.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"]); s.material = t; continue
        fb = ST.get("material_base", {}).get(m.name if m else "")
        if fb and img is None:     # procedural / attribute-coloured materials: a flat base colour for the toon ramp
            bs_ = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            for l_ in list(bs_.inputs["Base Color"].links):
                m.node_tree.links.remove(l_)
            bs_.inputs["Base Color"].default_value = hex_lin(fb)
        s.material = toon_material(m, img, mc)
print("TOON materials on", [o.name for o in MESHES], "remapped:", swap)

# world: parchment for camera rays, no light
w = bpy.data.worlds.new("toon_world"); sc.world = w; w.use_nodes = True
WN = w.node_tree.nodes; WL = w.node_tree.links; WN.clear()
wo = WN.new("ShaderNodeOutputWorld"); lp = WN.new("ShaderNodeLightPath")
bgc = WN.new("ShaderNodeBackground"); bgc.inputs["Color"].default_value = hex_lin(ST["paper"]); bgc.inputs["Strength"].default_value = 1.0
blk = WN.new("ShaderNodeBackground"); blk.inputs["Color"].default_value = (0, 0, 0, 1)
mx = WN.new("ShaderNodeMixShader"); WL.new(lp.outputs["Is Camera Ray"], mx.inputs[0]); WL.new(blk.outputs[0], mx.inputs[1]); WL.new(bgc.outputs[0], mx.inputs[2])
WL.new(mx.outputs[0], wo.inputs["Surface"])
for o in list(sc.objects):
    if o.type == "LIGHT":
        bpy.data.objects.remove(o)
sun = bpy.data.objects.new("toon_key", bpy.data.lights.new("toon_key", "SUN")); sc.collection.objects.link(sun)
sun.data.energy = ST["key"]["energy"]; sun.data.angle = math.radians(ST["key"].get("soft_deg", 2.0))
az, el = map(math.radians, (ST["key"]["az"], ST["key"]["el"]))
sun.rotation_euler = (Vector((0, 0, 0)) - Vector((math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)))).to_track_quat("-Z", "Y").to_euler()
sc.render.engine = "BLENDER_EEVEE"; sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"
sc.render.film_transparent = False

# ink: Line Art over the whole scene
bpy.ops.object.grease_pencil_add(type="LINEART_SCENE"); la = bpy.context.object; la.name = "toon_ink"
md = la.modifiers[0]; ink = ST["ink"]
md.use_contour = True; md.use_crease = ink.get("crease", True); md.crease_threshold = math.radians(ink.get("crease_deg", 140))
md.use_intersection = ink.get("intersection", True); md.use_material = False; md.use_edge_mark = False
md.use_crease_on_sharp = ink.get("crease_on_sharp", False)   # sharp-marked edges (shading splits) are not ink
md.radius = ink["radius"]; md.use_back_face_culling = False
if ink.get("interior_radius"):
    md.use_crease = False; md.use_intersection = False
    bpy.ops.object.grease_pencil_add(type="LINEART_SCENE"); la2 = bpy.context.object; la2.name = "toon_ink_interior"
    m2 = la2.modifiers[0]; m2.use_contour = False; m2.use_crease = ink.get("crease", True); m2.crease_threshold = math.radians(ink.get("crease_deg", 140))
    m2.use_intersection = ink.get("intersection", True); m2.use_crease_on_sharp = False; m2.use_material = False; m2.use_edge_mark = False
    m2.radius = ink["interior_radius"]
    if m2.target_material is not None and m2.target_material.grease_pencil is not None:
        m2.target_material.grease_pencil.color = hex_lin(ink["color"])
    la.lineart.usage = "EXCLUDE"; la2.lineart.usage = "EXCLUDE"
for on, oc in ink.get("objects", {}).items():      # per-object Line Art: usage (e.g. NO_INTERSECTION), crease override
    o = bpy.data.objects.get(on)
    if o is None:
        continue
    if "usage" in oc:
        o.lineart.usage = oc["usage"]
    if "crease_deg" in oc:
        o.lineart.use_crease_override = True; o.lineart.crease_threshold = math.radians(oc["crease_deg"])
gm = md.target_material
if gm is not None and gm.grease_pencil is not None:
    gm.grease_pencil.color = hex_lin(ink["color"])
print("INK", md.target_layer, gm.name if gm else None)

# inverted-hull ink for meshes Line Art cannot read (open-seam soups, e.g. a decimated scan head): a flipped, pushed-out
# shell with an ink material and backface culling -> a clean silhouette line that follows the deformation
hull_mat = None
for on, hc in ST.get("hull", {}).items():
    o = bpy.data.objects.get(on)
    if o is None:
        continue
    if hull_mat is None:
        hull_mat = bpy.data.materials.new("toon_ink_hull"); hull_mat.use_nodes = True; hull_mat.use_backface_culling = True
        nt = hull_mat.node_tree; nt.nodes.clear(); e = nt.nodes.new("ShaderNodeEmission"); e.inputs["Color"].default_value = hex_lin(ink["color"])
        nt.links.new(e.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
    tgt = o
    if hc.get("backing_voxel_m"):
        # a closed voxel-remeshed copy of the mesh, sunk inside it, flat backing colour (toon-lit): fills the seam cracks
        # of an open-seam soup; it carries the hull, so the far side's ink stays hidden behind a closed surface
        b = bpy.data.objects.new(on + "_backing", o.data.copy()); sc.collection.objects.link(b)
        b.matrix_world = o.matrix_world.copy(); b.parent = o.parent; b.matrix_parent_inverse = o.matrix_parent_inverse.copy()
        for g in o.vertex_groups:
            b.vertex_groups.new(name=g.name)
        b.data.remesh_voxel_size = hc["backing_voxel_m"]
        with bpy.context.temp_override(object=b, active_object=b, selected_objects=[b]):
            bpy.ops.object.voxel_remesh()
        dt = b.modifiers.new("w", "DATA_TRANSFER"); dt.object = o; dt.use_vert_data = True; dt.data_types_verts = {"VGROUP_WEIGHTS"}
        dt.vert_mapping = "NEAREST"; dt.layers_vgroup_select_src = "ALL"; dt.layers_vgroup_select_dst = "NAME"
        with bpy.context.temp_override(object=b, active_object=b, selected_objects=[b]):
            bpy.ops.object.modifier_apply(modifier=dt.name)
        b.data.materials.clear()
        bm_ = bpy.data.materials.new(on + "_backing_m"); bm_.use_nodes = True
        bsdf = bm_.node_tree.nodes["Principled BSDF"]; bsdf.inputs["Base Color"].default_value = hex_lin(hc["backing_color"])
        b.data.materials.append(toon_material(bm_, None, cfg))
        dp = b.modifiers.new("sink", "DISPLACE"); dp.strength = -hc.get("backing_inset_m", 0.0012); dp.mid_level = 0.0
        arm = next((m for m in o.modifiers if m.type == "ARMATURE"), None)
        if arm:
            am = b.modifiers.new("Armature", "ARMATURE"); am.object = arm.object
            with bpy.context.temp_override(object=b, active_object=b):
                while b.modifiers[0].name != "Armature":
                    bpy.ops.object.modifier_move_up(modifier="Armature")
        b.lineart.usage = "OCCLUSION_ONLY"
        tgt = b
        print("BACKING", b.name, len(b.data.vertices), "verts")
    tgt.data.materials.append(hull_mat)
    sm = tgt.modifiers.new("toon_hull", "SOLIDIFY"); sm.thickness = hc["thickness_m"]; sm.offset = 1.0
    sm.use_flip_normals = True; sm.use_rim = False; sm.material_offset = len(tgt.data.materials) - 1; sm.use_even_offset = False
    print("HULL", tgt.name, hc)

out_blend = WORK + "/" + ST["out_blend"]
bpy.ops.wm.save_as_mainfile(filepath=out_blend, copy=True, compress=True)
print("TOON_SAVED", out_blend)

def render_mask(path):
    """the same frame with the mask objects white, everything else black, no ink: humanoid_toon_post.py draws their
    outline from it (topology-free ink for open-seam meshes)"""
    def flat(name, c):
        m = bpy.data.materials.get(name) or bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree; nt.nodes.clear()
        e = nt.nodes.new("ShaderNodeEmission"); e.inputs["Color"].default_value = c; nt.links.new(e.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
        return m
    W_, K_ = flat("mask_white", (1, 1, 1, 1)), flat("mask_black", (0, 0, 0, 1))
    saved = {o.name: [s_.material for s_ in o.material_slots] for o in MESHES}
    gp = [o for o in sc.objects if o.type == "GREASEPENCIL"]
    for o in gp:
        o.hide_render = True
    for o in MESHES:
        for s_ in o.material_slots:
            s_.material = W_ if o.name in ST["mask_objects"] else K_
    wc = sc.world; sc.world = None; vt = sc.view_settings.view_transform
    fp = sc.render.filepath; sc.render.filepath = path; bpy.ops.render.render(write_still=True); sc.render.filepath = fp
    sc.world = wc
    for o in MESHES:
        for s_, m in zip(o.material_slots, saved[o.name]):
            s_.material = m
    for o in gp:
        o.hide_render = False


if "--render" in a:
    tag = a[a.index("--render") + 1]
    views = ST.get("views", ["dd_full", "q34", "front", "side"])
    pts = [o.matrix_world @ Vector(c) for o in MESHES for c in o.bound_box]
    lo = Vector([min(p[i] for p in pts) for i in range(3)]); hi = Vector([max(p[i] for p in pts) for i in range(3)])
    ctr = (lo + hi) / 2; H = hi.z - lo.z
    cd = bpy.data.cameras.new("toon_cam"); cam = bpy.data.objects.new("toon_cam", cd); sc.collection.objects.link(cam); sc.camera = cam
    V = {"front": (0, 5, 1.12, 0.5), "side": (90, 5, 1.12, 0.5), "back": (180, 5, 1.12, 0.5), "q34": (35, 8, 1.12, 0.5),
         "q34m": (-35, 8, 1.12, 0.5), "dd_close": (30, 8, 0.55, 0.72), "dd_full": (30, 8, 0.62, 0.74), "bust_m": (-30, 4, 0.42, 0.80)}
    res = ST.get("res", 900); sc.render.resolution_x = sc.render.resolution_y = res; sc.render.resolution_percentage = 100
    for v in views:
        azv, elv, fr, tz = V[v]
        cd.lens = 85; tgt = Vector((ctr.x, ctr.y, lo.z + H * tz))
        if v in ("dd_full",):
            tgt.z = hi.z - H * 0.31
        d = (H * fr / 2) / math.tan(math.atan(18 / 85))
        aa, ee = math.radians(azv), math.radians(elv)
        cam.location = tgt + Vector((math.sin(aa) * math.cos(ee), -math.cos(aa) * math.cos(ee), math.sin(ee))) * d
        cam.rotation_euler = (tgt - cam.location).to_track_quat("-Z", "Y").to_euler()
        sc.render.filepath = WORK + "/%s_%s.png" % (tag, v); bpy.ops.render.render(write_still=True)
        print("RENDER", sc.render.filepath)
        if ST.get("mask_objects"):
            render_mask(WORK + "/%s_%s_mask.png" % (tag, v))
