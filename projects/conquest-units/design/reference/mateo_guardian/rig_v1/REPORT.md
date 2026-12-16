# Mateo Guardian - rig v1 (2026-12-15)

Rigged on civilian Mateo's skeleton (`mateo_rig`, 49 bones, same names and rest pose) plus extra bones `tail_01..08` and `shoulder_helper_l/r` (59 bones). Nothing committed.
Fix pass 2026-12-15 (orchestrator follow-up): shoulder helpers + left pauldron cut free, glove wrist band, 20k game helm.

## Built
- **Repose** (`repose.py`, `guardian_master_rest.blend`): the assembly was posed onto Mateo's rest with a temporary skeleton, then applied. The arms rotated 6-7 deg and the legs 1-1.5 deg; gloves and hands stayed put (hand part moved 1.1 mm or less).
  - Residual per joint, Guardian vs civilian, both fitted the same way: elbow 3.1 mm (was 25.3), knee 0.7 (14.0), hip 2.1 (10.7), shoulder 6.1 (5.6), ankle 6.3 (14.0). Wrist and hand are Mateo's own.
  - Shoulder and ankle are over the 5 mm target because the garments differ (pauldron vs hoodie, boot vs sneaker), not because of pose.
- **Game body** (`gm_export.py` / MeshLab `s1m_decimate` / `gm_import.py`): suit 26,999 + collar 3,376 = **30,375 tris**, sharp edges at 60 deg.
- **Game helm** (`helm_export.py` / civilian `s1m_decimate` / `helm_import.py`): **19,999 tris** (master keeps the 107,360-tri helm).
  - The helm is 22 closed pieces layered on each other with 6 flat materials and no UVs. Each face's material is carried through MeshLab as a constant UV.
  - 8,799 faces hidden under other pieces (the band under the insets/mask, within 2 mm along the normal) are culled before decimation.
  - Shading: custom normals taken from the full-res helm, same material only. A plain nearest-face transfer pulled normals off the piece underneath (speckles); a free collapse without culling gave wavy inset borders.
  - Look-dev (studio, 8 views): helm-only change vs the full helm, mean **0.22/255** (fg 0.96). Whole game model vs master 1.27/255 (body alone was 1.06). In the toon look it is indistinguishable (`work/qc/toon_helm.png`).
  - Whole game model: **97,288 tris** (body 30,375, helm 19,999, head 16,000, hair 15,069, eyes 8,380, crest 3,528, cap 2,000, tail 1,056, gloves 881).
  - Look-dev (studio, 8 views) vs the full-res master: mean diff **1.06/255** (foreground 4.9, worst view dd_close 2.5). The 40k option measured 0.84.
- **Skin** (`build_rig.py` + `build_v1.json`, kit config `rig_config_g1.json` = civilian v2 minus hood):
  - head, cap and hair use the civilian weights; gloves use the civilian hand weights (surface interpolation plus a **20-iteration** smooth over the wrist band, z >= 0.77); helm, eyes and crest are 100% head.
  - Armour zones: vambrace on lowerarm / twist (the rim rides the forearm, the glove takes the hand), knee guard 50/50 calf / thigh.
  - **Pauldrons**: each is a rigid shell on a new `shoulder_helper_l/r`. The helper sits at the upperarm head, is parented to the clavicle and uses COPY_ROTATION of the upperarm, LOCAL/LOCAL, influence 0.65 (built like the hip helpers; bake on export). The shell is fully on the helper within 10 mm, fading back to the suit weights by 50 mm.
  - **Left pauldron cut free** (`split_fused`): it was fused to the chest by a 36-edge bridge. 857 faces matching the mirrored right shell within 12 mm were separated along that border (41 duplicated verts, 0 vertex moves, no visible seam at rest) and weighted like the right one.
  - Maximum 4 influences, 0 unweighted verts, rest mesh error 1.8e-7 m.
- **Tail**: 8 bones (79 mm each, 0.715 m total), parent **spine_01**. The root ring follows the back surface it grows out of (`tail_root_from_body`, s 0.06-0.18).
- **Control rig** (`ctrl/guardian_ctrl_v1.blend`): 271 bones, 55 driven. Tail FK: 8 controls, tip moves 144 mm, other bones unaffected (1e-6).
  - Tests match the civilian: crouch plant 0.05 mm, punch reach 0.02 mm, bake bone error 4.5e-5, mesh error 2.9 um.
- **Clips** (`clips/work/{idle_v5,walk_v3,run_v5}_g1.npz/json`, `sec_config_g1.json`):
  - Body bones max diff **0.0** vs locked; pelvis 0.0; hair is identical to the locked civilian secondary; chain seam 0 deg; loops close (periodic residual 0).
  - Tail: memory 0.5 at the root to 0.005 at the tip, damp 0.05, body caps. Tip swing idle 59 / walk 104 / run 138 mm.

