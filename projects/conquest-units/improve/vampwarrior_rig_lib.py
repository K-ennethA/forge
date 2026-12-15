"""vampwarrior_rig_lib.py : Blender-side helpers for the rig_v1 lane (mesh arrays, renders). Import inside Blender only.

render_views(views, out_dir, prefix, modes, res): workbench STUDIO cameras like the v10 renders (lens 70, the camera at
c + d * dist, d = (sin az, -cos az, el)); modes 'single' (clay) / 'texture'.
"""
import math, os
import numpy as np
import bpy, mathutils


def verts(o, evaluated=False):
    if evaluated:
        dg = bpy.context.evaluated_depsgraph_get()
        oe = o.evaluated_get(dg)
        me = oe.to_mesh()
        co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co)
        oe.to_mesh_clear()
    else:
        me = o.data
        co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    M = np.array(o.matrix_world)
    return co @ M[:3, :3].T + M[:3, 3]


def tris(o):
    me = o.data; me.calc_loop_triangles()
    T = np.empty(len(me.loop_triangles) * 3, dtype=np.int64); me.loop_triangles.foreach_get("vertices", T)
    return T.reshape(-1, 3)


def edges(o):
    me = o.data
    E = np.empty(len(me.edges) * 2, dtype=np.int64); me.edges.foreach_get("vertices", E)
    return E.reshape(-1, 2)


def ntris(o):
    o.data.calc_loop_triangles()
    return len(o.data.loop_triangles)


def setup_render(res=(900, 900), engine="BLENDER_WORKBENCH"):
    sc = bpy.context.scene
    sc.render.engine = engine
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.film_transparent = False
    sh = sc.display.shading
    sh.light = "STUDIO"; sh.show_cavity = False; sh.show_shadows = False
    sh.background_type = "VIEWPORT"; sh.background_color = (0.42, 0.42, 0.42)
    cam = sc.camera
    if cam is None:
        cam = bpy.data.objects.new("rig_cam", bpy.data.cameras.new("rig_cam"))
        sc.collection.objects.link(cam); sc.camera = cam
    cam.data.lens = 70; cam.data.clip_start = 0.01; cam.data.clip_end = 100
    return sc, cam


def eevee_setup():
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    w = sc.world or bpy.data.worlds.new("rig_world")
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.42, 0.42, 0.42, 1); bg.inputs[1].default_value = 0.9
    if "rig_key" not in bpy.data.objects:
        for nm, rot, e in (("rig_key", (0.9, 0.0, 0.6), 3.2), ("rig_fill", (1.1, 0.0, -2.4), 1.2), ("rig_rim", (2.0, 0.0, 3.0), 1.6)):
            ld = bpy.data.lights.new(nm, "SUN"); ld.energy = e
            lo = bpy.data.objects.new(nm, ld); sc.collection.objects.link(lo); lo.rotation_euler = rot
    try:
        sc.view_settings.view_transform = "Standard"
    except Exception:
        pass


def render_views(views, out_dir, prefix, modes=("single", "texture"), res=(900, 900)):
    """views: [{"name", "az" deg, "el", "c": [x, y, z], "dist": m, "lens"?: mm}] -> {name_mode: path}
    modes: 'single' (workbench clay), 'texture' (workbench albedo), 'eevee' (materials incl. normal maps)."""
    os.makedirs(out_dir, exist_ok=True)
    sc, cam = setup_render(res)
    sh = sc.display.shading
    paths = {}
    for mode in modes:
        if mode == "eevee":
            eevee_setup()
        else:
            sc.render.engine = "BLENDER_WORKBENCH"
            sh.color_type = mode.upper()
            if mode == "single":
                sh.single_color = (0.72, 0.72, 0.72)
        for v in views:
            a = math.radians(v["az"])
            d = mathutils.Vector((math.sin(a), -math.cos(a), v.get("el", 0.05))).normalized()
            c = mathutils.Vector(v["c"])
            cam.data.lens = v.get("lens", 70)
            cam.location = c + d * v["dist"]
            cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
            p = os.path.join(out_dir, "%s_%s_%s.png" % (prefix, v["name"], mode))
            sc.render.filepath = p
            bpy.ops.render.render(write_still=True)
            paths["%s_%s" % (v["name"], mode)] = p
    return paths
