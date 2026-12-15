#!/usr/bin/env bash
# vampwarrior face v3 (authored route) runner. Every Blender job is small and runs under the heavy-job lock.
#   bash vampwarrior_face_run.sh <tag> [steps]     steps default: "mpfb build uv paint rig render"
#   e.g. STEPS="mpfb build rig clay" for a fast clay check (no paint: flat skin)
set -e
I="$(cd "$(dirname "$0")" && pwd)"
B="/c/Program Files/Blender Foundation/Blender 5.0/blender.exe"
PY="$I/../../../service/.venv/Scripts/python.exe"
O="$(cd "$I/../design/reference/vampwarrior" && pwd)/face_v3"
W="$O/work"; R="$O/renders/$1"
TAG="$1"; STEPS="${2:-mpfb build uv paint rig render}"
LOCK=("$PY" "$I/heavy_lock.py" --)
mkdir -p "$W" "$R"
has() { [[ " $STEPS " == *" $1 "* ]]; }
has mpfb   && "${LOCK[@]}" "$B" -b --factory-startup --python-exit-code 1 --python "$I/vampwarrior_face_mpfb.py" -- "$TAG" > "$W/log_mpfb_$TAG.txt" 2>&1
has build  && "$PY" "$I/vampwarrior_face_build.py" "$TAG" > "$W/log_build_$TAG.txt" 2>&1
has uv     && "${LOCK[@]}" "$B" -b --factory-startup --python-exit-code 1 --python "$I/vampwarrior_face_uv.py" -- "$TAG" > "$W/log_uv_$TAG.txt" 2>&1
has paint  && "$PY" "$I/vampwarrior_face_paint.py" "$TAG" > "$W/log_paint_$TAG.txt" 2>&1
has rig    && "${LOCK[@]}" "$B" -b --factory-startup --python-exit-code 1 --python "$I/vampwarrior_face_rig.py" -- "$TAG" > "$W/log_rig_$TAG.txt" 2>&1
has clay   && "${LOCK[@]}" "$B" -b "$W/${TAG}_rigged.blend" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_face_render.py" -- "$R" "$TAG" clay 700 > "$W/log_render_$TAG.txt" 2>&1
has render && "${LOCK[@]}" "$B" -b "$W/${TAG}_rigged.blend" --factory-startup --python-exit-code 1 --python "$I/vampwarrior_face_render.py" -- "$R" "$TAG" all 900 > "$W/log_render_$TAG.txt" 2>&1
grep -h -E "^(MPFB|BUILD|PAINT|UV|TESTS|RIG)" "$W"/log_*_"$TAG".txt | cut -c1-900
echo "RUN $TAG done"
