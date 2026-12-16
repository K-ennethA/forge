#!/bin/bash
# toon renders of the three g1 clips -> post -> 3-loop MP4s (cwd rig_v1)
B="/c/Program Files/Blender Foundation/Blender 5.0/blender.exe"; PY=C:/Users/kenne/OneDrive/Desktop/git/forge/service/.venv/Scripts/python.exe
W="$(pwd -W)"
for spec in "idle_v5_g1 f34,side" "walk_v3_g1 f34,side,front" "run_v5_g1 f34,side"; do
  set -- $spec; c=$1; v=$2
  "$B" -b toon/guardian_toon_rig_v1.blend --python clips/toon_clip_render.py -- "$W/clips/work/$c.npz" "$W/clips/renders/$c" $v 720 > clips/log_render_$c.txt 2>&1
  for vv in ${v//,/ }; do
    D=clips/renders/$c/$vv
    $PY -P ../../../../improve/humanoid_toon_post.py toon/style_guardian_rig.json $(ls $D/f????.png) > /dev/null
    n=$(ls $D/f????_post.png | wc -l); mkdir -p $D/loop3; k=0
    for rep in 1 2 3; do for f in $(ls $D/f????_post.png); do cp $f $D/loop3/l$(printf %04d $k).png; k=$((k+1)); done; done
    "$B" -b --python ../../../../improve/frames_to_video.py -- "$W/$D/loop3" l "$W/clips/renders/${c}_${vv}.mp4" 30 > /dev/null 2>&1
    rm -rf $D/loop3; echo "MP4 $c $vv $n"
  done
done
echo RENDER_ALL_DONE
