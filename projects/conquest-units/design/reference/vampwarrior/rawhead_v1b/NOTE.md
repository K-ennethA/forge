# Vampire Warrior head v1b (2026-10-27): rawhead_v1 LOCKED + neck band blend

Made by `improve/vampwarrior_v10b_headblend.py` (run by `improve/vampwarrior_v10b_run.py`, build b3) from the LOCKED `rawhead_v1/` files, which were only read.

What changed vs LOCKED:
- Only the lower neck band moved: from the join ring (glb y -0.39) up to just below the jaw line. The band is 0.016 H tall at the front and up to 0.035 H at the back.
- The band was narrowed onto the body's own neck surface. The flare is removed, the ring meets the body's cut edge and the lowest 0.004 H follows the body's slope.
- The moves are radial and horizontal only, at most 0.0064 H (master) and 0.0058 H (Conquest).
- Normals in the band follow the deformation. The lowest 0.005 H blends to the body's smooth normal.
- Byte-identical to LOCKED: every vertex above the band (positions and normals, 0 drift), all UVs, the triangle indices, the texture, the material and the node. In the master, 2,154 of 35,264 vertices changed; in Conquest, 542 of 11,207.
- The master head was fitted to the v10 clean body (`v10_finish/clean/body_clean.glb`) and the Conquest head to the v10 LOD body (`v10_finish/final/body_t12000.glb`). Both use the placement `v10_finish/config/head_placement.json`.

| artifact | tris | sha256 (first 16) |
|---|---|---|
| vampwarrior_head_master.glb | 50,103 | d134b55580bad8c7 |
| vampwarrior_head_conquest.glb | 12,025 | 4efe31808d0abfd9 |

The reports are `headblend_*_report.json`. The neck ring is unchanged in height, so `rawhead_v1/neck_ring.json` still gives the join plane. Its x/z positions now follow the body.
