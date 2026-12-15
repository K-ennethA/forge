LANE: mycothrall v1 DRAFT — new from-scratch Conquest unit from the artist's sheet (firefly pattern).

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
STATE: improve/mycothrall_STATE.md. SPEC: design/review-log.md entry "2026-12-15 — NEW UNIT: Re-forge of Mortis + Mycothrall (Astra sheets, artist-approved)" (artist
verbatim + binding reading). SHEET: design/reference/mycothrall-character-sheet.png — LOOK AT IT (Read the image) before writing a constant;
silhouette is judged against the image, never a text transcription. MEASUREMENTS: design/reference/mycothrall/
intake.json (views, axes, floor lines, half-width profiles, sampled swatches, ortho_frame, side_facing,
view_checks, palette_fallback; view_masks.png = the exact silhouettes the gate scores against) + its
intake_overlay.png. Measure anything else you need straight off the sheet pixels with PIL (service venv,
python -P) and cite view + px in the constant's comment.
INTAKE NOTES (smart intake; what was auto-chosen and what to check):
  - removed 4 framed panel(s), 69 title blob(s) and 22 rule line(s) before the split (was --region)
  - front axis 226.0 px (mirror-symmetry of the body mass); the feet-base rule says 219.0
  - side view faces image-left (auto, colour score -0.06) -> meshgen view 'left'
  - front-vs-side height: front 3.44 u, side 3.49 u (+1.5%)
3D REFERENCE: none (sheet_proxy.py not run: GPU busy, or skipped) - work from the sheet; depths from the side view alone
  When the proxy gate PASSED: take every DEPTH the sheet cannot give (body / head / neck / tail front-to-back,
  cross-section shapes) from intake.json `proxy.sections` + `proxy.landmarks` and cite them in the constant's
  comment with the proxy sha (8 chars). When it did not pass (or there is no proxy): depths come from the side
  view alone - say so in the report. The proxy is a reference only: never import or trace its mesh; it copies the
  sheet's pose (rest pose stays symmetric); where it disagrees with the sheet, the sheet wins.

DELIVERABLE: improve/mycothrall_build.py + improve/mycothrall_parts.py + palettes/mycothrall/default.json (+ any
palettes/mycothrall/<skin>.json the brief names) producing the v1 draft through the scaffolded runner.
DELTA vs firefly: RE-FORGE of an EXISTING unit (same conquest_character_id; it replaces the current game model only after artist approval - write nothing into the Conquest checkout). Keep the current unit's tier: read (read-only) the current model C:/Users/kenne/OneDrive/Desktop/git/Conquest/game/characters/models/forest/mycothrall_forge.glb and its roster entry C:/Users/kenne/OneDrive/Desktop/git/Conquest/game/characters/roster/mycothrall.tres for tier / clip names (in-game height is set later by the import scale; build to the sheet's proportions). The binding reading for THIS unit is its bullet in the review-log entry. NO PROXY: depths come from the side view alone - say so in the report. Placeholder clips: idle + walk. Batch lessons from the last re-forge (2026-12-15): sort faces after any bmesh bevel (bevel face order is nondeterministic -> twin digest mismatch); take the bake cage from ALL parts; keep emission below white clip; no dark crease-line colour regions; faces need iris + highlight detail; preview cap ~3. NEW BODY PLAN (artist-directed: a bug/fungus/parasite FACEHUGGER; the old flat-mantle model is NOT the reference, only its colour identity). SDF shell: the flat palm-shaped body (pale pink underside, magenta top with branching lime vein markings as a glowing colour region) with the face at the front edge (two deep red eyes with highlight, ring of short ivory fangs on the underside). Closed parts: EIGHT long thin jointed finger-like legs (4/side, mirror-symmetric, 3 tapered segments with knuckle joints, darker plum, pale hooked tips = the floor contact), arched up and splayed as drawn; a long segmented whip tail (~10 segments, tapering) rising from the back and curling up over the body to a yellow-lime hooked spine-anchor tip; three small magenta mushroom caps on short stalks on the back. Hair-thin legs: keep them readable at game scale (thicken slightly, report). Rig: root, body, 8 leg chains (3 bones), tail chain (5-6 bones), face. Glow: the lime veins (+ tail hook optional, report).

FILES (allowlist; everything else read-only — a needed edit elsewhere is STOP-AND-REPORT):
  improve/mycothrall_build.py, improve/mycothrall_parts.py, palettes/mycothrall/*.json, and the runner's own
  outputs (improved/mycothrall*, improved/textures/mycothrall_*, rigged/mycothrall*, renders/mycothrall/*,
  improve/log_mycothrall_*, improved/check_mycothrall.json, rigged/check_mycothrall.json).
  The scaffolded improve/mycothrall_{run.ps1,render.py,clips.py,compose.py,bake_diff.py} are NOT yours: if one
  is genuinely wrong, report the defect + the one-line fix instead of editing it. design/reference/mycothrall/**
  (intake + proxy) is read-only too.

SCRATCH: every temp file (preview blends, logs, test renders) goes under <session scratchpad>/mycothrall_lane/ --
other lanes run in parallel in the same scratchpad (2026-10-09: seedant + shadowbun overwrote each other's logs).
LOOP: iterate geometry with `--preview <scratch.blend>` + the render script's ortho_front/ortho_side/front views
on it, comparing against the sheet crops (intake ortho_frame) until the silhouette sits on the sheet; then one
full run: powershell -NoProfile -File improve/mycothrall_run.ps1 (hidden, headless; ~minutes; run it in the
background and wait on it, never windowed). Fix and rerun only on a real failure.

EVIDENCE (quote in the report, numbers not adjectives): the DIGEST line; both checkers' "N checks, M failed"
with every failing check named (cell_fit report-only is expected); total tris vs the tier window + per-part
table; open edges (every open part + reason); retopo low->high p99; bake coverage %; THE NUMERIC SHEET GATE —
every `GATE view=...` line verbatim (per-view IoU, in-frame IoU, row error %, the proxy's IoU beside it), the
`GATE mean_iou=...` line, and `GATE bake_reference=flat`; for every FLAGGED view (more than 0.05 IoU below the
proxy) either the fix or why the sheet wants the build's shape; which proxy sections / landmarks you cited (or
"no proxy" / "proxy unreliable"); your own read of renders/mycothrall/mycothrall_sheet_vs_model.png (where the
outline departs from the sheet, by view, and why); which renders exist; the TUNABLE knobs an artist is most
likely to nudge; every simplification vs the sheet.

STOP: done = runner green except report-only checks + renders written + GATE lines quoted + report. Blocked = a
kit/tool defect outside the allowlist (report it, don't patch it). Grown = a second deliverable appears (report
the split). Never commit, never spawn agents, never launch anything windowed, never touch port 9876.
