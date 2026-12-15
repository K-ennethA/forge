# Character generation, parts, rigging, retopo and stylized faces: tool scan (2026-10-27)

Scope: tools that could replace or fix the weak stages of the current route
(AI turnaround -> Pixal3D multi-view (local, 12 GB) -> raw mesh that looks good but is fused, dense, arms-down,
with painted eyes/lashes). Target: LoL / Marvel Rivals-level stylized heroes, rigged for Godot, face blink + jaw,
cape and hair with secondary motion.

How to read the evidence labels:
- **[VENDOR]**: the claim comes from the vendor or an affiliate or reseller blog. It is marketing until we test it.
- **[PAPER]**: the authors' own benchmark. It is not independent.
- **[3RD]**: an independent write-up or review, one person's test.
- **[OLD]**: older than about 6 months (before May 2026). It may be outdated.
- *(summary)*: read through a search summary only, not opened.

The general finding up front: **I found no independent, head-to-head benchmark of stylized/anime characters
across generators in 2026.** Every "best tool" list is either a vendor page or a reseller page. The only
trustworthy ranking for this project is our own test on the Vampire Warrior sheet.

---

## 1. Generation sources (image / multi-view -> 3D)

| Rank | Tool | Output | Runs on our box? | Cost / licence | Evidence |
|---|---|---|---|---|---|
| 1 (keep) | **Pixal3D multi-view** (Tencent ARC + Tsinghua, SIGGRAPH 2026) | Triangle mesh + PBR GLB, pixel-aligned to the input views, 4 views (front/left/back/right), one shared `fov` (default 20) | **Yes, local** (already in use; ComfyUI native since 2026-09-08; INT8 weights for lower VRAM) | MIT code + weights; the DINOv3 encoder is under the DINOv3 licence | [PAPER] Toys4K CD 5.27 -> 4.16 going from 2 to 6 views. The artist's own verdict that the raw output beats every finished build counts for more than anything below. [comfyui-wiki](https://comfyui-wiki.com/en/news/2026-09-09-pixal3d-multiview), [arXiv 2605.10922](https://arxiv.org/pdf/2605.10922) |
| 2 | **Hunyuan 3D 3.1** (Tencent, hosted) | 1536^3 geometry, **up to 8 input views**. The Studio around it adds PolyGen auto-retopo, part split (P3-SAM/X-Part), SeamGPT UVs, 4K PBR, A-pose standardisation and a humanoid auto-rig | **No: hosted / API only.** No weights for 2.5, 3.0 or 3.1 | 20 free generations a day on the global site; Tencent Cloud API is paid. Check the hosted terms (the open 2.x weights exclude the EU, UK and South Korea) | [3RD] One 2026 indie pipeline calls its quad base mesh "80-90 % production-ready" on a Plague Doctor character ([top3d](https://www.top3d.ai/learn/ai-3d-character-pipeline-2026)). [PAPER] Hunyuan3D Studio report: the A-pose figure and the rig are qualitative only ([arXiv 2509.12815](https://arxiv.org/html/2509.12815v1)) [OLD, Sep 2025]. Versions: [triposr.org](https://triposr.org/blog/hunyuan3d-versions), [cinevva timeline](https://app.cinevva.com/guides/ai-3d-model-generation-timeline-2026) |
| 3 | **Meshy 7** (2026-08-12) / Meshy 6 | Multi-view (main view + up to 3 extra views, 2026-08-07). **A-pose / T-pose option**, triangle or quad "Smart Topology" remesh, PBR, native 8K base colour (paid), built-in humanoid auto-rig + animation presets | **No: hosted / API** | Pro is about $20/mo with commercial rights. **Free-tier output is CC BY 4.0.** 20 credits per generation (25 for Ultra); remesh 5-20 credits | [VENDOR] Meshy 7's alignment scores (81 % proportion, 59.8 % surface detail). [3RD] One creator saw better fabric folds than Meshy 6 ([hackernoon](https://hackernoon.com/gpt-6-astra-vs-meshy-7-for-3d-creation-what-three-creator-workflows-reveal)). An independent face test found that Meshy 6 softens the eyes, nose and lips ([vitalify](https://www.vitalify.asia/en/blog/ai-image-to-3d-generators-comparison)). Pricing: [docs.meshy.ai](https://docs.meshy.ai/en/webapp/pricing) |
| 4 | **Tripo P2 / H3.1 / P1** (VAST) | **P2: native quad output as FBX** (up to 25k quads / 50k tris); P1: low-poly tris in seconds; H3.1: the high-detail flagship. Studio adds segmentation + part completion, retopo and auto-rig | **No: hosted / API** | Pro is about $19.90/mo; free tier is CC BY with no commercial use; API credits are billed separately | [VENDOR/reseller] Only quad-mode and polycount specs; nothing on faces ([3daistudio P2 vs P1](https://www.3daistudio.com/blog/tripo-p2-vs-tripo-p1-comparison), dated 2026-08-31) |
| 5 | **Rodin Gen-2.5** (Hyper3D/Deemos, 2026-05-26) | Raw (over 10M polys), **quad presets 4k/8k/18k/50k**, Smart Low-Poly, 4K PBR, BANG part decomposition, region edit | **No: hosted / API** | Paid plans | [VENDOR] Its reputation leans photoreal rather than stylized; no public benchmark ([runware topology guide](https://runware.ai/docs/models/hyper3d-rodin-gen-2/guides/topology-and-polygon-budget)) |
| 6 | **TRELLIS.2-4B** (Microsoft) | Mesh + full PBR (albedo, metal, rough, normal, opacity) at 512^3 / 1024^3 / 1536^3. Pixal3D already ships a TRELLIS.2-backbone variant | Marginal: 24 GB is the commonly cited figure; low-VRAM 512^3 or 1024^3 may fit in 12 GB; Linux-tested, Windows "limited" | MIT + DINOv3 licence | [3RD] "Severe colour drift on flat / vector-style illustrations", which is bad for anime sheets ([AssetFurnace README](https://github.com/Bingeljell/image-to-3dlab)). [HF card](https://huggingface.co/microsoft/TRELLIS.2-4B/blob/main/README.md) |
| 7 | **Hunyuan3D 2.1 / 2.0-mv** (open) | 2.1 shape + PBR paint; 2.0 has a multi-view shape model (2mv) | Shape only: yes (about 6-10 GB). 2.1 paint needs about 21 GB: **no** | Tencent Community Licence (excludes the EU, UK and South Korea) | Superseded by 3.x and by Pixal3D for our purpose. [ComfyUI docs](https://docs.comfy.org/tutorials/3d/hunyuan3D-2) [OLD] |
| watch | **StdGEN** (CVPR 2025) / **StdGEN++** (Jan 2026) | **Anime-specific**: single image -> **A-pose** -> body / clothes / hair as separate decomposed layers. StdGEN++ adds a separated iris/skin texture layer | StdGEN code + weights are out (`--low_vram` flag); StdGEN++ code not found | Apache-2.0 code, but **the checkpoints are "for research purposes only"**, so not usable for shipping | [PAPER] Resolution is a known limit; a survey calls it about 3x slower than CharacterGen ([survey 2603.28365](https://arxiv.org/html/2603.28365v1)). [github](https://github.com/hyz317/StdGEN), [arXiv 2601.07660](https://arxiv.org/abs/2601.07660) |
| watch | Hunyuan3D-Buffalo 1.0 (Aug 2026), DreamCharacter-1 (Jul 2026) | Unified generate / edit / part model; "product-ready" character post-training | No release found | n/a | Papers only ([2608.02711](https://arxiv.org/abs/2608.02711), [2607.07817](https://arxiv.org/abs/2607.07817)) |

Answers to the sub-questions:
- **Quad / clean topology at generation time:** Tripo P2 (native quads), Rodin Gen-2.5 (quad presets) and Meshy (quad
  remesh). These are uniform surface-following quads. The cinevva timeline and AssetHub both say plainly that **none of
  them places the concentrated edge loops faces or shoulders need for deformation**
  ([cinevva](https://app.cinevva.com/guides/ai-3d-model-generation-timeline-2026), [assethub](https://assethub.io/blog/ai-retopology)).
- **A- / T-pose output:** Meshy (a pose toggle) and Hunyuan Studio (A-pose standardisation of the input image). StdGEN
  normalises to A-pose too. For us the cheapest fix is free: **have the image model draw the turnaround in A-pose**
  before Pixal3D. That is all Hunyuan's "A-pose standardisation" is, an image-space step.
- **Anime / character specialists:** only StdGEN/StdGEN++ (research licence) and AniGen (see Q3). No commercial
  generator is anime-specialised beyond prompt presets ([meshy anime page](https://www.meshy.ai/3d-tools/anime-character-generator) [VENDOR]).

## 2. Part-aware generation and segmentation

| Rank | Tool | What it does | Hidden-surface completion? | Runs locally? | Licence / evidence |
|---|---|---|---|---|---|
| 1 | **Split in 2D before generation** (practice, not a tool) | Draw each part (body without cape, cape, hair, collar, sword) as its own turnaround and generate each separately; the top3d pipeline used 9 parts | **Yes, by construction**: the body sheet shows the body under the cape | Yes (Pixal3D) | [3RD] [top3d](https://www.top3d.ai/learn/ai-3d-character-pipeline-2026). We already have `v6_nocape` / `v7_bald` refs, so this is half started |
| 2 | **Hunyuan3D-Part: P3-SAM + X-Part** | P3-SAM segments any mesh; X-Part regenerates each part inside its bounding box, with "plausible internal structure" | X-Part: partial (it regenerates parts rather than inpainting) | Open, but **a light version** (the full version is in Hunyuan3D Studio); VRAM not stated | [PAPER] P3-SAM 60.77 vs PartField 54.52 on the "Human" class; X-Part CD 0.11 vs 0.17 ([HF](https://huggingface.co/tencent/Hunyuan3D-Part), [Studio report](https://arxiv.org/html/2509.12815v1)) [OLD, Sep 2025] |
| 3 | **Tripo Segmentation + Part Completion** | Segment a finished mesh (v2: semantic, adjustable granularity), then close each part watertight | Yes: it closes the cut surfaces; quality under a cape is unknown | Hosted (about 40 + 50 credits) | [3RD] One user found "many flaws, extensive manual correction" ([tripo blog](https://www.tripo3d.ai/blog/auto-split-model-into-parts) [VENDOR], [scenario](https://help.scenario.com/articles/9861107995-tripo-segmentation-the-essentials)) |
| 4 | **Rodin BANG / "Bang!"** | Generative exploded-view part split (2-12 parts), also works on external meshes | Generative, so partly | Hosted | [VENDOR] [scenario](https://help.scenario.com/articles/7603337491-rodin-hyper3d-bang-the-essentials) |
| 5 | **HoloPart** (ICLR 2026) | Amodal completion: given part masks on a mesh, it completes each part's hidden geometry | **Yes, this is its whole purpose**, but it depends heavily on the mask quality | Open code (VAST); VRAM unknown | [PAPER] [arXiv 2504.07943](https://arxiv.org/pdf/2504.07943) |
| 6 | OmniPart (SIGGRAPH Asia 2025), PartCrafter, PartPacker (NVIDIA), CubePart / MegaParts (2026) | Generate objects as parts from one image | Yes (complete parts) | PartPacker is under the **NVIDIA non-commercial licence**; the others vary | Object-centric benchmarks (furniture, toys). **None is tested on clothed characters or capes.** The ICLR 2026 Part-X-MLLM paper notes that all of them share one global latent, which suits layered garments badly ([search](https://arxiv.org/html/2509.16768)) |

Honest read: **no tool reliably peels a fused cape off a generated body and rebuilds the back underneath at our quality
bar.** The robust answer is to never fuse them: generate the parts separately from part sheets. Use segmentation
(P3-SAM, free and local) only to auto-label rigid armour plates for weighting, not to rebuild geometry.

## 3. Rigging the mesh as-is

| Rank | Tool | Output | Local? | Licence / cost | Evidence on armour / cape / hair |
|---|---|---|---|---|---|
| 1 | **SkinTokens / TokenRig** (VAST + Tsinghua, Feb 2026; the successor to UniRig) | Skeleton + skin weights in one autoregressive pass, any topology | **Yes**: UniRig-family inference needs 8 GB or more; Windows not documented (spconv, flash-attn); hosted at $0.30 per rig via PiAPI | MIT (UniRig repo) | [PAPER] +98-133 % skinning accuracy over prior methods. It names UniRig and MagicArticulate "bleeding artifacts in skinning". Nothing on capes. [arXiv 2602.04805](https://arxiv.org/abs/2602.04805v1), [UniRig repo](https://github.com/VAST-AI-Research/UniRig), [PiAPI](https://piapi.ai/en/skin-tokens-api) |
| 2 | **Puppeteer** (NeurIPS 2025) | Skeleton + skinning + animation | Open code | Research | [PAPER] Beats UniRig and MagicArticulate on skinning in the SkinTokens tables ([NeurIPS](https://proceedings.neurips.cc/paper_files/paper/2025/file/689cffc97600f9deb8374fc8fa918b8e-Paper-Conference.pdf)) [OLD] |
| 3 | **AccuRIG 2** (Reallusion, free) | Humanoid skeleton + weights; "segregates skin weights for rigid accessories" (good for armour plates); free Rigify converter add-on | Yes, Windows standalone (needs a free ActorCore account to export) | Free; **the free tier rigs ONE mesh only** (multi-mesh needs CC) | [3RD] The top3d pipeline used it plus about 30 min of weight paint; wrists had buggy weights ([80.lv](https://80.lv/articles/reallusion-launches-free-rigging-tool-accurig-2-0)) [OLD] |
| 4 | **Meshy / Tripo auto-rig** | Humanoid rig + animation library | Hosted | Credits | [VENDOR] Meshy needs A-/T-pose and fewer than 300k faces; it wants a remesh first ([docs](https://docs.meshy.ai/en/webapp/guides/3d-model/rigging)). Meshy itself says hero characters "may still want manual weight cleanup" |
| 5 | **AniGen** (VAST, SIGGRAPH 2026) / **Rigel3D** (May 2026) | Generate mesh + skeleton + skin **together** from one image | AniGen: open, MIT, about 23 GB of checkpoints (VRAM unknown); Rigel3D: no code | MIT / n/a | [PAPER] Rigel3D beats Puppeteer/Anymate on joints and skinning. Both regenerate the mesh, so they **would replace Pixal3D's look**, not rig it ([AniGen HF](https://huggingface.co/VAST-AI/AniGen), [Rigel3D](https://arxiv.org/html/2605.13129v1)) |
| pose | **Make-It-Animatable** (CVPR 2025) | Rig + skin + **pose-to-rest transform** (arms-down -> rest pose) in about 1 s; mesh or splats | Open code (last push May 2025); ComfyUI node exists | Research code | [PAPER] [arXiv 2411.18197](https://arxiv.org/html/2411.18197v2) [OLD]. The better pose fix is still to generate in A-pose (Q1) |

Honest read: **every auto-rigger is evaluated on body skeletons.** None reports quality on capes, long hair or rigid
plate armour. Expect to (a) auto-rig the body, (b) bind rigid armour plates 100 % to one bone each (P3-SAM labels or
AccuRIG's rigid-accessory mode), (c) give the cape and hair their own bone chains (spring bones / Godot physics), and
(d) hand-check the shoulders. A separately generated cape and hair (Q2 rank 1) makes (c) trivial; a fused cape makes
it impossible.

## 4. Retopology that keeps the look

| Rank | Tool | Notes | Local? | Cost |
|---|---|---|---|---|
| 1 | **Quad Remesher** (Exoside) + a high-to-low bake from the raw mesh | The industry default auto-retopo. Supports **guide curves, density painting and symmetry**, which is how you force loops around eyes, mouth and shoulders. The raw Pixal3D mesh stays the bake source, so silhouette and paint come back via albedo + normal bake | Yes, Blender add-on, offline; can be scripted | $109.90 perpetual (Blender only) / $139.90 all apps / $22.99 per 3 months ([exoside](https://exoside.com/quadremesher/quadremesher-buy/)) |
| 2 | **Hunyuan PolyGen / Tripo / Meshy / Rodin retopo** | Uniform quads, triangles on Hunyuan by default (via AssetHub); no anatomy loops; GLB export triangulates (use FBX) | Hosted | 5-75 credits ([assethub](https://assethub.io/blog/ai-retopology)) |
| 3 | Instant Meshes / Blender QuadriFlow | Free; weaker on thin parts and no guides | Yes | Free |
| watch | Neural artist-mesh generators: QuadGPT (ICLR 2026), Q-MAGIC (Oct 2026), QuadLink, Mesh-Pro, MeshMosaic (CVPR 2026), Strips-as-Tokens (SIGGRAPH 2026) | Research; low face-count limits; deformation-aware loops are not their goal | Mostly not released / not verified | n/a ([Q-MAGIC](https://arxiv.org/html/2610.19777), [QuadGPT](https://mlanthology.org/iclr/2026/liu2026iclr-quadgpt/)) |

What people actually do in 2026 (the evidence is thin; no GDC 2026 talk turned up):
1. Split the character into parts in 2D first (9 parts for the Plague Doctor).
2. Generate each part, keep the best of 3-4 rolls, and do a light sculpt cleanup.
3. Run the vendor auto-retopo, then **a hand Retopoflow pass on the joints and eyes**.
4. Unwrap, bake normal + AO (Cycles selected-to-active), re-texture in single-view projection (multi-view
   projection "hallucinated on faces").
5. Run AccuRig, then about 30 min of weight paint.
6. Add physics bones for loose cloth.

Source: [top3d](https://www.top3d.ai/learn/ai-3d-character-pipeline-2026) [3RD, one author].
Everyone agrees on one point: deforming characters need a manual loop pass at the face and shoulders; weights cannot fix edge flow
([assethub edge flow](https://assethub.io/blog/edge-flow-ai-3d-characters), [wavect](https://wavect.io/blog/ai-3d-model-generators-game-development-2026/)).
**I found no 2026 case where an auto pipeline alone produced a LoL/Rivals-grade animated hero.**

## 5. The stylized face (match the face panel, plus blink and jaw)

| Rank | Option | What it gives | Licence / cost | Fit for us |
|---|---|---|---|---|
| 1 | **Generated head as the bake source + a STYLIZED quad template wrapped onto it** (replacing MPFB) | Anime-proportioned quad heads with eye and mouth loops and some with shape keys: Superhive "Stylized Anime Male/Female Head Base Mesh" (about 8.9k quads, Blender facial rig, mouth shape keys; **blink not listed**), Etsy shoujo heads with viseme + blink | About $20 on Superhive, listed "Royalty Free": **read the licence page before buying**; Etsy/VRChat assets are often personal-use only | The MPFB failure came from realistic proportions and dials. A template that already has anime proportions moves much less in the wrap, and the look comes from baking the Pixal3D head, not from template dials ([superhive](https://superhivemarket.com/products/stylized-anime-male-head-base-mesh-3d-model-rigged-with-facial-rig-shape-keys)) |
| 2 | **Faceit** (Blender add-on) on whatever topology wins | Landmarks -> ARKit 52 shapes (eyeBlink, jawOpen, ...) + custom expressions on arbitrary characters; it has an anime-eye pivot workflow | Paid (about $70-100 on Superhive; **check Blender 5.0 support**, which I did not confirm) | It generates blink and jaw shapes on our own head instead of a template's. It needs real eyelid and lip geometry (not painted) ([docs](https://faceit-doc.readthedocs.io/en/latest/)) |
| 3 | **VRoid Studio head as a free template** | Anime head with VRM blendshapes (blink, A/I/U/E/O, and reportedly ARKit perfect-sync), MIT VRM Blender add-on, Godot path via GLB | Free; commercial use of VRoid-made models is allowed per the VRoid help centre (**I could not open that page, 403; verify it**) | A licence-safe anime topology + blendshape set to wrap or transfer from. Do not use other people's VRoid models ([help article](https://vroid.pixiv.help/hc/en-us/articles/360008211814-Can-I-use-VRoid-Studio-for-commercial-purposes-)) |
| 4 | Reallusion **CC5 + Headshot 3** (Aug-Sep 2026) | Image -> rigged head with the HD facial profile, a stylized proportion editor | $299+ perpetual, plus subscriptions from 2026; **check the game-export licence terms** | Strong rig, but a realistic base; stylized needs sculpting. Windows only ([Reallusion mag](https://magazine.reallusion.com/2026/08/31/mastering-stylized-characters-with-character-creator-5-headshot-3/)) [VENDOR] |
| research | OmniFaceRig (Jun 2026): auto FACS rig, up to 155 blendshapes, plus teeth, gums and tongue on any topology; RegHead (Jul 2026) | Exactly what we want, **but no code found** | n/a | Watch ([2606.08043](https://arxiv.org/abs/2606.08043)) |

Generation side: no head-specific stylized generator turned up. The working practice is the one we already have:
**generate the head separately from head-only, aligned, mirrored views**, then roll it several times and Codex-pick
the best.

---

## Recommendation: what to test first on the Vampire Warrior

One variable per test; the raw Pixal3D output stays the look reference and the bake source in every arm.

### Test 1 (HEAD): swap the topology source, keep the Pixal3D surface
- **Replaces:** the MPFB wrap + dials (the cause of the generic-realistic face).
- **How:** take the approved raw head (bald pass), and build two arms from it, both shrinkwrapped and baked
  (albedo + normal, 4K) from the raw head:
  - **A:** Quad Remesher with guide curves around the eyes, mouth and jaw (about 8-12k quads), then open the eye sockets
    and drop in eyeballs, then Faceit eyeBlink_L/R + jawOpen.
  - **B:** a stylized anime template head (Superhive, about $20 after the licence check, or a free VRoid head) wrapped
    onto the raw head, keeping its loops and shape keys.
- **Runs:** local; costs $110 (Quad Remesher) + about $20 (template) + Faceit, or $0 with VRoid + QuadriFlow at lower quality.
- **Success:** a face-panel side-by-side at the game camera where Codex and the artist cannot pick the retopo'd head
  from the raw head; full blink closure with the painted liner riding the lid; jaw open showing a mouth interior; no
  tearing at 3/4 view.

### Test 2 (BODY): parts and A-pose at the source, then rig the pieces as they are
- **Replaces:** the fused single mesh and the arms-down pose (both the voxel remesh and the hand rebuild existed to fight these).
- **How:** the image model redraws the turnaround **in A-pose** as separate sheets:
  - the body + armour without the cape (the `v6_nocape` refs are the start);
  - the cape (front/back);
  - the hair shell;
  - the collar;
  - the sword.

  Run Pixal3D on each, then Quad Remesher + bake per part, then rig the body with **SkinTokens / UniRig (local, MIT, 8
  GB or more)** against **AccuRIG 2 (free)**. The rigid plates get bound to single bones, and the cape and hair get their
  own bone chains for Godot spring physics.
- **Runs:** local, $0 beyond Test 1's tools. The SkinTokens Windows install may fight back; the $0.30-per-rig PiAPI is the fallback.
- **Success:** the assembled parts read the same as the raw full-body Pixal3D preview at the game camera; a sword swing
  and a run with no plate bending, no cape-through-body and shoulders acceptable after 1 hour or less of weight fixes.

### Test 3 (SOURCE CHECK, cheap and parallel): is a hosted generator better than Pixal3D for this sheet?
- **Replaces:** possibly Pixal3D as the generator (only if a candidate clearly wins).
- **How:** run the same A-pose head and body sheets through:
  - **Hunyuan 3D 3.1** (8 views, 20 free a day; also try its PolyGen retopo + part split);
  - **Meshy 7** multi-view with A-pose + quad remesh + auto-rig;
  - **Tripo P2** quad FBX.

  The free tiers are fine for evaluation only (CC BY / no commercial use), so regenerate on a paid month if one wins.
- **Cost:** about $0-40 total.
- **Success:** a blind Codex + artist ranking against the face panel and the sheet at the game camera. A hosted tool
  replaces Pixal3D only if it beats the raw Pixal3D preview on face appeal AND arrives with usable quads or parts.
  Expect Pixal3D to hold on likeness, since it is pixel-aligned to our own views.

### Not recommended now
- TRELLIS.2 as the main generator: colour drift on flat art, and 12 GB is marginal.
- StdGEN and PartPacker: research or non-commercial licences.
- AniGen and Rigel3D: they regenerate the mesh and lose the look.
- Neural quad generators: not released.
- Mixamo: not researched for 2026 status.
