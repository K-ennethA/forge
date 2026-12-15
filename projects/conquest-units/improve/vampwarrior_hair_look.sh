#!/bin/bash
# vampwarrior_hair_look.sh <hair.glb> <out_dir> <title> : the hair on the assembled v10 model, review renders + sheet
U=C:/Users/kenne/OneDrive/Desktop/git/forge/projects/conquest-units
V10=$U/design/reference/vampwarrior/v10_finish/final/vampwarrior_v10_master.glb
B="/c/Program Files/Blender Foundation/Blender 5.0/blender.exe"; PY=C:/Users/kenne/OneDrive/Desktop/git/forge/service/.venv/Scripts/python.exe
G=$1; O=$2; mkdir -p $O
cat > $O/spec.json <<EOS
{"out": "$O", "res": [800, 1200], "objects": ["$V10", "$G"], "modes": ["tex", "clay"],
 "views": [{"name": "front", "az": 0, "c": [0, 0, 0.02], "ortho": 1.02}, {"name": "back", "az": 180, "c": [0, 0, 0.02], "ortho": 1.02},
           {"name": "side_left", "az": 90, "c": [0, 0.05, 0.02], "ortho": 1.02}, {"name": "q34", "az": 35, "el": 6, "c": [0, 0.02, 0.02], "ortho": 1.02},
           {"name": "head", "az": 20, "el": 4, "c": [0, -0.01, 0.43], "lens": 85, "dist": 0.55},
           {"name": "hfront", "az": 0, "c": [0, -0.01, 0.42], "ortho": 0.2}, {"name": "hside", "az": 90, "c": [0, 0.01, 0.42], "ortho": 0.2},
           {"name": "hsideR", "az": -90, "c": [0, 0.01, 0.42], "ortho": 0.2}, {"name": "hback", "az": 180, "el": 30, "c": [0, 0.0, 0.43], "ortho": 0.2},
           {"name": "upper_back", "az": 160, "el": 10, "c": [0, 0.04, 0.3], "ortho": 0.45}, {"name": "upper_front", "az": -25, "el": 5, "c": [0, -0.02, 0.32], "ortho": 0.4}]}
EOS
"$B" --background --python $U/improve/vampwarrior_hair_render.py -- $O/spec.json > $O/render_log.txt 2>&1
$PY -P $U/improve/vampwarrior_hair_review.py $O $O/review.png "$3"
cd $O; $PY -c "
from PIL import Image
fs=['hfront','hside','hsideR','hback','upper_back','upper_front']
S=Image.new('RGB',(3*600,2*600))
for k,f in enumerate(fs):
  im=Image.open('tex_'+f+'.png').convert('RGB'); im.thumbnail((600,600)); S.paste(im,((k%3)*600,(k//3)*600))
S.save('closeups.png')"
