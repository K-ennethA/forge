# Mateo Guardian - assembly v1 (un-rigged master, route A lighter finish)

Deliverable: `guardian_asm_v1.blend`. Objects: gd_body (s11 + new stand collar), gd_gloves, gd_tail, gd_helm,
gd_helm_crest, gd_eyes, gd_head, gd_hair, gd_hair_cap. Rebuild the whole chain with `./build.sh palette` (Blender -b only).
Show image: `mateo_guardian_asm_v1_show.png`. Sheet-vs-model panel: `show/a5_sheet_vs_model.png`. Look-dev renders: `lookdev/a5_*`.

## How it was built
- s11 body: one uniform scale 0.9918 about the floor + y shift +51.7 mm (`fit_scale.py`, least squares on heights). Head cut above the collar,
  mitten hands cut at the vambrace cuff, old tail removed. Palette remapped in Lab toward the sheet (`palette.py`), new MR map.
- New procedural stand collar (s11's own collar top was ragged and too tight for Mateo's neck), green front trim + V
  edges and gold back rim as on the sheet.
- Head / hair / hair cap: copies of the locked civilian meshes at rig-v2 rest. Geometry untouched except: copy neck
  below the collar pulled in (hidden inside it), 2,930 hair faces fully hidden inside the helm deleted (no hair vert moved).
- Helm (`helm.py`): every piece is a closed shell built on a smoothed radial clearance field over face + hair.
  Separate objects: gd_helm (gold plate, teal insets, front gem, mask, cheek guards, ears, ear discs, back band + gem),
  gd_eyes (lenses, material `guardian_eye_glow`, emission strength keyable), gd_helm_crest (feathers, his LEFT only).
- Tail (`tail.py`): new 12-sided quad tube, 44 edge loops, from the lower back at the belt to above his left shoulder, blunt tip.
- Gloves: the civilian's outer mitten-hand shell (copied), +1.2 mm, black, bridged into the vambrace cuffs (no gap).

## Fit numbers (`fit.json`, `gate_final.json`)
- Heights vs Mateo at s=0.9918: fingertip -0.65 cm (-1.0%), armpit -0.73 cm (-0.7%), crotch +1.65 cm (+2.3%), calf peak +1.2 cm.
- Non-uniform (NOT fixed, >3%): s11 stance is narrower - leg centres 1.4-1.8 cm closer to the midline (-16..-19%), forearm
  centre -2.4 cm (-8%), fingertip x -1.8/-2.5 cm (arms less abducted). Wrists match within a few mm.
- Intersections (triangle pairs): body-neck x head 0, helm x head 0, eyes x head 0, eyes x helm 0, crest x hair 0,
  helm x hair 52 (hair strands touching the band/plate edges), designed overlaps: crest roots in disc/band 76, gloves in cuffs 197,
  tail root in back 177.
- Helm clearance over the face: min 1.85 mm, p5 4.5 mm; 0 head verts outside the helm shells. Lens-to-skin min 0.63 mm.

## Astra (3 rounds, `astra/review_r1..r3.md`)
Round 3 verdict READY TO SHOW: NO. Its blocker (spikes at the temples / back band) was fixed after round 3: cheek guards pulled
forward off the ear, band ends tucked under the discs, back gem flattened. No 4th round was run (cap is 3).
Fixed across rounds: floating cheek guards, spiky gloves (the wrong inner hand island was used), lens colour/shape,
gem size, discs, crest, back band insets, tail thickness/tip, collar trim, darker matte mask, smoother gold.
Still open (Astra FIX/NIT, not done):
- brow plate straighter / less sculpted than the sheet; front gem bezel not pointed;
- mask lower edge lacks the angular cutaways under the lenses; cheek guards plainer than the sheet;
- ears sit on the plate with flat bases;
- suit reads lighter, bluer and more slate under studio light than the flat-shaded sheet; gold highlights are uneven
  (the painted s11 texture under the recolour);
- collar a little tall and boxy in profile.

## Deviations from the sheet
- Head, face, human ears and hair are the locked civilian ones: helm sized to his head (larger eyes), human ear visible under the disc.
- The collar is new geometry, not s11's.
- Stance and arm spread are s11's (narrower legs, arms closer in) - see the fit numbers.
- Gloves are the civilian mitten shape (sheet gloves have tapered fingertips).

## For the artist to decide
- Keep s11's narrower stance, or repose legs and arms toward Mateo's rig at rig time.
- Colour level: whether the suit should go darker or more saturated teal.
- Whether the open helm-detail FIXes above (plate sweep, bezel, mask cutaways, cheek detail) are worth another pass before rigging.
