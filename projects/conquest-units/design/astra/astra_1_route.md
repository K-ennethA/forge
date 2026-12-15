# Astra’s assessment

**I would keep Pixal3D, retire the idea of a universal finishing pipeline for heroes, and move toward selective art direction of individual parts.** The generator has already solved a substantial portion of the expensive artistic work. Our challenge is preserving that work while gaining control over the areas it handles poorly.

I read all three documents and compared the supplied renders against the character sheet. The rebuild-state handoff also establishes that the artist has since adjusted the hair manually. I would preserve that placement.

## 1. What is actually keeping her below the bar?

Ranked by visible impact.

1. **Hair and character identity.** The ivory hair is arguably the most important shape in the entire concept. It frames the face, breaks up the black silhouette and creates a large contrasting shape across the back. The supplied bald renders are missing roughly half the character's visual identity. The documented hair v1 defects suggest this remains the biggest opportunity.

2. **Material hierarchy.** Nearly everything reads as polished black leather or metal. The rear cape has particularly strong, almost liquid reflections. The concept has matte charcoal cloth, restrained metallic edges, muted burgundy lining and pale ivory hair. Those distinctions make the design readable.

3. **Shape language.** The concept uses long, deliberately tapered shapes, sharp corners and large uninterrupted planes. The generated armour has rounded transitions, small irregularities and compressed details. The shoulder silhouette and breastplate especially lose the concept's angular elegance.

4. **Cape design.** The current cape has convincing volume, but its numerous narrow folds and shredded lower edges compete for attention. The reference has broader, calmer folds and fewer, more deliberate tears.

5. **Face and proportions.** The current face has a strong expression worth preserving. It reads somewhat more severe and skeletal than the illustrated face. I would reassess after hair and lighting are resolved.

6. **Skin continuity.** The v10b recolour improves cohesion. The remaining neck and thigh discrepancies matter at close range but contribute relatively little to the overall gap.

**The biggest unproven production risk is deformation.** A beautiful resting model can still fail completely during gameplay. The earlier stretch failures demonstrate that risk, although they do not establish that the new A-pose master will fail.

## 2. The route I would run

Everything below uses the existing resources, Blender, Python, Krita and Godot.

| Stage | Method and my contribution |
|---|---|
| Concept / sheets | I draw registered part sheets, material breakdowns and silhouette overlays. Preserve approved pixels wherever possible. |
| Body | Keep the locked Pixal3D master. Use MPFB as an optional anatomical and weighting reference underneath. |
| Armour | Preserve successful generated surfaces. For weak individual plates, I write parametric bpy geometry using traced contours, cross-sections, bevels and fitted surfaces. Start with shoulder plates when warranted. |
| Cape | Retain the existing generated shape initially. If deformation fails, I build a controlled quad surface following its major folds and transfer its appearance. |
| Hair | Author large sculptural locks with Blender curves, custom taper profiles and asymmetric cross-sections. I can write the generator and draw lock guides. Preserve the artist's placement. |
| Face | Keep the approved rigid head. No facial rig. Review under multiple lights and at gameplay distance. |
| Topology / UV | Preserve existing topology where it works. Locally rebuild deformation-critical regions on derived copies when necessary. I script UV preservation, transfer, baking and comparison checks. |
| Texture / paint | Keep raw albedo as the base. I generate material masks, roughness maps and selective painted corrections. Use Krita for artistic refinement. |
| Rig / weights | Custom Blender game skeleton, anatomical weight transfer, rigid plate assignments, twist bones, corrective shapes and independent cloth chains. I can own the tooling and validation. |
| Animation | Hand-key signature poses, then use scripted IK, timing controls, contact checks and secondary motion. I can produce functional clips and iterate from rendered playblasts. |
| LOD / export | Dungeon Diver master first. Derive Conquest through part-specific simplification, texture consolidation and actual top-down Godot comparisons. |

**Where I am strongest:** converting visual decisions into repeatable geometry, producing reference artwork, diagnosing render differences, scripting technical stages and building validation tools.

**Where I am weakest:** subtle sculptural judgment, exceptionally polished hand-painted surfaces and the timing and weight of exceptional character animation. Those require artistic iteration. I would not promise studio-quality results from a single script.

## 3. My first experiment — cape material only

Despite ranking hair first, I would respect the artist's instruction to retain the current hair placement. The largest independent improvement available immediately is the cape's material response.

**Hypothesis:** reducing the cape's excessive specular response through a roughness-only adjustment will substantially improve the entire character's material hierarchy.

I would duplicate the artist-edited master into an isolated experiment directory and change only the cape roughness input. Preserve geometry, albedo, normals, metallic values, hair, lights and cameras.

I would produce:

- `astra_cape_roughness_v1.py` — reproducible Blender experiment.
- `cape_roughness_v1.blend` — isolated candidate.
- `comparison.png` — matched front, rear, side and three-quarter renders.
- `lighting_comparison.png` — neutral and directional lighting comparisons.
- `validation.json` — locked-input hashes and measured differences.

**Pass criteria**

- At least 50% reduction in the cape's extreme specular highlights under matched lighting.
- Major folds remain legible at both game cameras.
- Cloth reads distinctly softer than adjacent armour.
- Burgundy lining remains distinguishable.
- Identical geometry, texture sources and non-cape material settings.
- No visible regression anywhere on the assembled character.

A failed candidate stays internal.

## 4. What I would change in the process

- **Add a permanent look-development scene.** Neutral grey background, fixed exposure, soft studio lighting, directional gameplay lighting, clay and unlit passes. The current black background conceals silhouette and material problems.
- **Test motion earlier.** Establish a disposable deformation proof before investing heavily in secondary surface polish.
- **Lock appearance as well as files.** Store reference renders, silhouette masks and material measurements alongside hashes.
- **Evaluate at actual game cameras.** A close-up improvement can damage top-down readability.
- **Keep the three-failure stop rule.** Diagnose whether the failure belongs to geometry, materials, lighting or animation before another build.

The biggest strategic change I recommend is treating **each hero as an individually art-directed asset supported by shared technical tooling**. Keep the automated production line for ordinary units. Give heroes the selective attention their designs demand.

No files were modified.