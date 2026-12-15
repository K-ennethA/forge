#!/usr/bin/env bash
# vampwarrior v8 BODY FORMS stage runner (re-runnable end to end; every Blender job under the heavy-job lock).
#   bash vampwarrior_v8_run.sh [hyb_fit.npz]      (default: head_graft/head7/hybrid/work/s3/hyb_fit.npz;
#                                                  the face agent's v2 with the same hm08 identity drops in here)
#   STEPS="body armour assemble render deform compose" bash vampwarrior_v8_run.sh   (a subset)
set -e
I="$(cd "$(dirname "$0")" && pwd)"
B="/c/Program Files/Blender Foundation/Blender 5.0/blender.exe"
PY="$I/../../../service/.venv/Scripts/python.exe"
O="$I/../design/reference/vampwarrior/v8_forms"
R="$O/renders"
HYB="${1:-}"
STEPS="${STEPS:-s7prep mpfb body armour assemble render deform compose}"
LOCK=("$PY" "$I/heavy_lock.py" --)
mkdir -p "$R" "$O/work"
has() { [[ " $STEPS " == *" $1 "* ]]; }
has s7prep   && "${LOCK[@]}" "$B" -b --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v8_s7prep.py" > "$O/work/log_s7prep.txt" 2>&1
has mpfb     && "${LOCK[@]}" "$B" -b --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v8_mpfb.py" > "$O/work/log_mpfb.txt" 2>&1
if has body; then
  if [ -n "$HYB" ]; then "$PY" -u "$I/vampwarrior_v8_body.py" --hyb "$HYB" > "$O/work/log_body.txt" 2>&1
  else "$PY" -u "$I/vampwarrior_v8_body.py" > "$O/work/log_body.txt" 2>&1; fi
fi
has armour   && "${LOCK[@]}" "$B" -b --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v8_armour.py" > "$O/work/log_armour.txt" 2>&1
has assemble && "${LOCK[@]}" "$B" -b --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v8_assemble.py" > "$O/work/log_assemble.txt" 2>&1
if has render; then
  BL="$O/vampwarrior_v8_forms.blend"
  "${LOCK[@]}" "$B" -b "$BL" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v8_render.py" -- "$R/v8" clay front,side,back,q34,neck_front,neck_side,neck_back,neck_q34 1200 > "$O/work/log_render_clay.txt" 2>&1
  "${LOCK[@]}" "$B" -b "$BL" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v8_render.py" -- "$R/v8" flat front,side,back,q34 1200 > "$O/work/log_render_flat.txt" 2>&1
  "${LOCK[@]}" "$B" -b "$BL" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v8_render.py" -- "$R/v8" wire front,q34 1600 > "$O/work/log_render_wire.txt" 2>&1
  "${LOCK[@]}" "$B" -b "$BL" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v8_render.py" -- "$R/v8_nocollar" clay neck_front,neck_side,neck_back,neck_q34 900 hide=collar,gem > "$O/work/log_render_nocollar.txt" 2>&1
fi
if has deform; then
  "${LOCK[@]}" "$B" -b "$O/vampwarrior_v8_forms.blend" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v8_deform.py" -- "$R/deform" > "$O/work/log_deform.txt" 2>&1
  cp "$R/deform/deform_report.json" "$O/vampwarrior_v8_deform.json"
fi
has compose  && "$PY" "$I/vampwarrior_v8_compose.py" > "$O/work/log_compose.txt" 2>&1
grep -h -E "^(ASSEMBLE|POSE|COMPOSE|HEAD|SKIN|FEET|TRIM)" "$O"/work/log_*.txt | cut -c1-300
echo "RUN done"
