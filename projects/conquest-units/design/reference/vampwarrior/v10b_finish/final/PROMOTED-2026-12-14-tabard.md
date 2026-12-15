# Promoted 2026-12-14: tabard burgundy (Astra exp 2, candidate B), artist-approved ("Yes, promote B")

- `vampwarrior_v10b_master.blend` and `vampwarrior_v10b_conquest.blend` now use the body base colour `vampwarrior_body_basecolor_v10b_tabard`, packed. Only the front tabard texels changed: 294,746 texels, from 122,15,26 to 52,17,21 (median).
- Verified by fingerprint (`improve/astra_blend_fingerprint.py`):
  - in both blends, the only difference is vw_body's Base Color image;
  - the vertices, UVs, transforms, other objects and the artist's hair placement are identical;
  - the new master equals the reviewed `design/astra/exp2_tabard/candB/cand.blend`.
- Backups taken before promotion:
  - `vampwarrior_v10b_master.pre_tabard_20261214.blend` (sha256 2cca89e1…);
  - `vampwarrior_v10b_conquest.pre_tabard_20261214.blend` (8819b98d…).
- STALE: `vampwarrior_v10b_master.glb` / `vampwarrior_v10b_conquest.glb` (Oct 27) still carry the old texture, and the master GLB predates the artist's hair edits. Re-export at the per-game export stage.
- Evidence:
  - `design/astra/exp2_tabard/` (STATUS.md, compare_*.png, measure.json);
  - `conquest_promote/conquest_before_after.png`;
  - Astra's verdict is in `design/astra/astra_3_tabard_review.md`.
