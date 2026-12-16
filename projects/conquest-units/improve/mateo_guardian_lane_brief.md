# Lane brief: Mateo (Guardian armour) assembly v1 — route A "lighter finish" (2026-12-15)

You are a background build lane for `projects/conquest-units` (repo root `C:\Users\kenne\OneDrive\Desktop\git\forge`).
Goal of THIS lane: one assembled, un-rigged Guardian master, gated and reviewed, then STOP and report. No rigging.

## Hard rules (verbatim from the artist / project; break none)
- NEVER open a window or app. Blender `-b` only: `"/c/Program Files/Blender Foundation/Blender 5.0/blender.exe" -b ...`.
- Astra (art review, gpt-6.3-astra) always with `--ignore-user-config`:
  `"/c/Program Files/WindowsApps/OpenAI.Codex_26.1212.4238.0_x64__2p2nqsd0c76g0/app/resources/codex.exe" exec --ignore-user-config -m gpt-6.3-astra -s read-only -C "C:/Users/kenne/OneDrive/Desktop/git/forge" -i <img> ... -o <out.md> - < brief.txt > log 2>&1`
- Commit nothing; never stash, reset or switch branches. Do not spawn agents.
- Write only under `design/reference/mateo_guardian/assembly_v1/` (new scripts there too). Read anything; never edit
  `design/reference/mateo_civilian/**`, `design/astra/**`, `design/reference/vampwarrior/**`, or other units' files.
  Shared tools in `improve/` may be READ and run, not edited.
- Judge looks with `improve/astra_lookdev.py` renders (never Workbench).
- Python with PIL/numpy: `C:/Users/kenne/OneDrive/Desktop/git/forge/service/.venv/Scripts/python.exe -P`.
- Commands likely over ~2 minutes: run them and wait; keep logs next to outputs.
- Preview budget: about 3 full builds; iterate on cheap probes (single renders, numbers) first.
- Approved civilian Mateo assets are LOCKED: never edit the face, head or hair geometry (the Guardian uses COPIES).
  Pixal3D meshes get a LIGHT touch: never symmetrise or re-sculpt the face.

## Spec
- Sheet (the spec): `design/reference/mateo_guardian-character-sheet.png` (front, side facing image-left, back);
  single views `design/reference/guardians_of_mexico/mateo_guardian/sheet_v1/guardian_{front,side_left,back}.png`;
  artist's original design `design/reference/guardians_of_mexico/mateo_guardian/sheet_v1/ref_panel_4.png`.
- Binding reading: `design/review-log.md`, section "NEW UNIT: Mateo (Guardian armour)" (read it).
- Intake / proxy: `design/reference/mateo_guardian/intake.json`, `proxy/` (reliable, IoU 0.92).
- Body master pick: `design/reference/mateo_guardian/master_v1/guardian_master_s11.blend` (raw Pixal3D, uniformly
  scaled so TOTAL height incl. the helm ears = 1.60 m: WRONG scale, see step 1). Astra's audit:
  `master_v1/astra_seeds.md` (read it).
- Artist decision: route A = "lighter finish": keep s11's armour shapes; fix colour/texture; civilian head + hair under a
  separate helm; rebuild the tail; gloves from Mateo's civilian hands. (Route B = chest/pauldron rebuild: NOT now.)

## Civilian Mateo (the same boy; the Guardian MUST fit his skeleton)
- Rigged civilian: `design/reference/mateo_civilian/rig_v1/mateo_rig_v2.blend`: armature `mateo_rig` (UE bone names,
  -Y forward, Z up, soles z=0, character left = +X), meshes `mt_body` (clothes body), `mt_head`, `mt_hair`, `mt_hair_cap`.
