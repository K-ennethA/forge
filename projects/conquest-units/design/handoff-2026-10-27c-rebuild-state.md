# Handoff: the Vampire Warrior rebuild state, 2026-10-27 (c), PAUSED by the artist

Session 3b68c830. This supersedes 10-27b for direction; 10-27b is still the background (the quality bar, the earlier failures).

## Artist decisions this session (verbatim where quoted)

1. "the previews shown all look better than our final result why are we making the initial model worse": keep the RAW generator look. No voxel remesh, no template wrap, no regeneration of approved parts. Compare every finished build against the raw part.
2. "lets no to do blink and jaw for now, sacrifice the movement for visual improvements ... the only movements and animations we want are similar to marvel rivals or league characters jumping, swinging a sword, etc". So heads are LOOK-ONLY, rigid on the head bone, with no face rig.
3. The body master is the separate-part A-pose body + cape: "then body and cape look fine for now".
4. The look-only head: "yes good for now".

## LOCKED (committed + pushed, origin + backup)

| part | where | commit |
|---|---|---|
| Body + cape master (Pixal3D from A-pose part sheets, seed 7) | `design/reference/vampwarrior/parts_v1/` (LOCKED.md) | 9a97227 |
| Look-only head (raw head7 decimated, texture cleaned; master 50,103 tris / Conquest 12,025) | `design/reference/vampwarrior/rawhead_v1/` (LOCKED.md) | c93e4bf |
| Docs + s7 / v6 refs | | 6f825ee |

## IN PROGRESS when paused: v10 light finish of the body + cape (uncommitted)

Scripts: `improve/vampwarrior_v10_*.py` (runner `vampwarrior_v10_run.py`). Outputs: `design/reference/vampwarrior/v10_finish/` (`digest.json` has the input hashes, all matching LOCKED.md).

- DONE:
  - `clean/` holds the body + cape with the hidden inner walls dropped and verified against the raw (`verify_*`);
  - the head join (`vampwarrior_v10_headjoin.py`, `headplace.py`), with neck comparisons `clean/neck_cmp*.png`.
- PARTIAL:
  - the cape-shoulder push (`capepush.py`): the agent was rewriting its loop ("a fixed direction field and exact exit distances") when stopped. Re-verify it: 0 cape verts inside the body at rest.
  - the decimation sweep (`sweep/body_t{25k,35k,50k,100k}.glb`): pick the tri count where the look is unchanged at a close 3/4 camera.
- NOT DONE:
  - finger separation: SKIPPED by the artist ("yes lets skip it aside from what yo called out"). Only check that the right thumb is free for the hilt wrap; separate the thumb alone if it is fused;
  - the Conquest LODs;
  - the final assembled renders, raw vs finished;
  - the Codex review.
- Success criteria (from the brief):
  - Codex finds no region worse than raw;
  - 0 cape-in-body verts at rest;
  - no visible holes;
  - no visible neck step / gap.

## UPDATE, end of session (PAUSED again by the artist)

- **The v10b neck + skin fix** (`v10b_finish/`, `rawhead_v1b/`, scripts `improve/vampwarrior_v10b_*`):
  - the neck geometry is fixed: no step or notches in clay; face byte-identical;
  - the body skin texture is recoloured to the head's tone.
  - STILL VISIBLE:
    - a tone line across the textured neck (the body's painted neck shadow is ~14 % darker);
    - pale head-skin wedges beside the collar straps;
    - the thighs render ~15-20 % darker than the face (a material difference).
  - The proposed fix (NOT yet approved): lift the neck shadow; hide / darken the head's neck behind the straps; match the body skin material to the head's.
- **The hair v1** (`hair_v1/`, scripts `improve/vampwarrior_hair_*`): generated as its own part (Pixal3D, round 3 seed 56), fitted to the locked head; master 63k / Conquest 12.8k tris. Codex FAILED it as a finished look:
  - dark jagged gaps at the temples;
  - thick front locks;
  - shredded back tips;
  - the back too short (hips, not mid-thigh).
  - The artist has not approved / rejected it. NO sway groups yet (the artist: check the look on the model before sway).
- **THE ARTIST HAND-EDITED THE HAIR PLACEMENT in Blender** and SAVED it into `v10b_finish/final/vampwarrior_v10b_master.blend` (22:52; the previous version is the `.blend1` backup from 22:09). The artist: "i made edits to it for placement, lets keep it as is for now".
  - That blend (body + cape + head v1b + the `hair_v1` collection with `vw_hair` / `vw_hair_cap`) is now the SOURCE OF TRUTH for the hair placement.
  - Never re-run the hair or v10b runners over it.
  - Read the hair transforms / edits from it before any further hair work.

## Next (after the artist resumes)

1. Finish v10 (above). Show the assembled body + cape + head vs raw.
2. The rig:
   - a game skeleton;
   - the sword held in the hand (a hand / weapon constraint, not the chest bone);
   - cape bone chains;
   - a deformation proof on jumps, sword swings, spell casts and runs;
   - rigid / near-rigid armour plates.
3. Hair: separate locks with sway chains (hairkit extraction from wren / elias; targets `head_graft/head7_B_render/hair_*.png`).
4. Then the per-game exports (Dungeon Diver master, Conquest LOD).

## Parked / superseded (uncommitted, kept for reference)

- v8 MPFB body (`v8_forms/`, `vampwarrior_v8_*`): a clean deformable base, but the armour read as a catsuit.
- v9 authored armour proof (`v9_armour_proof/`, `vampwarrior_v9_armour*`): crisp, but not at the bar. The fallback if the generated armour fails.
- face_v3 (MPFB authored face) and hybrid v2: dropped (generic / shredded lids).
- `parts_v1` other seeds + the fallback arms-down body: local only.
- Research: `design/research/character-gen-tools-2026-10-27.md` (no generator beats Pixal3D on our sheets; testing other generators needs accounts only the artist can create).

## Housekeeping

- `C:\design\` holds about 48 stray duplicate renders written by earlier agents through relative paths. Copies exist in the repo. The artist was given `rm -rf /c/design` to run if wanted.
- Open design question: are the dark strips beside the hips hip armour or the cape's front edges?
