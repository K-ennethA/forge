LANE: barkling v1 DRAFT — new from-scratch Conquest unit from the artist's sheet (firefly pattern).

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
STATE: improve/barkling_STATE.md. SPEC: design/review-log.md entry "2026-12-15 — NEW UNIT: Re-forge of Barkling (Astra sheet, artist-approved)" (artist
verbatim + binding reading). SHEET: design/reference/barkling-character-sheet.png — LOOK AT IT (Read the image) before writing a constant;
silhouette is judged against the image, never a text transcription. MEASUREMENTS: design/reference/barkling/
intake.json (views, axes, floor lines, half-width profiles, sampled swatches, ortho_frame, side_facing,
view_checks, palette_fallback; view_masks.png = the exact silhouettes the gate scores against) + its
intake_overlay.png. Measure anything else you need straight off the sheet pixels with PIL (service venv,
python -P) and cite view + px in the constant's comment.
INTAKE NOTES (smart intake; what was auto-chosen and what to check):
  - removed 1 framed panel(s), 219 title blob(s) and 139 rule line(s) before the split (was --region)
  - dropped 1 non-view segment(s) (detail panels / labels: short, or standing above the views' floor band): x 1206-1417
  - side view faces image-left (auto, colour score -0.19) -> meshgen view 'left'
  - front-vs-side height: front 3.92 u, side 3.89 u (-0.8%)
3D REFERENCE: none (sheet_proxy.py not run: GPU busy, or skipped) - work from the sheet; depths from the side view alone
  When the proxy gate PASSED: take every DEPTH the sheet cannot give (body / head / neck / tail front-to-back,
  cross-section shapes) from intake.json `proxy.sections` + `proxy.landmarks` and cite them in the constant's
  comment with the proxy sha (8 chars). When it did not pass (or there is no proxy): depths come from the side
  view alone - say so in the report. The proxy is a reference only: never import or trace its mesh; it copies the
  sheet's pose (rest pose stays symmetric); where it disagrees with the sheet, the sheet wins.

DELIVERABLE: improve/barkling_build.py + improve/barkling_parts.py + palettes/barkling/default.json (+ any
palettes/barkling/<skin>.json the brief names) producing the v1 draft through the scaffolded runner.
DELTA vs firefly: RE-FORGE of an EXISTING unit (same conquest_character_id tree_grunt; it replaces the current game model only after artist approval - write nothing into the Conquest checkout). Keep the current unit's tier: read (read-only) the current model C:/Users/kenne/OneDrive/Desktop/git/Conquest/game/characters/models/forest/barkling_forge.glb and its roster entry C:/Users/kenne/OneDrive/Desktop/git/Conquest/game/characters/roster/tree_grunt.tres for tier / clip names (in-game height is set later by the import scale; build to the sheet's proportions). The binding reading is the review-log entry '2026-12-15 — NEW UNIT: Re-forge of Barkling'. NO PROXY: depths come from the side view alone - say so in the report. Batch lessons from today's re-forges: sort faces after any bmesh bevel (nondeterministic order -> twin digest mismatch); take the bake cage from ALL parts; AO reach 0.30 / 64 samples (reach 10 mottled crevices); no dark crease-line colour regions; no hard SDF max edges where a colour cut sits on them (they mesh as a sawtooth); preview cap ~3. Body plan: one SDF bark shell = trunk + shoulders + squared stump head (smooth-unioned, bark grain as colour variation / normal detail, not dark crease regions) with the four curved root legs + central nub blended into its base; the orange MASK as a closed carved part on the face front (cross brow/nose ridge, eye slits as recesses, grim mouth slot) - eyes are slits, no glow unless the sheet shows it (it does not); two branch arms as closed tapered branch parts from the shoulders, each ending in three twig claws with leaf-green tip regions; the leaf bud on top as a closed part. Rig: root, spine, head, 2 arm chains (upper/fore/hand + claws optional), 4 root-leg chains (2 bones each) + the nub static. Placeholder clips idle + walk: walk = a root-leg SCUTTLE (legs step in alternating diagonal pairs, trunk bobs slightly), arms nearly still.

FILES (allowlist; everything else read-only — a needed edit elsewhere is STOP-AND-REPORT):
  improve/barkling_build.py, improve/barkling_parts.py, palettes/barkling/*.json, and the runner's own
  outputs (improved/barkling*, improved/textures/barkling_*, rigged/barkling*, renders/barkling/*,
  improve/log_barkling_*, improved/check_barkling.json, rigged/check_barkling.json).
  The scaffolded improve/barkling_{run.ps1,render.py,clips.py,compose.py,bake_diff.py} are NOT yours: if one
  is genuinely wrong, report the defect + the one-line fix instead of editing it. design/reference/barkling/**
  (intake + proxy) is read-only too.

SCRATCH: every temp file (preview blends, logs, test renders) goes under <session scratchpad>/barkling_lane/ --
other lanes run in parallel in the same scratchpad (2026-10-09: seedant + shadowbun overwrote each other's logs).
LOOP: iterate geometry with `--preview <scratch.blend>` + the render script's ortho_front/ortho_side/front views
on it, comparing against the sheet crops (intake ortho_frame) until the silhouette sits on the sheet; then one
full run: powershell -NoProfile -File improve/barkling_run.ps1 (hidden, headless; ~minutes; run it in the
background and wait on it, never windowed). Fix and rerun only on a real failure.

EVIDENCE (quote in the report, numbers not adjectives): the DIGEST line; both checkers' "N checks, M failed"
with every failing check named (cell_fit report-only is expected); total tris vs the tier window + per-part
table; open edges (every open part + reason); retopo low->high p99; bake coverage %; THE NUMERIC SHEET GATE —
every `GATE view=...` line verbatim (per-view IoU, in-frame IoU, row error %, the proxy's IoU beside it), the
`GATE mean_iou=...` line, and `GATE bake_reference=flat`; for every FLAGGED view (more than 0.05 IoU below the
proxy) either the fix or why the sheet wants the build's shape; which proxy sections / landmarks you cited (or
"no proxy" / "proxy unreliable"); your own read of renders/barkling/barkling_sheet_vs_model.png (where the
outline departs from the sheet, by view, and why); which renders exist; the TUNABLE knobs an artist is most
likely to nudge; every simplification vs the sheet.

STOP: done = runner green except report-only checks + renders written + GATE lines quoted + report. Blocked = a
kit/tool defect outside the allowlist (report it, don't patch it). Grown = a second deliverable appears (report
the split). Never commit, never spawn agents, never launch anything windowed, never touch port 9876.
