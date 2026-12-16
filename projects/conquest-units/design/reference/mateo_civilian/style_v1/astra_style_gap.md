The model is recognisably Mateo, but it currently reads as a **stylised 3D character with realistic lighting**, whereas the board reads as a **hand-inked adventure illustration with deliberately simplified colour shapes**.

The good news is that much of that difference can be addressed at the rendering level. The unlit albedo shows that there are also some important asset-level differences.

*Hex values below are visual estimates from the supplied board. Direct pixel sampling was unavailable.*

## A. RENDER / SHADING

Ranked by visual impact.

| Rank | Gap | Concrete fix |
|---|---|---|
| **A1** | **Missing ink outlines.** The board defines almost every major shape with dark, expressive linework. The render relies entirely on lighting and silhouette. | Add variable-width ink contours in near-black `#171614`, approximately 2–4 px at 1080p for medium shots. Include internal lines around the jaw, ears, hood, cuffs, hair and clothing folds. |
| **A2** | **Continuous PBR shading.** Smooth gradients describe every surface curvature, making Mateo look sculpted rather than illustrated. | Use a three-band toon shader comprising base colour, shadow and restrained highlight. Keep transitions slightly softened, with large, coherent shadow shapes. |
| **A3** | **Incorrect shadow colour.** The studio lighting produces grey, desaturated shadows that drain the warmth from the character. | Use material-specific coloured shadows. Target warm brown `#80502F` on skin and deep petrol `#102633` on the hoodie. Reduce ambient occlusion substantially. |
| **A4** | **Excessive material response.** Hair, skin and fabric exhibit dimensional highlights that are largely absent from the board. | Suppress skin and fabric specular, eliminate realistic hair sheen and reserve sharp highlights for eyes, metal and magical objects. |
| **A5** | **Background and surface presentation.** The neutral grey studio environment makes the character feel like a production asset preview. | For look-development comparisons, use warm parchment `#DED1BB` with subtle paper grain and a faint printed-ink texture across the finished frame. |
| **A6** | **Photographic tonal response.** The lit render lifts dark colours and compresses colour separation. | Start with Blender's Standard view transform, neutral exposure and a controlled warm grade. Preserve deep blacks, saturated midtones and cream-coloured whites. |

## B. ASSET

Ranked by visual impact. These differences remain visible even in the unlit render.

| Rank | Gap | Concrete fix |
|---|---|---|
| **B1** | **Hoodie is the wrong colour.** The model wears a desaturated, slightly purple navy. The board's distinctive deep blue-teal is missing. | Retexture toward petrol blue `#1B3543`, with lighter planes around `#254554` and dark recesses around `#102531`. Remove the violet bias. |
| **B2** | **Facial proportions and expression.** The model has a narrower, more angular face, smaller-looking eyes and a comparatively passive expression. The board feels younger, determined and alert. | Widen the cheeks approximately 5–8%, soften the chin, simplify the nose, enlarge the eyes approximately 10–15%, and give the eyebrows a stronger inward downward angle. |
| **B3** | **Skin colour is too red-orange.** The albedo reads as reddish terracotta, while the board has a golden, ochre-brown complexion. | Shift the base toward `#B57B48`, with warm light planes around `#C68D56`. Reduce red saturation and introduce more golden-yellow undertones. |
| **B4** | **Hair is over-modelled.** The numerous individual sculpted locks create a busy, glossy silhouette. The board treats the hair as a nearly unified black graphic mass. | Consolidate into roughly 8–12 dominant clumps, broaden the fringe, simplify the crown and retain a few distinctive silhouette spikes. Target `#1C1B19` with restrained accents around `#292723`. |
| **B5** | **Eyes and eyebrows lack graphic definition.** The model's realistic eyeballs, visible sclera and fine brows weaken Mateo's illustrated identity. | Use thicker, solid brows `#211B15`, dark brown irises `#382619`, warm ivory sclera `#EEE3CF`, a strong upper eyelid and one controlled catchlight per eye. |
| **B6** | **Clothing construction is too detailed and thin.** The model has realistic wrinkles, narrow hood edges, prominent drawstrings and a bright white shirt. The board has broader, cleaner shapes and a substantial hood. | Thicken and widen the hood, simplify folds into a handful of intentional shapes, remove or minimise the drawstrings, and recolour the shirt to warm cream `#E1D4BC`. |

## The three changes that would close most of the gap

### 1. Implement illustrated ink linework — A1
The single biggest missing visual element. Prioritise silhouette, facial features and important clothing boundaries. Maintain consistent screen-space thickness during animation.

### 2. Replace PBR lighting with art-directed cel shading — A2 + A3 + A4
Build a shared toon-lighting model with authored shadow colours and minimal specular. This should eliminate much of the sculpted, plastic quality immediately.

### 3. Correct the character palette — B1 + B3 + B6
The combination of **petrol-blue hoodie, golden-brown skin, near-black hair and warm ivory shirt** is fundamental to the board's identity.

---

**My production recommendation:** Implement those three changes before commissioning any substantial remodelling. Render the same three-quarter bust pose against parchment, with the camera mirrored to match the board, and reassess the face and hair at that point.

For the film and game, I would retain one shared character asset and palette, with a higher-quality linework and compositing pass for the film and a cheaper equivalent for gameplay. The existing model is a viable foundation for both.