#!/bin/sh
# Guardian assembly v1 full chain (blender -b only). Run from assembly_v1/.
set -e
B="/c/Program Files/Blender Foundation/Blender 5.0/blender.exe"; PY=/c/Users/kenne/OneDrive/Desktop/git/forge/service/.venv/Scripts/python.exe
W="$(cygpath -w $PWD)"; RIG="$(cygpath -w $PWD/../../mateo_civilian/rig_v1/mateo_rig_v2.blend)"
[ "$1" = "palette" ] && $PY -P palette.py
"$B" -b ../master_v1/guardian_master_s11.blend --python asm_body.py -- "$RIG" "$W\\asm_stage1.blend" > log_asm_body.txt 2>&1
"$B" -b asm_stage1.blend --python helm.py -- "$W\\asm_stage2.blend" > log_helm.txt 2>&1
"$B" -b asm_stage2.blend --python tail.py -- "$W\\asm_stage3.blend" > log_tail.txt 2>&1
"$B" -b asm_stage3.blend --python finalize.py -- "$W\\guardian_asm_v1.blend" > log_finalize.txt 2>&1
grep -h -E "^(ASM|HELM|TAIL|FINAL)|Error|Traceback" log_asm_body.txt log_helm.txt log_tail.txt log_finalize.txt | cut -c1-300
