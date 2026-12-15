**I retract my earlier diagnosis of the cape material.** The new renders substantially change my assessment. The asset is closer to the target than the old review suggested, and the artist's hair placement has resolved much of the missing character identity.

## (a) Look-dev scene

**Keep it, with adjustments before locking.**

- **Studio, left column:** Good for silhouette and colour assessment, but slightly overlit on pale surfaces. Row 5 loses facial modelling, the nose nearly disappears, and the front hair becomes a continuous white mass. Try −0.5 EV and reduce fill relative to key. Preserve the rim.
- **Game, right column:** Sensible as a harsh directional stress test. Too dark as the sole gameplay benchmark. Rows 1–3 lose substantial armour and cape information, and row 5 has an excessively hard facial shadow. Try doubling ambient illumination while retaining the sun. Ultimately match an actual Godot environment.
- **Cameras:** Rows 1–4 are useful. Row 5 clips the crown and lower body. Retain the authentic gameplay crop, but add a complete head-and-torso frame. Row 6 needs a companion render at actual on-screen pixel size.
- Add an unlit base-colour pass, neutral clay pass and grey calibration sphere. Lock exposure across assets.

## (b) Remaining gaps, ranked

| Rank | Dungeon Diver | Conquest |
|---|---|---|
| 1 | Facial and hair value separation | Excessively bright central red tabard |
| 2 | Soft, irregular armour construction | Shoulder and cape silhouette |
| 3 | Hair surface quality and lock definition | Hair merging into a single bright mass |
| 4 | Oversized, weathered gold trim and waist rings | Weak differentiation between armour and cloth |
| 5 | Cape shredding and lining saturation | Fine detail becoming visual noise |

The sheet's shoulders are architectural, with broad, clean planes. Row 5 left shows rounded, somewhat melted pauldrons and irregular edging. The waist hardware looks thick and worn compared with the elegant, thin reference fittings.

The old renders exaggerated gloss, facial gauntness and apparent armour definition. They also concealed how strongly the red tabard competes with the face. My earlier concern about skin continuity is now relatively minor.

## (c) Value and material read

Approximate visual differences in **display brightness percentage points**, judging the studio column against the illustrated sheet. These are estimates, not sampled albedo measurements.

| Group | Difference | Likely cause |
|---|---|---|
| Hair | +20–30 | Albedo and illumination |
| Skin | +15–25 | Illumination and albedo |
| Black cloth | −5–10 in folds | Lighting, baked shading, geometry |
| Armour trim | +10–15, too yellow | Albedo and painted wear |
| Red lining | +10–20, too saturated | Albedo |
| Front tabard | +25–35 | Albedo and design |

The target uses warm, muted ivory against dusty pale skin. Row 5 left pushes both toward white. The target's reds are mostly dried-wine burgundy. The current central cloth approaches scarlet.

Nearly identical maximum roughness across armour and cloth also leaves little physical material differentiation. Investigate armour response later. The current irregular highlights are partly baked colour and surface geometry.

## (d) Hair

**Keep the placement. It is no longer the biggest gap.**

The rear silhouette in row 3 left is particularly successful. Length, taper, volume and the broad distribution of locks establish the character convincingly.

Remaining defects:

- Row 5: fragmented, crunchy crown and temple strands.
- Rows 1 and 5: overly solid, symmetrical front locks obscuring the chest design.
- Row 2: thin, stringy trailing sections against the cape.
- Row 3: insufficient internal value separation between overlapping locks.

I would improve shading and simplify selected strand edges before considering replacement geometry.

## (e) Experiment 2 — front tabard albedo only

**Darken the central red hanging cloth to match the sheet's burgundy.** This is the clearest independent improvement visible at both gameplay cameras.

Script a spatially masked base-colour adjustment on the existing body material, targeting only that cloth. Preserve texture detail, geometry and every other shader input.

**Pass criteria**

- Reduce median tabard display luminance by 35–45% under studio lighting.
- Reduce saturation by approximately 25%.
- Retain visible fold separation under the game rig.
- At Conquest scale, the hair remains the dominant bright shape and the tabard becomes subordinate.
- Zero changes outside the mask in the unlit comparison.

This tests a specific, visible discrepancy without disturbing the artist's hair work or introducing another speculative material overhaul.