- How the civilian was assembled (read for the method, reuse ideas): `design/reference/mateo_civilian/assembly_v1/assemble.py`
  (head placed by sheet landmarks, neck tapered into the collar, the body's own head/neck cut), `skin_match.py`.
- The head mesh is an open-seam soup (fine for rendering; Line Art can't ink it, the toon look inks it from a mask).
- Headpiece prop (same story object, the helm grows from it): `improve/prop_headpiece.py` — its band-loop fit around
  head + hair (radial fit, dilate + smooth) is a good starting point for a brow band; reuse the method, don't edit it.

## Steps
1. Scale + align the s11 body to Mateo: match joint landmarks (shoulder, elbow, wrist, hip, knee, ankle heights and
   widths; measure on s11 from silhouettes / cross-sections, on Mateo from `mateo_rig`'s bones) with ONE uniform scale +
   translation (report the residuals per joint; if a non-uniform fix > 3 % would be needed, report it, don't do it).
2. Cut s11's head above the collar, its mitten hands at the vambrace cuff, and its tail (keep everything else).
3. Head: COPIES of `mt_head`, `mt_hair`, `mt_hair_cap` at their rig-v2 positions (same skeleton = same place). The
   neck meets s11's high collar (hide the seam inside the collar like the civilian assembly).
4. Helm, as separate mesh object(s) around the head, matching the sheet: gold brow plate with an emerald/turquoise
   forehead gem; black mask band across the eyes with eye openings; glowing jade eye lenses in the openings as their own
   object + emissive material `guardian_eye_glow` (strength keyable; the eyes must read as solid glowing green); gold
   cheek guards as drawn; two upright gold jaguar ears with dark inner ears; round gold+turquoise ear discs; the
   turquoise feather crest on HIS LEFT (+X) side only, sweeping up and back; the gold band round the back of the head
   with the diamond gem. Method is your call (procedural, cut + clean from s11's head, or Pixal3D head-only from
   Astra-drawn refs); clean, inkable, closed or solidified shells; nothing poking through the face. Hair COPY faces that
   are completely hidden inside the helm may be deleted in the copy (report how many); never move hair verts.
5. Tail: a new clean mesh (tapered tube with a pointed tip) on the sheet's curve: from the lower back (pelvis /
   spine_01 height), curling up beside his left shoulder to above shoulder height; saturated jade green (not mint),
   smooth, quads, a few edge loops along its length for a bone chain; name `gd_tail`.
6. Gloves: from the civilian hands (the hand region of `mt_body`, copied), black glove material, joined/overlapped
   under s11's vambrace cuffs so no gap shows; name `gd_gloves`.
7. Colour: correct s11's texture toward the sheet (deep petroleum teal armour, warm gold, saturated emerald gems and
   jewel, black gloves, jade tail); sample target colours from the sheet's surfaces. `improve/humanoid_palette.py` shows
   one way (region + colour-window Lab remap); write your own script in assembly_v1/ if easier.
8. Light geometry cleanup only where cheap and safe (stray spikes, holes). No re-sculpting.

## Gate before reporting
- Renders: `blender -b <asm.blend> --python improve/astra_lookdev.py -- <assembly_v1/lookdev> <tag> studio,clay`
  plus a sheet-vs-model panel (front / side / back at the sheet's framing) and a head close-up.
- Fit check numbers: per-joint residuals vs `mateo_rig`; no s11 geometry intersecting the civilian head; helm clearance.
- Astra review (≤ 3 rounds): the assembly vs the sheet + panel 4, defects worst first, BLOCKER / FIX / NIT, and
  "READY TO SHOW: YES/NO". Fix BLOCKERs and FIXes you can before reporting.
- Deliverables in `design/reference/mateo_guardian/assembly_v1/`: `guardian_asm_v1.blend` (objects: gd_body, gd_gloves,
  gd_tail, gd_helm*, gd_eyes, gd_head, gd_hair, gd_hair_cap; materials named), the scripts, the renders,
  `mateo_guardian_asm_v1_show.png` (sheet | model front / q34 / back / head close-up), `REPORT.md`.

## Report (your final message, short)
What was built and how; the fit residuals; Astra's verdict + remaining defects; every deviation from the sheet; anything
the artist must decide. STOP there (no rigging).
