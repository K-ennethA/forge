## 1. Style match — 7.5/10

This is convincingly in the same artistic family as the board now. The remaining distance comes primarily from how the model is rendered.

**The biggest improvement is the palette and material treatment.** The petrol hoodie, golden complexion and cream shirt establish Mateo’s identity immediately. Removing specular highlights and introducing ink contours also makes the character feel illustrated.

| Aspect | Match |
|---|---:|
| Colour palette | 8.5/10 |
| Character identity | 8/10 |
| Silhouette | 8/10 |
| Shading | 6.5/10 |
| Ink treatment | 6/10 |
| Illustrated finish | 6/10 |

The board has a warm, hand-inked storybook quality. The renders still have some of the visual characteristics of a cel-shaded 3D character, particularly in the bust.

## 2. Remaining render-level gaps, ranked

| Rank | Gap | Concrete fix |
|---|---|---|
| **1** | **Insufficient shadow definition.** The face and hoodie read as relatively flat colour fields. | Move the key approximately 35–45° camera-left and 40–50° above. Adjust the toon ramp toward 60% light, 30% midtone and 10% deep shadow coverage. Establish clearer shadows beneath the fringe, chin and hood. |
| **2** | **Inconsistent ink hierarchy.** Some contours are heavy while important facial features almost disappear. | At 900px bust resolution, target 3–4px outer silhouettes, 1.5–2px structural lines and 1–1.5px facial details. Use warm near-black ink on skin. |
| **3** | **Hoodie and hair are too dark.** Both lose internal separation, especially at full-body scale. | Lift hoodie midtones by approximately 12–18% and hair midtones by 8–12%. Preserve the deepest contour values. Give hair a broad, subdued charcoal light band. |
| **4** | **Skin is slightly too saturated and orange.** The board has a softer, more earthy golden brown. | Reduce skin saturation by 8–12% and lift midtone luminance by 5–8%. Keep shadows warm brown. Evaluate the final displayed colour after colour management. |
| **5** | **Facial features lack graphic emphasis.** The board communicates expression through decisive marks around the eyes, nose and mouth. | Add selective render-pass ink reinforcement along the upper eyelids, nostrils and mouth seam. Suppress incidental facial crease detection. |
| **6** | **Missing printed illustration texture.** The background and colour fills are exceptionally clean. | Composite subtle monochromatic paper grain at 2–4% opacity across the image, with a slightly stronger parchment texture behind the character. Add very mild tonal variation to large fills. |

The numerical settings are starting targets for visual calibration.

## 3. Visible defects

The second image makes several issues particularly apparent.

| Severity | Location | Defect |
|---|---|---|
| **BLOCKER** | Both hoodie drawstrings, especially viewer-left | Broken cream coverage with large petrol-coloured patches. They look chipped or partially embedded in the garment. Check material assignment, intersections and outline occlusion. |
| **BLOCKER** | Shirt neckline beneath the chin | Jagged dark-blue fragments intrude into the cream collar, including a conspicuous central triangular patch. Check overlapping surfaces and shell visibility. |
| **FIX** | Beneath both eyes | Small isolated black triangular marks, especially beneath the viewer-left eye. Likely unwanted contour generation. |
| **FIX** | Cheeks, jaw, forehead and nose | Faint polygon-like scratches and fragmented lines across the skin. Inspect the head outline shell and exclude unnecessary edge types. |
| **FIX** | Eyebrows and upper eyelids | Rough, fragmented edges and stray dark pixels that compete with the intended facial marks. |
| **FIX** | Inner hoodie opening and shirt edges | Small black spikes and irregular contour fragments running down the zipper area. |
| **FIX** | Neck and upper chest | Abrupt, irregular transition between skin, collar and hoodie. Particularly visible on the viewer-right side. |
| **NIT** | Cream shirt, lower centre | Faint white diagonal scratches and small bright fragments. |
| **NIT** | Hair around temples and ears | Several isolated, excessively sharp black protrusions. |
| **NIT** | Full-body hands | Fingers lose separation and read as a single brown shape at presentation scale. |

The defect causes are provisional diagnoses from the renders. I would inspect isolated material, Line Art and outline-shell passes before changing geometry.

## 4. Asset-level proposals for the artist

These are optional approval items. I would keep the approved face and hair intact for the next render iteration.

- **Face:** Consider slightly stronger, more angular eyebrows to reproduce the board’s determined expression.
- **Hair:** Consider consolidating a few smaller locks into the board’s broader, simpler graphic masses.
- **Hoodie:** Increase hood volume and round out the shoulder silhouette for the softer, heavier fabric seen on the board.
- **Drawstrings:** Give them slightly more thickness and consistent cylindrical separation from the hoodie.

## Recommendation

**Do one more render-only iteration before requesting any sculpt changes.**

Prioritise the drawstring and neckline defects, then shadow coverage, ink cleanup and midtone brightness. Apply paper texture last, once the underlying render is clean.

I think **8.5/10 is achievable with the current approved geometry**. The most important remaining work is making every shadow and ink mark look intentional.