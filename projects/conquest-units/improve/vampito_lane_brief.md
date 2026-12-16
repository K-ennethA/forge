LANE: vampito v1 DRAFT — new from-scratch Conquest unit from the artist's sheet (firefly pattern).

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
STATE: improve/vampito_STATE.md. SPEC: design/review-log.md entry "2026-12-15 — NEW UNIT: Re-forge of Vampito (Astra sheet, artist-approved)" (artist
verbatim + binding reading). SHEET: design/reference/vampito-character-sheet.png — LOOK AT IT (Read the image) before writing a constant;
silhouette is judged against the image, never a text transcription. MEASUREMENTS: design/reference/vampito/
intake.json (views, axes, floor lines, half-width profiles, sampled swatches, ortho_frame, side_facing,
view_checks, palette_fallback; view_masks.png = the exact silhouettes the gate scores against) + its
intake_overlay.png. Measure anything else you need straight off the sheet pixels with PIL (service venv,
python -P) and cite view + px in the constant's comment.
INTAKE NOTES (smart intake; what was auto-chosen and what to check):
  - dark subject on a dark sheet at x 28-519; 526-996 (threshold holes 12%, 13%): no BiRefNet matte (meshgen's ComfyUI is not running); the floor and outline may sit inside the drawing - check the overlay, or rerun with --bg-tol 12
  - side view faces image-left (flag, colour score -0.05) -> meshgen view 'left'
  - front-vs-side height: front 2.86 u, side 2.86 u (+0.0%)
  - orchestrator 2026-12-15: side mask patched by hand - the pale head and the twin beaks (x 1006-1070) were missing from the smart-intake mask; added pixels > 45 from the background inside x 1000-1175, kept blobs > 30 px, closed 2 px; side bbox widened to include the beaks
3D REFERENCE: none (sheet_proxy.py not run: GPU busy, or skipped) - work from the sheet; depths from the side view alone
  When the proxy gate PASSED: take every DEPTH the sheet cannot give (body / head / neck / tail front-to-back,
  cross-section shapes) from intake.json `proxy.sections` + `proxy.landmarks` and cite them in the constant's
  comment with the proxy sha (8 chars). When it did not pass (or there is no proxy): depths come from the side
  view alone - say so in the report. The proxy is a reference only: never import or trace its mesh; it copies the
  sheet's pose (rest pose stays symmetric); where it disagrees with the sheet, the sheet wins.

DELIVERABLE: improve/vampito_build.py + improve/vampito_parts.py + palettes/vampito/default.json (+ any
palettes/vampito/<skin>.json the brief names) producing the v1 draft through the scaffolded runner.
DELTA vs firefly: RE-FORGE of an EXISTING unit (same conquest_character_id vampito; it replaces the current game model only after artist approval - write nothing into the Conquest checkout). Keep the current unit's tier: read (read-only) the current model C:/Users/kenne/OneDrive/Desktop/git/Conquest/game/characters/models/dark/vampito_forge.glb and its roster entry C:/Users/kenne/OneDrive/Desktop/git/Conquest/game/characters/roster/vampito.tres for tier / clip names (in-game height is set later by the import scale; build to the sheet's proportions). An OLD improve/vampito_build.py exists (the previous mosquitopire wave, in git history): you REPLACE it with a fresh firefly-pattern build; read it only for ideas. The binding reading is the review-log entry '2026-12-15 — NEW UNIT: Re-forge of Vampito'. NO PROXY: depths come from the side view alone - say so in the report. INTAKE CAVEAT: the side view mask was patched by the orchestrator (head + beaks added by hand, see intake notes); the wing membranes have drawn tear holes - build the holes the sheet draws, a few, mirror-symmetric. The FLOOR for this hovering unit is the abdomen tip (lowest point); the model hovers, so z=0 is the abdomen tip at rest. Batch lessons from today's re-forges: sort faces after any bmesh bevel (nondeterministic order -> twin digest mismatch); take the bake cage from ALL parts; AO reach 0.30 / 64 samples; no dark crease-line colour regions; no hard SDF max edges where a colour cut sits on them (they mesh as a sawtooth); eyes need facet/highlight detail (compound eyes: a red dome with a subtle facet pattern + a highlight); preview cap ~3. Body plan: SDF shell = skull head + neck + thorax + abdomen (segment bands as colour regions, not crease lines); closed parts: two compound eye domes, two antennae (thin, but thick enough to read: >= the sheet's drawn width), the TWIN curved beaks (two tapered curved tubes from the front of the skull, symmetric about the centre line, bone to blood-red tip colour), the fur ruff (a ring of chunky tufts/cards round neck and shoulders, closed geometry), two wings (bony strut arm: upper + fore + a few finger struts; membrane as a thin closed slab between struts with a few tear holes and a ragged trailing edge). Rig: root, thorax, head, abdomen (2 bones), 2 wing chains (upper/fore/finger) . Placeholder clips: idle = hover (slow wing beat + gentle bob + abdomen sway); walk = hover-drift (forward lean + faster beat). Glow: none unless the eyes - the sheet draws bright red eyes; a faint emissive on the eyes is allowed (below white clip).

FILES (allowlist; everything else read-only — a needed edit elsewhere is STOP-AND-REPORT):
  improve/vampito_build.py, improve/vampito_parts.py, palettes/vampito/*.json, and the runner's own
  outputs (improved/vampito*, improved/textures/vampito_*, rigged/vampito*, renders/vampito/*,
  improve/log_vampito_*, improved/check_vampito.json, rigged/check_vampito.json).
  The scaffolded improve/vampito_{run.ps1,render.py,clips.py,compose.py,bake_diff.py} are NOT yours: if one
  is genuinely wrong, report the defect + the one-line fix instead of editing it. design/reference/vampito/**
  (intake + proxy) is read-only too.

SCRATCH: every temp file (preview blends, logs, test renders) goes under <session scratchpad>/vampito_lane/ --
other lanes run in parallel in the same scratchpad (2026-10-09: seedant + shadowbun overwrote each other's logs).
LOOP: iterate geometry with `--preview <scratch.blend>` + the render script's ortho_front/ortho_side/front views
on it, comparing against the sheet crops (intake ortho_frame) until the silhouette sits on the sheet; then one
full run: powershell -NoProfile -File improve/vampito_run.ps1 (hidden, headless; ~minutes; run it in the
background and wait on it, never windowed). Fix and rerun only on a real failure.

EVIDENCE (quote in the report, numbers not adjectives): the DIGEST line; both checkers' "N checks, M failed"
with every failing check named (cell_fit report-only is expected); total tris vs the tier window + per-part
table; open edges (every open part + reason); retopo low->high p99; bake coverage %; THE NUMERIC SHEET GATE —
every `GATE view=...` line verbatim (per-view IoU, in-frame IoU, row error %, the proxy's IoU beside it), the
`GATE mean_iou=...` line, and `GATE bake_reference=flat`; for every FLAGGED view (more than 0.05 IoU below the
proxy) either the fix or why the sheet wants the build's shape; which proxy sections / landmarks you cited (or
"no proxy" / "proxy unreliable"); your own read of renders/vampito/vampito_sheet_vs_model.png (where the
outline departs from the sheet, by view, and why); which renders exist; the TUNABLE knobs an artist is most
likely to nudge; every simplification vs the sheet.

STOP: done = runner green except report-only checks + renders written + GATE lines quoted + report. Blocked = a
kit/tool defect outside the allowlist (report it, don't patch it). Grown = a second deliverable appears (report
the split). Never commit, never spawn agents, never launch anything windowed, never touch port 9876.
