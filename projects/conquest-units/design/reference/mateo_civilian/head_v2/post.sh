#!/bin/bash
# glb -> blend (0.30 m) -> astra_lookdev (studio, clay) per seed, then the contact sheet
B="C:/Program Files/Blender Foundation/Blender 5.0/blender.exe"; R="C:/Users/kenne/OneDrive/Desktop/git/forge"
D="$R/projects/conquest-units/design/reference/mateo_civilian/head_v2"; PY="$R/service/.venv/Scripts/python.exe"
for s in "$@"; do
  "$B" -b --factory-startup --python "$D/../master_v1/glb_to_blend.py" -- "$D/mateo_head2_s$s.glb" "$D/mateo_head2_s$s.blend" 0.30 > "$D/log_blend_s$s.txt" 2>&1
  "$B" -b "$D/mateo_head2_s$s.blend" --python "$R/projects/conquest-units/improve/astra_lookdev.py" -- "$D/lookdev" "g$s" studio,clay > "$D/log_lookdev_s$s.txt" 2>&1
  echo "seed $s done"
done
