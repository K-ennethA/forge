LANE: vineweave v1 DRAFT — new from-scratch Conquest unit from the artist's sheet (firefly pattern).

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
STATE: improve/vineweave_STATE.md. SPEC: design/review-log.md entry "2026-12-15 — NEW UNIT: Re-forge batch of the oldest models — Blightcap, Gem Knight, Petalfang, Vineweave (Astra sheets, artist-approved)" (artist
verbatim + binding reading). SHEET: design/reference/vineweave-character-sheet.png — LOOK AT IT (Read the image) before writing a constant;
silhouette is judged against the image, never a text transcription. MEASUREMENTS: design/reference/vineweave/
intake.json (views, axes, floor lines, half-width profiles, sampled swatches, ortho_frame, side_facing,
view_checks, palette_fallback; view_masks.png = the exact silhouettes the gate scores against) + its
intake_overlay.png. Measure anything else you need straight off the sheet pixels with PIL (service venv,
python -P) and cite view + px in the constant's comment.
INTAKE NOTES (smart intake; what was auto-chosen and what to check):
  - removed 1 framed panel(s), 221 title blob(s) and 129 rule line(s) before the split (was --region)
  - dropped 1 non-view segment(s) (detail panels / labels: short, or standing above the views' floor band): x 1180-1404
  - front floor 697 px = the lowest body contact; ignored a drop shadow (1814 px), a part with no leg-like support hanging 1 px lower (tail curl / pool / unpaired tail) (raw lowest row 705)
  - front axis 251.5 px (mirror-symmetry of the body mass); the feet-base rule says 235.5
  - back floor 697 px = the lowest body contact; ignored a drop shadow (1904 px), a part with no leg-like support hanging 7 px lower (tail curl / pool / unpaired tail) (raw lowest row 705)
  - back axis 668.0 px (mirror-symmetry of the body mass); the feet-base rule says 638.5
  - side floor 698 px = the lowest body contact; ignored a drop shadow (1263 px), a part with no leg-like support hanging 8 px lower (tail curl / pool / unpaired tail) (raw lowest row 706)
  - side axis 1029.5 px (centre of the floor contact span); the feet-base rule says 1004.0
  - side view faces image-left (auto, colour score -0.12) -> meshgen view 'left'
  - front-vs-side height: front 4.56 u, side 4.65 u (+2.0%)
3D REFERENCE: intake.json `proxy` block - proxy unreliable, work from the sheet (side length off by +9.3%) (mean IoU 0.83, side length +9.3%, sha fe460414, seed 56); panel: design/reference/vineweave/proxy/vineweave_proxy_vs_sheet.png
  When the proxy gate PASSED: take every DEPTH the sheet cannot give (body / head / neck / tail front-to-back,
  cross-section shapes) from intake.json `proxy.sections` + `proxy.landmarks` and cite them in the constant's
  comment with the proxy sha (8 chars). When it did not pass (or there is no proxy): depths come from the side
  view alone - say so in the report. The proxy is a reference only: never import or trace its mesh; it copies the
  sheet's pose (rest pose stays symmetric); where it disagrees with the sheet, the sheet wins.

DELIVERABLE: improve/vineweave_build.py + improve/vineweave_parts.py + palettes/vineweave/default.json (+ any
palettes/vineweave/<skin>.json the brief names) producing the v1 draft through the scaffolded runner.
DELTA vs firefly: RE-FORGE of an EXISTING unit (same conquest_character_id; it replaces the current game model only after artist approval - write nothing into the Conquest checkout). Keep the current unit's tier and in-game height: read (read-only) the current model C:/Users/kenne/OneDrive/Desktop/git/Conquest/game/characters/models/forest/vineweave_forge.glb and its roster entry for tier/height/clip names. The binding reading for THIS unit is the matching bullet in the review-log entry. Placeholder clips: idle + walk. Body plan: a small plant CREATURE (no clothing, no human anatomy). Closed parts: big pale-cream rounded mask head (heart/shield outline, slightly dished face) with two glowing lime eyes, on a thin neck; a body bundle of overlapping green leaves bound by a woody twisted brown vine band at the waist; two short brown root legs with splayed root toes; from each shoulder 2-3 long green vine tendrils drooping to about knee height with lime leaf tips (thicker than the old model so they read small). Rig: root, body, neck, head, 2 legs, one 3-bone chain per tendril. The side view's tendrils swing back (posing): build symmetric hanging tendrils and report. Existing reference (read-only): improve/vineweave_build.py (old build; the sheet wins). 

FILES (allowlist; everything else read-only — a needed edit elsewhere is STOP-AND-REPORT):
  improve/vineweave_build.py, improve/vineweave_parts.py, palettes/vineweave/*.json, and the runner's own
  outputs (improved/vineweave*, improved/textures/vineweave_*, rigged/vineweave*, renders/vineweave/*,
  improve/log_vineweave_*, improved/check_vineweave.json, rigged/check_vineweave.json).
  The scaffolded improve/vineweave_{run.ps1,render.py,clips.py,compose.py,bake_diff.py} are NOT yours: if one
  is genuinely wrong, report the defect + the one-line fix instead of editing it. design/reference/vineweave/**
  (intake + proxy) is read-only too.

SCRATCH: every temp file (preview blends, logs, test renders) goes under <session scratchpad>/vineweave_lane/ --
other lanes run in parallel in the same scratchpad (2026-10-09: seedant + shadowbun overwrote each other's logs).
LOOP: iterate geometry with `--preview <scratch.blend>` + the render script's ortho_front/ortho_side/front views
on it, comparing against the sheet crops (intake ortho_frame) until the silhouette sits on the sheet; then one
full run: powershell -NoProfile -File improve/vineweave_run.ps1 (hidden, headless; ~minutes; run it in the
background and wait on it, never windowed). Fix and rerun only on a real failure.

EVIDENCE (quote in the report, numbers not adjectives): the DIGEST line; both checkers' "N checks, M failed"
with every failing check named (cell_fit report-only is expected); total tris vs the tier window + per-part
table; open edges (every open part + reason); retopo low->high p99; bake coverage %; THE NUMERIC SHEET GATE —
every `GATE view=...` line verbatim (per-view IoU, in-frame IoU, row error %, the proxy's IoU beside it), the
`GATE mean_iou=...` line, and `GATE bake_reference=flat`; for every FLAGGED view (more than 0.05 IoU below the
proxy) either the fix or why the sheet wants the build's shape; which proxy sections / landmarks you cited (or
"no proxy" / "proxy unreliable"); your own read of renders/vineweave/vineweave_sheet_vs_model.png (where the
outline departs from the sheet, by view, and why); which renders exist; the TUNABLE knobs an artist is most
likely to nudge; every simplification vs the sheet.

STOP: done = runner green except report-only checks + renders written + GATE lines quoted + report. Blocked = a
kit/tool defect outside the allowlist (report it, don't patch it). Grown = a second deliverable appears (report
the split). Never commit, never spawn agents, never launch anything windowed, never touch port 9876.
