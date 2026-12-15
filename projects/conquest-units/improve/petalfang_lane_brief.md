LANE: petalfang v1 DRAFT — new from-scratch Conquest unit from the artist's sheet (firefly pattern).

LAW (read, cite, don't re-derive): docs/lane-conventions.md (draft speed: ONE pass, render, report) ;
projects/conquest-units/design/character-style-guide.md (shared creature principles: palette regions,
determinism, probes) ; projects/conquest-units/improve/templates/new_unit/BUILD_CONTRACT.md (THE contract
your build honours so the scaffolded runner/render/compose work unchanged) ; docs/conquest-new-unit-flow.md
(smart intake -> sheet proxy -> build -> numeric gate).
HOUSE RULES: the SHEET IS THE SPEC (build only what it draws; report every deviation, never guess) ; the rest
pose is SYMMETRIC (a swung tail / staggered legs on the sheet are built mirror-symmetric and reported) ; movement
intent and in-game height are the only artist questions (clips ship as PLACEHOLDER until answered).
REFERENCE IMPLEMENTATION: improve/firefly_build.py + improve/firefly_parts.py — copy their structure, helpers
and idioms EXCEPT the bake reference (firefly bakes against smooth; you bake against FLAT, BUILD_CONTRACT step 5);
shared kits magmoo_sdf.py / palettes.py / rigkit.py / export_glb.py are READ-ONLY.
STATE: improve/petalfang_STATE.md. SPEC: design/review-log.md entry "2026-12-15 — NEW UNIT: Re-forge batch of the oldest models — Blightcap, Gem Knight, Petalfang, Vineweave (Astra sheets, artist-approved)" (artist
verbatim + binding reading). SHEET: design/reference/petalfang-character-sheet.png — LOOK AT IT (Read the image) before writing a constant;
silhouette is judged against the image, never a text transcription. MEASUREMENTS: design/reference/petalfang/
intake.json (views, axes, floor lines, half-width profiles, sampled swatches, ortho_frame, side_facing,
view_checks, palette_fallback; view_masks.png = the exact silhouettes the gate scores against) + its
intake_overlay.png. Measure anything else you need straight off the sheet pixels with PIL (service venv,
python -P) and cite view + px in the constant's comment.
INTAKE NOTES (smart intake; what was auto-chosen and what to check):
  - removed 3 framed panel(s), 55 title blob(s) and 29 rule line(s) before the split (was --region)
  - side view faces image-left (default, colour score -0.01) -> meshgen view 'left'; WEAK evidence - LOOK at the head before the proxy runs (--side-facing to set it)
  - front-vs-side height: front 3.07 u, side 3.16 u (+2.9%)
3D REFERENCE: intake.json `proxy` block - proxy unreliable, work from the sheet (mean IoU 0.75 < 0.75; side length off by +10.3%) (mean IoU 0.75, side length +10.3%, sha 07e32d5f, seed 56); panel: design/reference/petalfang/proxy/petalfang_proxy_vs_sheet.png
  When the proxy gate PASSED: take every DEPTH the sheet cannot give (body / head / neck / tail front-to-back,
  cross-section shapes) from intake.json `proxy.sections` + `proxy.landmarks` and cite them in the constant's
  comment with the proxy sha (8 chars). When it did not pass (or there is no proxy): depths come from the side
  view alone - say so in the report. The proxy is a reference only: never import or trace its mesh; it copies the
  sheet's pose (rest pose stays symmetric); where it disagrees with the sheet, the sheet wins.

DELIVERABLE: improve/petalfang_build.py + improve/petalfang_parts.py + palettes/petalfang/default.json (+ any
palettes/petalfang/<skin>.json the brief names) producing the v1 draft through the scaffolded runner.
DELTA vs firefly: RE-FORGE of an EXISTING unit (same conquest_character_id; it replaces the current game model only after artist approval - write nothing into the Conquest checkout). Keep the current unit's tier and in-game height: read (read-only) the current model C:/Users/kenne/OneDrive/Desktop/git/Conquest/game/characters/models/forest/petalfang_forge.glb and its roster entry for tier/height/clip names. The binding reading for THIS unit is the matching bullet in the review-log entry. Placeholder clips: idle + walk. Body plan: a plant creature. Closed parts: low broad green leaf rosette base (layered leaves); a ring of ~8 thick thorny vines curling up and outward around it (green to red-orange tips, ivory thorn cones) - make them thicker than the old model; from the centre a slim green neck-stem curving up to a BIRD-OF-PARADISE head: the beak-shaped spathe (grey-green, red-pink blush at its base, yellow-orange upper edge) is the snake jaw pointing forward with small ivory fangs and small red eyes, plus a crest of orange pointed petals and blue-violet pointed petals fanning up from the top of the head. Rig: root, rosette, neck chain (3-4 bones) + head + jaw, one 2-3 bone chain per vine. Front of the unit = the way the beak points (side view: image-left). Sheet's vines are swept slightly asymmetric in the side view: build them mirror-symmetric and report. 

FILES (allowlist; everything else read-only — a needed edit elsewhere is STOP-AND-REPORT):
  improve/petalfang_build.py, improve/petalfang_parts.py, palettes/petalfang/*.json, and the runner's own
  outputs (improved/petalfang*, improved/textures/petalfang_*, rigged/petalfang*, renders/petalfang/*,
  improve/log_petalfang_*, improved/check_petalfang.json, rigged/check_petalfang.json).
  The scaffolded improve/petalfang_{run.ps1,render.py,clips.py,compose.py,bake_diff.py} are NOT yours: if one
  is genuinely wrong, report the defect + the one-line fix instead of editing it. design/reference/petalfang/**
  (intake + proxy) is read-only too.

SCRATCH: every temp file (preview blends, logs, test renders) goes under <session scratchpad>/petalfang_lane/ --
other lanes run in parallel in the same scratchpad (2026-10-09: seedant + shadowbun overwrote each other's logs).
LOOP: iterate geometry with `--preview <scratch.blend>` + the render script's ortho_front/ortho_side/front views
on it, comparing against the sheet crops (intake ortho_frame) until the silhouette sits on the sheet; then one
full run: powershell -NoProfile -File improve/petalfang_run.ps1 (hidden, headless; ~minutes; run it in the
background and wait on it, never windowed). Fix and rerun only on a real failure.

EVIDENCE (quote in the report, numbers not adjectives): the DIGEST line; both checkers' "N checks, M failed"
with every failing check named (cell_fit report-only is expected); total tris vs the tier window + per-part
table; open edges (every open part + reason); retopo low->high p99; bake coverage %; THE NUMERIC SHEET GATE —
every `GATE view=...` line verbatim (per-view IoU, in-frame IoU, row error %, the proxy's IoU beside it), the
`GATE mean_iou=...` line, and `GATE bake_reference=flat`; for every FLAGGED view (more than 0.05 IoU below the
proxy) either the fix or why the sheet wants the build's shape; which proxy sections / landmarks you cited (or
"no proxy" / "proxy unreliable"); your own read of renders/petalfang/petalfang_sheet_vs_model.png (where the
outline departs from the sheet, by view, and why); which renders exist; the TUNABLE knobs an artist is most
likely to nudge; every simplification vs the sheet.

STOP: done = runner green except report-only checks + renders written + GATE lines quoted + report. Blocked = a
kit/tool defect outside the allowlist (report it, don't patch it). Grown = a second deliverable appears (report
the split). Never commit, never spawn agents, never launch anything windowed, never touch port 9876.
