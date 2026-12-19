# Desert autofill from Elatia, Loutraki and the Gates Pass drive

This records the method behind **Hafren Greece Soft Fill - 12m road edges** on ACR build 26756580. The test driver confirmed that the softer transitions improved the track substantially. The original automated fill placed 528,038 objects. The current installed draft has 528,150 after 112 further additions, a 12 m visual gravel extension, and the smoothed Greece 360° landscape.

**Greece Style Fill (Classic)** applies the Hafren method to a full LiDAR route. **Greece Style Fill** now builds on that method with the [Gates Pass improvements](#desert-sections-17-december-2026). Choose it under **Autofill**, click **Apply fill**, and review the result in Plan or Driver view. New routes start with **Desert Dunes Fill**. Applying foliage preserves your choice of background. Save the draft when ready and use **Build & Install** to drive it. Undo restores the prior foliage.

## Source survey

Use the full Elatia route once, not its shorter overlapping stage variants. The sampled centre spline is approximately 12,218 m including possible approaches, while the game menu describes the full timed stage as roughly 11.6–11.7 km. Loutraki is a different world and was not surveyed as part of this fill.

1. Read the 522 Elatia generated cells from the researcher's own supported ACR installation, including the four large cells that require a 160 MiB per-file reader limit. Retain component names, serialized instance transforms, route station and side. The wide pass produced 1,567,315 raw foliage/PCG observations, before visibility, duplication and asset-reference uncertainties.
2. Sample the decoded original terrain triangles along road-normal cross-profiles. Integrate successive surface segments using `sqrt(horizontal_step² + height_change²)` and group records by this ground-following distance from the centre, without height categories or height-based exclusions. This approximates a measuring tape laid along the cross-profile; it is not necessarily a shortest surface geodesic. Five-metre route stations and 1–10 m outward steps were used, with samples attempted to 4 km horizontally. Of the raw observations, 1,409,414 received an approximate ground distance and 157,901 did not. Keep the missing observations in the results and report coverage rather than inventing distances.
3. Form 25 m source blocks and count candidate meshes separately by side and ground-distance band: 0–5, 5–10, 10–20, 20–40, 40–100, 100–250, 250–500, 500–1,000, 1,000–2,000, 2,000–4,000 and over 4,000 m. Estimate turn direction and 40 m heading change. The sample used 488 composition blocks; classify absolute heading changes below 10° as gentle, below 45° as bends, and the rest as tight. This sparse tight-turn class is not a comprehensive hairpin model.
4. Gather candidate asset identities, scale percentiles and same-mesh nearest-neighbour spacing. The asset association is inferred from package references rather than a complete property decoder. Some serialized records may be duplicated, hidden or attached to another route arm; static actors, decals, materials and procedural/runtime effects are not comprehensively mapped. Treat the tally as provisional observations, not a guaranteed inventory of visible objects or calibrated render density.

For the earlier near-road check, 4,762 of 5,595 cross-profile samples completed; a separate stratified wider sample completed 832 of 1,190, reaching approximately 2,345 m ground distance. Coverage declines with distance; the wide source survey should not be interpreted as equally complete at all bands.

## Destination and placement

The target was a Hafren Ridge LiDAR-derived stage. Additional Welsh Government DTM coverage supplied a measured exterior out to roughly 72 m horizontally from the road where available. The added terrain was emitted on a roughly 5 m grid, then sampled with 1 m road-normal profiles. Available destination ground, rather than source distance alone, limits where foliage can be anchored; the procedural mountains beyond it are a separate visual surround. Respect the published Welsh survey attribution and the starter-road credits when redistributing authoring data.

For each target 25 m section, calculate its heading class and choose a source block from the matching class, preferring the same turn direction when there are at least three matching blocks. If a class has no source blocks, use the implementation's documented adjacent-class fallback. Random seed `681211` fixes the block and placement choices. Use the source block's asset/side/band populations at full weight, with no count-based global thinning. For each asset, distribute requests in small local clusters based on twice the observed median same-mesh spacing, clamped to 0.6–6 m; select ground distances from source samples in the matching band when available. Scale is sampled from source p10/median/p90 proxies; rotation is random. Cluster shape and fallback samples are heuristics, not copies of the stock instance positions.

Invert the target cross-profile's cumulative terrain length to find the horizontal offset, sample the actual destination terrain, and reject missing ground or unsafe road clearance. Use a minimum 0.7 m pivot clearance and an additional scaled mesh-footprint clearance for trees. Overlapping road arms and sharp bends need explicit safeguards. The initial full-density result accepted 500,744 instances out of 576,098 requests; 75,191 were rejected for ground, road or ambiguous anchoring and 163 for tree-footprint clearance. These numbers describe this one draft, not a universal density target.

The user identified the wide green grass as inappropriate. Remove the 13,652 placements of `SM_WildGrassElatia01Wide`. The practical refill used seed `612121` to place approximately two smaller dry-straw assets and one Greece grass clump near each removed position, subject to ground and road clearance: 27,297 straw and 13,649 clumps were accepted, yielding 528,038 total placements. This refill is a design decision, not a measured original-game recipe.

## Soften the section boundaries

The first fill had visible lines perpendicular to the road because independent 25 m source sections were clipped at their ends. The pattern was especially visible where sections fan out on turns. With seed `121221`, give each placement its own longitudinal shift drawn from a normal distribution with a 22 m standard deviation. Clamp only at the ends of the route, so the placements can cross their original section boundaries. Interpolate the measured ground distance of the old position and invert that distance on the destination station's cross-profile to keep the lateral placement band on the same side. Reject a new location if it has no terrain, violates road or tree clearance, or projects more than 10 m away from its intended route station. Keep the prior placement in that case. Preserve the ID, mesh, scale, yaw and total population. On Hafren this moved 526,224 placements, left 1,814 at their old locations and produced a 17.50 m mean absolute station shift. The old section structure guided the mixture without creating hard edges in the final painting.

## Reproducing and extending the research

The original survey and intermediate JSON live in the stage lab research directory `greece-full-route-20261210`. `full_ground_profile_census.py` and `elatia-full-ground-census.json` record the wide ground-distance census. `contextual-layout.py`, `prepare-draft.py` and `soften-layout.py` in the Hafren showcases record the study's placement, dry-grass refill and reflow. The study saved its input hashes, seeds, exclusions and output counts in `layout.json` and `project-info.json`.

The app uses a frozen statistical profile to run the placement, refill and reflow steps on the open route. See the [profile contents and provenance](../app/sample-data/greece-soft-fill/README.md). The available terrain controls how far the fill extends. A route with a narrower survey can have a sparser and narrower fill than Hafren. The generated background remains a separate visual surround.

### Uniformly scaled surveys

When a route records a uniform survey scale, the same fill button scales the lateral distance bands and the expected population per 25 m section by that factor. The greater route length supplies the additional sections. A 1.15 scale therefore means an 82.8 m sampling reach on each side and roughly 32% more plants for comparable ground coverage. Plant sizes, local cluster spacing and road clearance use physical metres. The individual placements vary with the selected profiles and measured ground.

The driver liked the 115% Hafren experiment with 698,330 freshly generated foliage placements and a custom dune surround. That experiment matched the original Hafren count per unit area explicitly. The general fill uses the expected population per section, so it works from the scaled survey alone. For a GeoTIFF resized outside Contour, enter its multiplier when creating the project through the [automation API](../app/AUTOMATION.md).

Contour preview 31 integrated the Greece gravel atlas, pebble material substitutions and smoothed distant surround into the build. Those steps use the player's supported ACR installation. The shared Hafren painting includes the fitted route and editable placements. The survey and profile preparation remain research and developer tasks. Driving checks on additional routes are still open.

## Desert sections, 17 December 2026

The driver singled out the fuller desert planting on Gates Pass as an improvement. R3 and R4 shared this foliage. Use **Autofill → Greece Style Fill** for the new default or **Greece Style Fill (Classic)** to repeat the earlier fill. Review the preview before saving. Reapplying either preset replaces generated Greece plants and keeps manual placements. Use Undo to compare. The second pass uses the same installed desert palette and does not extend the survey, change the background or add pine forest.

### Both Greek worlds

Build 26756580 has 12 Greek selections. Elatia and Loutraki each have Full, Cut 1 and Cut 2 in both directions. Read both main maps and all 522 and 443 generated map packages respectively, including the cut and reverse areas. Check both direction splines, then use one full spline per world to count shared ground once. The 12 selections share these two landscapes. The 12.22 km and 10.77 km spline lengths include non-timed areas.

Use active transforms from grass containers, PCG partition actors and instanced foliage actors. Resolve component mesh imports and add owner translations. Exclude event actors, stamp inputs and the distant-tree layer. Of 212,859 distant-tree entries, 212,858 coincide with a primary placement within 1 cm in XYZ. Counting them separately would strongly overstate brush density. The primary populations include rocks and litter. The occupancy measure below only counts grass, flowering ground cover, boxthorn and trees.

Assign each centre to the nearest horizontal spline sample at 0.5 m spacing. Split by side, 25 m station intervals and offset bands. Within each full interval at 40–70 m, count occupied 5 × 5 m cells in station and lateral distance, out of 30 per side. This is a placement proxy. Bends, overlapping road arms, missing ground, plant size and camera visibility affect interpretation.

| Survey | Primary records | Occupancy p10 / median / p90 | Correlation 100 m apart | Opposite sides | p90 length above own median |
| --- | ---: | --- | ---: | ---: | ---: |
| Elatia | 1,567,315 | 27 / 60 / 100% | 0.52 | 0.20 | 293 m |
| Loutraki | 1,092,113 | 0 / 70 / 97% | 0.31 | 0.16 | 225 m |
| Gates Pass R2 | 401,636 | 37 / 60 / 80% | 0.20 | 0.34 | 200 m |
| Gates Pass R3 / R4 | 416,524 | 57 / 83 / 97% | 0.39 | −0.11 | 280 m |
| Gates Pass, editor default | 421,521 | 57 / 83 / 97% | 0.38 | −0.09 | 260 m |

Local context matters. Between the two middle start targets in Elatia the opposing flanks have medians of 43% and 20%. Earlier in survey order they reach 77% and 73%. Loutraki changes from 80% on both sides to 50% and 40% after the second middle target. Target positions locate areas of interest, without assuming exact timing boundaries. At 20–40 m both reference medians are already 100%. Loutraki contains many more pines and a different boxthorn distribution, so the experiment transfers the duration and independence of dense areas while retaining the dry Elatia palette.

### Implementation and limits

Keep the original turn-conditioned 25 m pass, wide grass replacement and 22 m softening. From that smoothed list retain a seeded sample of debris (24%) and grass or dry straw (76%). Keep scrub, rocks and trees. Use seed `7781` in placement order and retain the full list if sampling would leave it empty. This makes room for vegetation in the distance without adding to the total budget on this test route.

With seed `190317`, generate separate random control points for each side every 95–295 m. Interpolate three values for patch density, grass mix and scrub likelihood. Sample 20–71 m of scaled ground distance, enforce the existing terrain, clearance and neighbouring-turn checks, and prefer gaps with at least 1.65 m centre separation. Keep foreground openings and uneven runs of scrub. Crown overlap is possible. The extra pass only fills gaps within surveyed ground.

### Reproduction and acceptance

The driven stage also had a route-specific clearance filter around its roadside props. Starting with those 401,636 retained placements, the new section pass reproduced all 14,888 additions from 11 assets in the saved R4 build, including IDs, positions, yaw and scale. This isolates the contribution of the slope pass.

On the same full survey, call `greece_fill.start` without a preset and read all pages. The portable default has no Gates Pass prop layout. It started with 711,363 placements, retained 406,647 and added 14,874. All IDs were unique. The retained rows matched seeded sampling of the original Classic result exactly. The two versions matched at the three reported occupancy percentiles. The default deliberately targets fuller flanks than the Greek medians.

For future comparisons, record both sides by interval and count empty cells as well as dense runs. Check sight lines on bends, visible repetition in Driver view and performance on the target PC. The driver's assessment applies to the driven stage. Occupancy alone cannot verify rendering, visibility or frame times on another route.
