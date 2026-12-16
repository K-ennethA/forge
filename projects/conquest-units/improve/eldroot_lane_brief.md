LANE: eldroot v1 DRAFT — new from-scratch Conquest unit from the artist's sheet (firefly pattern).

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
STATE: improve/eldroot_STATE.md. SPEC: design/review-log.md entry "2026-12-15 — NEW UNIT: Re-forge of Eldroot (Astra sheet v4, artist-approved)" (artist
verbatim + binding reading). SHEET: design/reference/eldroot-character-sheet.png — LOOK AT IT (Read the image) before writing a constant;
silhouette is judged against the image, never a text transcription. MEASUREMENTS: design/reference/eldroot/
intake.json (views, axes, floor lines, half-width profiles, sampled swatches, ortho_frame, side_facing,
view_checks, palette_fallback; view_masks.png = the exact silhouettes the gate scores against) + its
intake_overlay.png. Measure anything else you need straight off the sheet pixels with PIL (service venv,
python -P) and cite view + px in the constant's comment.
INTAKE NOTES (smart intake; what was auto-chosen and what to check):
  - removed 1 framed panel(s), 388 title blob(s) and 241 rule line(s) before the split (was --region)
  - dropped 1 non-view segment(s) (detail panels / labels: short, or standing above the views' floor band): x 1214-1425
  - side axis 1055.5 px (centre of the floor contact span); the feet-base rule says 1046.0
  - side view faces image-left (auto, colour score -0.08) -> meshgen view 'left'
  - front-vs-side height: front 6.35 u, side 6.42 u (+1.1%)
3D REFERENCE: none (sheet_proxy.py not run: GPU busy, or skipped) - work from the sheet; depths from the side view alone
  When the proxy gate PASSED: take every DEPTH the sheet cannot give (body / head / neck / tail front-to-back,
  cross-section shapes) from intake.json `proxy.sections` + `proxy.landmarks` and cite them in the constant's
  comment with the proxy sha (8 chars). When it did not pass (or there is no proxy): depths come from the side
  view alone - say so in the report. The proxy is a reference only: never import or trace its mesh; it copies the
  sheet's pose (rest pose stays symmetric); where it disagrees with the sheet, the sheet wins.

DELIVERABLE: improve/eldroot_build.py + improve/eldroot_parts.py + palettes/eldroot/default.json (+ any
palettes/eldroot/<skin>.json the brief names) producing the v1 draft through the scaffolded runner.
DELTA vs firefly: RE-FORGE of an EXISTING unit (same conquest_character_id eldroot, a BOSS; it replaces the current game model only after artist approval - write nothing into the Conquest checkout). Keep the current unit's tier: read (read-only) the current model C:/Users/kenne/OneDrive/Desktop/git/Conquest/game/characters/models/forest/eldroot_forge.glb and its roster entry C:/Users/kenne/OneDrive/Desktop/git/Conquest/game/characters/roster/eldroot.tres for tier / clip names (in-game height is set later by the import scale; build to the sheet's proportions). Old improve/eldroot_stand*.py scripts belong to the previous sculpt wave: ignore them. The binding reading is the review-log entry '2026-12-15 — NEW UNIT: Re-forge of Eldroot'. NO PROXY: depths come from the side view alone - say so in the report. THE ARTIST REJECTED a vine look three times: everything must read as RIGID SOLID BARKED WOOD - bark PLATES (vertical slabs with cut/jagged edges), knots and cracks; no rope strands, no tentacle shapes, no smooth blobby limbs. Batch lessons from today's re-forges: sort faces after any bmesh bevel (nondeterministic order -> twin digest mismatch); take the bake cage from ALL parts; AO reach 0.30 / 64 samples; no dark crease-line colour regions; no hard SDF max edges where a colour cut sits on them (they mesh as a sawtooth); preview cap ~3. Body plan: SDF shell = stump head + torso trunk + legs with root feet (smooth-unioned, bark plates as faceted/normal detail and colour variation); closed parts: the bark-slab beard (several hanging tapered slabs), the shoulder trunks (2-3 per side, splintered tops: faceted cylinders with a jagged crown), the two trunk arms (stacked plate segments) with 3-4 rigid wooden talons per hand, the calf trunk clusters + jagged knee collars, moss caps (head crown, shoulders, collars) and a few leaf sprigs as small closed accents. Eyes: dark hollow sockets (no glow - the sheet draws none). Rig: root, spine, chest, head, 2 arm chains (upper/fore/hand + talons static), 2 leg chains (thigh/shin/foot). Placeholder clips: idle (slow heavy breathing sway) + walk (slow lumbering steps, heavy weight shift).

FILES (allowlist; everything else read-only — a needed edit elsewhere is STOP-AND-REPORT):
  improve/eldroot_build.py, improve/eldroot_parts.py, palettes/eldroot/*.json, and the runner's own
  outputs (improved/eldroot*, improved/textures/eldroot_*, rigged/eldroot*, renders/eldroot/*,
  improve/log_eldroot_*, improved/check_eldroot.json, rigged/check_eldroot.json).
  The scaffolded improve/eldroot_{run.ps1,render.py,clips.py,compose.py,bake_diff.py} are NOT yours: if one
  is genuinely wrong, report the defect + the one-line fix instead of editing it. design/reference/eldroot/**
  (intake + proxy) is read-only too.

SCRATCH: every temp file (preview blends, logs, test renders) goes under <session scratchpad>/eldroot_lane/ --
other lanes run in parallel in the same scratchpad (2026-10-09: seedant + shadowbun overwrote each other's logs).
LOOP: iterate geometry with `--preview <scratch.blend>` + the render script's ortho_front/ortho_side/front views
on it, comparing against the sheet crops (intake ortho_frame) until the silhouette sits on the sheet; then one
full run: powershell -NoProfile -File improve/eldroot_run.ps1 (hidden, headless; ~minutes; run it in the
background and wait on it, never windowed). Fix and rerun only on a real failure.

EVIDENCE (quote in the report, numbers not adjectives): the DIGEST line; both checkers' "N checks, M failed"
with every failing check named (cell_fit report-only is expected); total tris vs the tier window + per-part
table; open edges (every open part + reason); retopo low->high p99; bake coverage %; THE NUMERIC SHEET GATE —
every `GATE view=...` line verbatim (per-view IoU, in-frame IoU, row error %, the proxy's IoU beside it), the
`GATE mean_iou=...` line, and `GATE bake_reference=flat`; for every FLAGGED view (more than 0.05 IoU below the
proxy) either the fix or why the sheet wants the build's shape; which proxy sections / landmarks you cited (or
"no proxy" / "proxy unreliable"); your own read of renders/eldroot/eldroot_sheet_vs_model.png (where the
outline departs from the sheet, by view, and why); which renders exist; the TUNABLE knobs an artist is most
likely to nudge; every simplification vs the sheet.

STOP: done = runner green except report-only checks + renders written + GATE lines quoted + report. Blocked = a
kit/tool defect outside the allowlist (report it, don't patch it). Grown = a second deliverable appears (report
the split). Never commit, never spawn agents, never launch anything windowed, never touch port 9876.
