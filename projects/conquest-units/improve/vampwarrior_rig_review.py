"""vampwarrior_rig_review.py (Blender) -- <blend> <out_dir> <prefix> [modes csv] : the game-mesh review cameras.
Game camera = Dungeon Diver HeroCamera (10 m spring, pitch -0.6 rad, 62 deg fov) shown at 2x zoom (lens 60 instead of ~30),
plus closer stress views. Hides any armature / empties; renders every mesh as found."""
import sys
sys.path.insert(0, "C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units/improve")
import bpy
import vampwarrior_rig_lib as L

a = sys.argv[sys.argv.index("--") + 1:]
out, prefix = a[0], a[1]
modes = a[2].split(",") if len(a) > 2 else ["eevee", "single"]
EL = 0.675   # tan(34 deg)
VIEWS = [
    {"name": "game_back", "az": 180, "el": EL, "c": [0, 0, 1.0], "dist": 10.0, "lens": 60},
    {"name": "game_front34", "az": 35, "el": EL, "c": [0, 0, 1.0], "dist": 10.0, "lens": 60},
    {"name": "game_side", "az": -100, "el": EL, "c": [0, 0, 1.0], "dist": 10.0, "lens": 60},
    {"name": "full_front", "az": 0, "el": 0.05, "c": [0, 0.05, 1.0], "dist": 6.0, "lens": 70},
    {"name": "full_back", "az": 180, "el": 0.05, "c": [0, 0.05, 1.0], "dist": 6.0, "lens": 70},
    {"name": "bust_q34", "az": 30, "el": 0.08, "c": [0, 0, 1.62], "dist": 2.0, "lens": 70},
    {"name": "hips_q34", "az": -30, "el": 0.08, "c": [0, 0.05, 1.05], "dist": 2.6, "lens": 70},
]
for o in bpy.data.objects:
    if o.type in ("ARMATURE", "EMPTY"):
        o.hide_render = True
L.render_views(VIEWS, out, prefix, modes=modes, res=(800, 800))
print("REVIEW_DONE")
