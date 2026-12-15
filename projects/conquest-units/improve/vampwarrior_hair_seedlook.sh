#!/bin/bash
# vampwarrior_hair_seedlook.sh <ver> <seed>: fit a raw Pixal3D hair seed onto the head + raw-look renders (head only) + review sheet
U=C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units
H=$U/design/reference/vampwarrior/hair_v1; V10=$U/design/reference/vampwarrior/v10_finish/final/vampwarrior_v10_master.glb
B="/c/Program Files/Blender Foundation/Blender 5.0/blender.exe"; PY=C:/Users/kenne/OneDrive/Desktop/git/forge/service/.venv/Scripts/python.exe
v=$1; s=$2; W=$H/work/$v; mkdir -p $W/s${s}_r
"$B" --background --python $U/improve/vampwarrior_hair_fit.py -- $H/raw/hair_${v}_s$s.glb $H/sheets/$v/imgreg.json $W/s$s > $H/logs/fit_${v}_s$s.txt 2>&1
cat > $W/s${s}_r/spec.json <<EOS
{"out": "$W/s${s}_r", "res": [600, 900], "objects": ["$V10", "$W/s${s}_reg.glb"], "hide": ["vw_body", "vw_cape"], "modes": ["tex", "clay"],
 "views": [{"name": "front", "az": 0, "c": [0, 0, 0.25], "ortho": 0.62}, {"name": "side_left", "az": 90, "c": [0, 0.03, 0.25], "ortho": 0.62},
           {"name": "back", "az": 180, "c": [0, 0, 0.25], "ortho": 0.62}, {"name": "q34", "az": 35, "el": 8, "c": [0, 0.01, 0.25], "ortho": 0.62},
           {"name": "head", "az": 25, "el": 5, "c": [0, -0.01, 0.43], "lens": 85, "dist": 0.75}]}
EOS
"$B" --background --python $U/improve/vampwarrior_hair_render.py -- $W/s${s}_r/spec.json > $H/logs/render_${v}_s$s.txt 2>&1
$PY -P $U/improve/vampwarrior_hair_review.py $W/s${s}_r $W/s${s}_r/sheet.png "$v s$s raw registered (head only)"
grep -E "^ITER 1" $H/logs/fit_${v}_s$s.txt
