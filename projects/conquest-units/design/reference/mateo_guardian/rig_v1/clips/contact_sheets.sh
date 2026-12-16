#!/bin/bash
# per clip/view contact sheet of 8 evenly spaced toon frames -> clips/renders/sheet_<clip>_<view>.png (cwd rig_v1)
PY=C:/Users/kenne/OneDrive/Desktop/git/forge/service/.venv/Scripts/python.exe
for D in clips/renders/*_g1/*/; do
  c=$(basename $(dirname $D)); v=$(basename $D); F=($(ls $D/f????_post.png)); n=${#F[@]}; L=""
  for k in 0 1 2 3 4 5 6 7; do L="$L ${F[$((k * n / 8))]}"; done
  $PY -P grid.py clips/renders/sheet_${c}_${v}.png 8 260 $L | sed "s/^/$c $v /"
done