## Gate
- **Joint audit** (`audit/v1_*`, markers and ROM, front and side) was done before clips. ROM sheet: `rom_sheet_v1.png`.
- **Metrics vs civilian v2b** (`metrics_v1_vs_civ.json`): mostly better.
  - Wrist flex 60: **0 mm2** (was 501; the glove's crushed wrist triangles are gone). Arm forward 90: 0.83x.
  - Still flagged: **shoulder raise 80, 2.82x** (3,246 vs 1,152 mm2) and **back 40, 1.46x** (486 vs 333 mm2). Both are in the armpit / back-of-shoulder suit, not the shell. Stiffer and softer variants measured 2.8-6.6x (`work/metrics_probe_*`).
  - Neck turn: head-copy collision 1,140 vs 922 mm2, hidden inside the collar.
- **Armour** (`armour_check.py` -> `armour_v1.json`):
  - The game helm never enters the collar: 0 sampled points inside at nod +-30, turn +-60 and the combined poses; minimum distance 25.7 mm.
  - No glove cuff gap: vambrace rim to glove 8-20 mm at flex, extension and twist vs 12 mm at rest. Close-ups show no opening (`armour_closeups_v1.png`).
  - The ragged vambrace rim teeth are the approved sculpt's: closed shell, identical at rest, they don't deform. Neither weights nor a solidify can remove them.
  - Knee guard at knee 120: 0 mm penetration (was 28 mm before the 50/50 mix).
  - Pauldrons: at most 5 verts of the inner lip go 8-12.5 mm under the suit at arm forward / raise / back (was 15.3 mm). The lip is hidden in the close-ups. Other shells: single verts, 5.5-10 mm.
  - The collar's own number counts verts hidden inside the suit's neck stub; it does not reflect the visible collar.
- **Tail clearance** (`clips/tail_clearance.py`, all frames): body minimum **2.1 mm**, the same as at rest where the tail grows out of the back, so it never goes inside. Gloves 136 mm or more; helm, crest, head and hair 128 mm or more.
- **Renders** (locked toon look, `toon/style_guardian_rig.json` = assembly style):
  - Clips: `clips/renders/idle_v5_g1_{f34,side}.mp4`, `walk_v3_g1_{f34,side,front}.mp4`, `run_v5_g1_{f34,side}.mp4` (3 loops each), with contact sheets `clips/renders/sheet_*.png`.
  - Control-rig sheet: `ctrl/ctrl_v1_sheet.png`. Armour close-ups (both shoulders, wrists, knee): `armour_closeups_v1.png`. Overview: `mateo_guardian_rig_v1_show.png`.
- **Astra** (`astra/r1.md`..`r3.md`), 3 rounds. Round 3 (fix pass, previous pauldron fade) verdict: **READY TO SHOW: NO**, with **no blockers** and one FIX left.
  - Round 3 confirmed: wrist fixed, the helm reads the same, the right shoulder is clean.
  - Round 3 FIX: the left pauldron's lower front edge sank into the chest at arm forward 90.
  - After round 3: the shell's full-weight band was widened 6 -> 10 mm and the fade 40 -> 50 mm. Penetration dropped 15.3 -> 12.5 mm, forward 90 went 0.87 -> 0.83x and raise 80 2.93 -> 2.82x, and the edge reads continuous in the close-ups.
  - That last change was **not re-reviewed by Astra** (round budget used); it was checked with numbers and close-ups only.
  - Remaining NITs: the raised pauldron crowds the collar side, slight pinch under the knee guard at 120 deg, and the tail keeps its hook shape in the run.
  - Fixed after round 1: stiff tail (swing x3), knee guard folding in, wrist gap (measured: none), helm/collar clearance (measured: clear).

## Deviations
- The tail is parented to **spine_01**, not pelvis. With the pelvis parent the root ring sank 29 mm into the back in the run; with spine_01 it stays clear.
- Extra bones beyond the 49: `tail_01..08` (brief) and `shoulder_helper_l/r` (fix pass). The 49 Mateo bones, their rest pose and the locked clips are unchanged (body max diff 0.0).
- Left pauldron topology: separated from the chest along its border (duplicated border verts only).
- Shared tools: **none changed**.

## Artist decisions
1. The boot is about 1.6 cm shorter than the sneaker (left as is).
2. Game body at 27k suit (left as is).
3. Game helm at 20k (chosen) vs 16k (similar look, slightly wavier inset edges).
