"""tail FK controls drive the game tail (blender -b ctrl/guardian_ctrl_v1.blend --python ctrl/tail_fk_check.py -- <out.json> <render prefix>)"""
import bpy, sys, json, math
from mathutils import Quaternion, Vector
a = sys.argv[sys.argv.index("--") + 1:]
ctrl = bpy.data.objects["mateo_ctrl"]; game = bpy.data.objects["mateo_rig"]
names = [b.name for b in ctrl.pose.bones if b.name.startswith("tail_") and not b.name.startswith(("ORG", "DEF", "MCH"))]
rest = {n: (game.matrix_world @ game.pose.bones[n].matrix).copy() for n in game.pose.bones.keys() if n.startswith("tail_")}
for n in names:
    pb = ctrl.pose.bones[n]; pb.rotation_mode = "QUATERNION"; pb.rotation_quaternion = Quaternion((1, 0, 0), math.radians(15))
bpy.context.view_layer.update()
tip0 = rest["tail_08"] @ Vector((0, game.data.bones["tail_08"].length, 0)); tip1 = game.matrix_world @ game.pose.bones["tail_08"].matrix @ Vector((0, game.data.bones["tail_08"].length, 0))
others = max((game.pose.bones[n].matrix - game.data.bones[n].matrix_local).to_translation().length for n in game.pose.bones.keys() if not n.startswith("tail_"))
r = {"tail_controls": names, "tip_moved_mm": round((tip1 - tip0).length * 1000, 1), "non_tail_bones_moved_m": others}
json.dump(r, open(a[0], "w"), indent=1); print("TAILFK", r)
sc = bpy.context.scene; sc.render.engine = "BLENDER_WORKBENCH"; sh = sc.display.shading; sh.light = "STUDIO"; sh.color_type = "SINGLE"; sh.single_color = (0.75, 0.75, 0.75)
sh.background_type = "VIEWPORT"; sh.background_color = (0.4, 0.4, 0.42); ctrl.hide_render = True
cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam; sc.render.resolution_x = 500; sc.render.resolution_y = 600
c = Vector((0.1, 0.1, 1.0)); cam.location = c + Vector((1, 1.6, 0.3)).normalized() * 2.2; cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
sc.render.filepath = a[1] + "_tailfk.png"; bpy.ops.render.render(write_still=True)
