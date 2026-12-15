#!/usr/bin/env bash
# vampwarrior v9 ARMOUR PROOF runner: starts from the LOCKED v8 outputs (v8_forms/vampwarrior_v8_forms.blend +
# work/body.npz) and swaps only the proof pieces (bodice + gem, gauntlets, boots + knee plates) for authored
# hard-surface plates. Every Blender job under the heavy-job lock. Outputs: design/reference/vampwarrior/v9_armour_proof/
#   bash vampwarrior_v9_armour_run.sh                       (all steps)
#   STEPS="build close" bash vampwarrior_v9_armour_run.sh   (a subset: build close v8close render deform poses compose)
# The full-view renders and the deformation test reuse the v8 scripts UNCHANGED (vampwarrior_v8_render.py /
# vampwarrior_v8_deform.py) on the v9 blend, so the numbers compare 1:1 with vampwarrior_v8_deform.json.
set -e
I="$(cd "$(dirname "$0")" && pwd)"
B="/c/Program Files/Blender Foundation/Blender 5.0/blender.exe"
PY="$I/../../../service/.venv/Scripts/python.exe"
O="$(cd "$I/../design/reference/vampwarrior" && pwd)/v9_armour_proof"
V8B="$I/../design/reference/vampwarrior/v8_forms/vampwarrior_v8_forms.blend"
STEPS="${STEPS:-build close v8close render deform poses compose}"
LOCK=("$PY" "$I/heavy_lock.py" --)
mkdir -p "$O/work" "$O/renders/close" "$O/renders/v8close" "$O/renders/deform" "$O/renders/poses"
W() { cygpath -w "$1"; }                  # Blender resolves render paths natively: hand it Windows paths
has() { [[ " $STEPS " == *" $1 "* ]]; }
BL="$O/vampwarrior_v9_armour.blend"
has build && "${LOCK[@]}" "$B" -b "$V8B" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v9_armour.py" > "$O/work/log_build.txt" 2>&1
has close && "${LOCK[@]}" "$B" -b "$BL" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v9_armour_closeup.py" -- "$(W "$O/renders/close")\\v9" 800 > "$O/work/log_close.txt" 2>&1
has v8close && "${LOCK[@]}" "$B" -b "$V8B" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v9_armour_closeup.py" -- "$(W "$O/renders/v8close")\\v8" 800 > "$O/work/log_close_v8.txt" 2>&1
if has render; then
  "${LOCK[@]}" "$B" -b "$BL" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v8_render.py" -- "$(W "$O/renders")\\v9" clay front,side,back,q34 1200 > "$O/work/log_render_clay.txt" 2>&1
  "${LOCK[@]}" "$B" -b "$BL" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v8_render.py" -- "$(W "$O/renders")\\v9" flat front,side,back,q34 1200 > "$O/work/log_render_flat.txt" 2>&1
  "${LOCK[@]}" "$B" -b "$BL" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v8_render.py" -- "$(W "$O/renders")\\v9" wire front,q34 1600 > "$O/work/log_render_wire.txt" 2>&1
fi
if has deform; then
  "${LOCK[@]}" "$B" -b "$BL" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v8_deform.py" -- "$(W "$O/renders/deform")" > "$O/work/log_deform.txt" 2>&1
  cp "$O/renders/deform/deform_report.json" "$O/vampwarrior_v9_deform.json"
fi
if has poses; then
  for P in elbow_120 spell_thrust wrist_twist_60 run_knee_90 arms_overhead torso_twist_30; do
    "${LOCK[@]}" "$B" -b "$BL" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v9_armour_closeup.py" -- "$(W "$O/renders/poses")\\v9" 700 $P >> "$O/work/log_poses.txt" 2>&1
    "${LOCK[@]}" "$B" -b "$V8B" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_v9_armour_closeup.py" -- "$(W "$O/renders/poses")\\v8" 700 $P >> "$O/work/log_poses.txt" 2>&1
  done
fi
has compose && "$PY" "$I/vampwarrior_v9_armour_compose.py" > "$O/work/log_compose.txt" 2>&1
grep -h -E "^(V9|POSE|COMPOSE)" "$O"/work/log_*.txt | cut -c1-400
echo "RUN done"
