# Working with GPT-6.3-Astra: the hero route, 2026-12-14

Astra is `gpt-6.3-astra`, run through the Codex CLI that ships with the Codex desktop app (the npm 0.160 CLI is older):

```
"C:\Program Files\WindowsApps\OpenAI.Codex_<ver>\app\resources\codex.exe" exec --ignore-user-config -m gpt-6.3-astra -s read-only -C <repo> -i <img>... -o <answer.md> - < brief.txt
```

It comes with the artist's ChatGPT plan, and everything else stays local: Pixal3D, Blender 5.0 and Eevee.

## What Astra is good for here (observed, not the marketing)
- Independent review of renders against the sheet. It changed its view when shown honest renders, retracting its cape-gloss read.
- Writing parametric Blender code for hard-surface parts from multi-view references. This is the strength its public benchmark measures (BenchCAD, CAD code from multi-view renders). It is untested on our assets so far.
- Drawing part sheets and material breakdowns.
- It is reported to be weak at generating characters directly. We don't use it for that; Pixal3D stays the organic source.

## Findings this session
1. **The old review renders misrepresented the asset.** `vampwarrior_v10_render.py` used Workbench STUDIO light, which adds fake specular highlights, on black. In reality the cape is roughness 1.0 / metal 0 and the body 0.996–1.0 / metal 0. The "glossy plastic" look was the renderer.
2. Experiment 1 (cape roughness, Astra's pick) was a **no-op**, so its hypothesis is refuted. Files: `exp1_cape_rough/`, `improve/astra_exp1_cape_rough.py`.
3. Rendered honestly with the artist's hair, she is much closer to the sheet than the old renders suggested.
4. Measured values against the sheet palette. The sheet's ivory swatch is 177,164,156; its burgundy is 79,49,52.

   | Part | Measured | Read against the sheet |
   |---|---|---|
   | Hair albedo | median 209,195,186 | about 18% too bright; clips to white |
   | Head | 181,170,167 | matches |
   | Body skin (thighs) | up to 233,202,177 | brighter and warmer than the face |
   | Red cloth | median 30,7,12 | scarlet, not burgundy |
   | Body / cape roughness | about 1.0 everywhere | no trim-versus-cloth separation |

## Gaps, ranked (Astra review 2, agreed)
| # | Dungeon Diver camera | Conquest camera |
|---|---|---|
| 1 | Face and hair value separation (both clip toward white) | The scarlet front tabard competes with the face |
| 2 | Soft, "melted" pauldrons and armour construction | Shoulder and cape silhouette |
| 3 | Crunchy crown and temple strands; solid front locks | The hair reads as one bright mass |
| 4 | Oversized, yellow, worn gold trim and waist rings | Weak armour-versus-cloth separation |
| 5 | Cape shredding and lining saturation | Fine detail turns to noise |

## Route
- **Review renders:** `improve/astra_lookdev.py` is the standard renderer from now on. It renders four passes (studio, game, unlit base colour, clay), an 18% grey calibration sphere, and the cameras dd_close, dd_full, conquest_top and conquest_px (actual on-screen size). Compose the sheet with `astra_lookdev_compose.py`. Workbench renders are retired for look judgement.
- **Value pass (one part per build):** tabard albedo, then hair albedo, then skin, then trim. These are cheap and masked, and each is checked as zero-diff outside its mask in the unlit pass.
- **Hard-surface pass:** Astra writes parametric bpy for the weakest plates (pauldrons first) from sheet crops. The result is judged against the raw part in clay and texture, and kept only if it is better.
- **Hair:** keep the artist's placement. Fix shading and value first, then simplify selected strand edges. Replace geometry only if both fail.
- **Deformation proof early:** before heavy polish (Astra and the 10-27b handoff agree).
- Heroes are art-directed per asset on shared tooling. Batch units stay on the fast lane.

## Exp 2 (tabard): DONE, candidate B passes. See exp2_tabard/STATUS.md. Next: Exp 3, cape-lining saturation.

## Exp 2 as originally proposed
**Exp 2: front-tabard albedo only.** Use a masked base-colour edit on the body material: cut median display luminance by 35–45% and saturation by about 25%.

It passes if:
- the folds stay readable under the game rig;
- the hair is the dominant bright shape at conquest_px;
- the unlit pass shows zero change outside the mask.
