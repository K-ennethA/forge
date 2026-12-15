# Exp 2: front tabard albedo, 2026-12-14

**Result: candidate B (`candB/cand.blend`) passes. Astra chose it blind ("Ship Y"), and Claude agrees.**

- The edit masks the body base colour to the tabard only. Its median albedo goes from 122,15,26 to 52,17,21, with value at the sheet's 0.20 and saturation 0.87 → 0.66.
- Measured, in render:
  - display luminance −20% to −31%; saturation −41% to −52%;
  - the unlit change outside the tabard footprint is exactly 0 in all 8 views;
  - no halos or leftover scarlet (2× close-up);
  - the folds stay readable under the game rig.
- Candidate A (the sheet's exact colour, 52,36,38) was rejected. It reads dusty mauve next to the still-saturated cape lining, and disappears at Conquest size.
- Astra's −35..45% luminance target was an estimate. The sheet's burgundy has about the same linear luminance as the old scarlet: the visible difference is chroma.
- Locked source `v10b_finish/final/vampwarrior_v10b_master.blend` was untouched (sha256 checked before and after).
- PROMOTED 2026-12-14 (the artist: "Yes, promote B") into the master + Conquest blends; see v10b_finish/final/PROMOTED-2026-12-14-tabard.md.
- NOT done (superseded, see above):
  - promoting B to the master (waiting on the artist's approval);
  - the same edit on the Conquest LOD blend.
- Next, per Astra: Exp 3, cape-lining saturation only, against the B baseline.

Scripts:
- `improve/astra_exp2_tabard.py <out> 0.427 0.755`
- `improve/astra_lookdev.py`
- `improve/astra_exp2_measure.py`
- `improve/astra_compare_compose.py`
