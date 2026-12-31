# Welsh Forest iteration log

[Contour 0.3.27 for Windows](getting-started.md#choose-your-ecosystem) includes Welsh Forest as **Forest Gravel**. These trials used successive builds on one installation. They document what appeared in offline replay and leave full driving and performance checks open. See the [engineering index](engineering.md), [performance study](stage-performance/README.md) and [review procedure](../build/StageInspection/README.md).

## Forest Gravel tyre continuity (source only)

A straight line can appear where dark tyre grooves stop together across the lane. Rebuild the saved route with the v5 Forest Gravel writer to regenerate the surface. The Windows 0.3.27 download and previously installed stages retain the earlier mapping. No new ecosystem fill or draft conversion is required.

The fine layers now shift by 20 and 10 repeats so their phases agree at both unit scale and 0.3 scale. The two coarse layers share a 96 m pitch centred on the route. At 1.5 m row spacing, each step is 1/64 of a repeat. Long routes shift by 60 repeats to retain half-precision detail. Denser surveys use a finer grid and shorter shifts. The tyre mask smooths bend intensity over distance and samples each wheel path at a different offset.

Check a dry replay at the same bend, camera angle and lighting before and after rebuilding. Look for abrupt changes across both wheel paths and along the shoulder. Offline mesh tests cannot determine which material layer caused a particular visible line.

## Method

Use the bundled Hafren Ridge survey for repeatable runs on bends, crests and cut banks. The 5.36 km [Welsh Government LiDAR and OpenStreetMap starter](../app/sample-data/starter-roads/README.md) includes approach and runout. This is an original route, with no claim to the exact competitive itinerary. Preserve the original road geometry, physical surface, timing and replay logic. The builder resolves meshes and material templates from the owner's supported ACR installation. Keep game assets and cooked packages out of the source tree. [Licensing and credits](licensing.md)

The survey ends around 16 m from the centreline. Generate an editable foreground and a non-colliding visual continuation. Use the same world-space stand and age fields on both sides of the join, thinner stands with distance and a broken transition to open hilltops. Ground checks use the actual triangle grade. Leave exposed soil where steep cuts would make plants float. Preserve hand painting. Keep the fresh-stage sun and sky isolation and stage-local soil controls. The final forest gravel treatment varies shoulder width and lateral wear on the Hafren South layered gravel material. It uses the matching Welsh roadside and terrain shader families with three original stage-local control maps. Surface rendering is separate from the cached collision mesh.

**Measured relief in the current source.** The [outer mesh builder](../app/dune_surround.py) now inserts the retained hill samples after preparing the forest grid, so the height blend uses the correct coordinates. The [regression test](../app/test_forest_fill.py) checks two measured points, exclusions and a closed join. Rebuild a full route with measured hills and check its skyline in ACR. The earlier replay observations below describe the builds tested at the time.

Keep the stock woody draw ranges. The previous bush pop-in failure rules out judging these changes from stationary frame times alone. Use the dense native encoder with its corrected hierarchy and a maximum of 224 slots per component. Preserve the legacy presets and individual edits. Keep the active scratch build on SSD, logs and review gallery separate, and all other installs intact.

## Survey width and the Welsh recipe

Forest Gravel in 0.3.27 uses the Hafren road and Welsh woodland. On a wide LiDAR apron, the forest continues across measured ground from 22 m out to the survey boundary, leaving space for manually placed items. Rebuilding such a draft can add trees and change shade or frame times. Narrow surveys retain the earlier exterior fill.

On the Kuri Bush forest sprint, separate runs at the pre-pavement revision and after the woodland changes matched on all 417,977 generated placements, 115,729 fitted outer placements, gravel and shoulder geometry, tyre collision and 360° terrain. The historical draft contained 66 fewer placements than either fresh fill. The test compared generation and lighting settings without driving or replacing the draft.

## Extended forest visibility

During a drive on a 7.51 km gravel sprint, the driver saw a band of detail appear close to the car and groups of trees appear on distant hills. The build had two independent limits. Wild grass and ribwort had a 76 m end distance. The trees shared a 640 m streaming radius with the ground cover, even when a hill was visible across a valley.

The source preview supports an opt-in experiment for prepared Forest Gravel routes. Authors preparing a new baseline can set `forest_visibility` to `extended` in the route metadata before creating a painting. Metadata is part of the survey revision. Editing an existing metadata file alone invalidates its saved paintings. This option has no editor switch. Routes without the setting, Forest Pavement and Desert Gravel keep their existing behavior.

| Ground detail | Standard start / end | Extended start / end |
|---|---:|---:|
| Stones and pebbles | 22 / 40 m | 70 / 105 m |
| Branch litter | 25 / 52 m | 75 / 125 m |
| Wild grass and ribwort | 42 / 76 m | 100 / 170 m |
| Dry grass | 60 / 95 m | 120 / 195 m |

These are authored component distances. The extended groups use an LOD distance scale of 1.0. Materials and game quality settings affect the visible transition. The seven Welsh tree meshes load with the Forward route and retain their own detail levels, material transitions and shadow rules. Willow, small plants, course markers and spectators still use the local grid. More tree groups stay resident, which may increase loading time and memory use.

The writer records `forest_visibility: 1` and counts the tree groups in `horizon.route_tree_groups`. A mismatched writer forces a full painting build. Camber edits reuse the installed streaming layout. Check every tree group for exactly one registration alongside Forward and verify local groups against their original coordinates. Run the [moving comparison](stage-performance/README.md#6-the-test-that-can-decide-the-performance-question) at driver height before assessing frame times or accepting the visual change.

## Trials

1. Baseline generated 199,250 editable placements in 16.4 seconds. The first build rejected an obstructed finish gate at 5,238 m. Small branches were treated as obstacles. Reserve clear space at both gates, the advance board and the stop control.
2. Revised fill generated 198,229 placements in 16.3 seconds. The offline planner fitted 20 course fixtures. Synthetic tests covered the hill boundary, deterministic/manual spacing, slopes, legacy presets, soil and fade logic. The first live launch found a stale third-party menu. Refresh through Quick Drive after a new installation when MenuStatus reports Needed. All 19 dry-noon replay samples then reported nearby instances. First-pass Elatia gravel and the pale banks looked too dry.
3. The second build seated 93,394 patches from 1,498,496 root samples, including 2,518 resized at creases. It grouped 33,442 background trees into 989 cells instead of 2,787. The measured route retained its 198,229 placements. The package shrank from 1,039,978,892 to 804,043,028 bytes. Swapping texture families on the Greek parent darkened the banks but left the wrong road. Four elevated views at 3,070 m showed open hilltops beyond the plantations.
4. Switch the complete shader family to Hafren South. Supply new local masks in place of native tile inputs and keep fresh sun/sky settings. Limit the draw distance of small stones, debris and low vegetation only. The writer verifies the serialized detail ranges on game build 26756580. Older forest overlays require a fresh build before incremental reuse.

The review targets visual continuity, correct materials and evidence of streaming. A road at rest does not test driving hitches or motion-dependent pop-in. For future iterations, stage dressing and camera planning consumed 115–136 seconds of the first two successful cooks. During composition studies on disposable test drafts leave optional crowd dressing out, then restore it and inspect before delivery.

## Replay clearance on Kuri Bush

On a 7.51 km Kuri Bush survey, six pieces of fallen branch litter overlapped two planned camera positions near 3,818 m and 6,100 m from the start of the survey. The camera planner treated each as an upright prop, although the ground fitter lays these twigs on the verge. The first build stopped at the clearance check.

Forest writer 10 treats the generated branch mesh at its normal scale as ground cover for [replay sightlines](../app/replay_cameras.py). The footprint still reserves space for course markers and spectators. Manual props, enlarged branches, trees, terrain and crowd checks keep their previous rules. Rebuild older forest drafts to refresh the replay plan.

## Kuri Bush wet gravel and distant ridges

On this 7.51 km route the driving mesh meets the Welsh roadside transition directly. The initial local gravel adjustment reduced the brightness of the lane layers to 64% but left the shoulder linked to the brighter reference material. Continuous coordinates and normals did not guarantee matching colours. A driver's wet-road screenshot made the boundary particularly easy to see.

The [ground writer](../app/ground_masks.py) now links the shoulder to the same local gravel instance through its own Welsh roadside parent. Sharing the colour alone left the line visible under a puddle. At 338 m with full wetness, tests of the roadside blend showed a sharp moss cutoff with the original (1, 1, 2, 3) and too little soil at half those values. Use (0.62, 0.62, 1.24, 1.86) on the local roadside parent. This leaves the actual road material, tyre wear and wetness controls alone. The edge and outer soil retain their shared terrain masks. Verify the chain in the packaged output and check it in ACR at both zero and full wetness with no snow. Verify that the lane, road profile, timing lines and painted objects remain unchanged.

The original outer terrain combined small creases with a coarse lattice. This made distant slopes look angular in silhouette and in direct light. Forest surround 6 [smooths the actual ridge heights](../app/dune_surround.py) after the planted zone, increases coverage of the first visible crest with 27 m sampling out to 900 m and derives the distant shading normals from that same surface. The green material is unchanged. Keep the original vertex heights through 365 m from the survey rim. Refit exterior vegetation to the resulting triangles. Additional points farther away can change which diagonal divides a square of measured samples. On Kuri Bush the surround went from 202,678 to 221,738 triangles. The lighting remains isolated. Rebuild a saved forest draft to pick up forest writer 11 and gravel profile 4. Replanting is unnecessary.

### Moving replay comparison with Kuri Bush

On 26 December 2026 the same PC ran all stages in offline Free Practice with the Fabia Rally2, clear noon, dry road, no snow, 1920 × 1080 and a 75 Hz display with VSync. Each sample followed the local road centreline for 320 m at 20 m/s using the same 82° road camera, moving streaming source and replay settings. Three runs cover 960 m per stage. Kuri Bush starts at 780, 2,040 and 6,230 m, Hafren South at 1,000, 2,450 and 3,020 m and Hafren North at 2,160, 4,520 and 9,010 m. Include all three sweeps. Trim 120 ms at each end and pool the PresentMon primary swap chain intervals. These numbers are application frame intervals.

| Stage | Intervals | Seconds | FPS | p95 ms | p99 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hafren South | 2,895 | 47.32 | 61.18 | 19.82 | 22.38 |
| Hafren North | 3,367 | 47.33 | 71.14 | 15.93 | 16.43 |
| Kuri Bush before | 2,865 | 47.29 | 60.59 | 19.93 | 22.31 |
| Kuri Bush rebuilt | 2,862 | 47.26 | 60.56 | 19.92 | 22.34 |

The rebuilt sprint tracked Hafren South within 1 FPS and was about 11 FPS behind North. The 0.03 FPS change between sprint builds is too small to distinguish from run variation. Ten matching camera positions on each build were also checked at 0% and 100% wetness. The wet cutoff was much less visible at 338 m, though strong reflections could still reveal a faint line. The short dry replay samples leave cockpit performance, wet frame times and GPU headroom untested. North approached the display limit during one pass. Compare these stages within this table only. The earlier Hafren Ridge run used a different display session.

The [placement census method](stage-performance/METHODS.md) counts active transforms against the full centre spline including approach and runout. In the original Kuri Bush Sprint build, 356,316 foreground and 62,973 exterior foliage placements were within 40 m, or 54,648 per km. The reference study found 40,131 on South and 39,045 on North. Tree-folder placements beyond 72 m were 4,376 per km on Kuri, 7,995 on South and 3,284 on North. The exterior has 115,715 plants including 77,479 trees. On this rebuild, 63 exterior placements were replaced as the fitted slope changed. All 417,911 editable placements kept their positions to within a millimetre. Each count refers to placements, some of which depict clumps. Counts do not measure visibility, draw calls or GPU work. The comparison gives a reason to examine near-road rendering before reducing tree density.

### Time spent planning spectators, tape and cameras

On 26 December 2026 the original build report for the 7.51 km sprint recorded 230.80 seconds in the dressing and camera planner. Many candidate tape runs were blocked by existing scenery. The [tape fitter](../app/dressing_cells.py) now checks horizontal clearance for all five poles at each candidate offset before sampling heights. It retains the original offset order and the checks on slope, span length, occupied space, ribbons and sightlines. For large batches the [camera planner](../app/replay_cameras.py) first encloses the eye and all targets in a rectangle aligned with the longest ray. An edge that crosses the rectangle still needs testing even if both ends lie outside.

To repeat the comparison, use the same frozen painting, base world, dressing settings and course fixtures. Time [plan_dressing](../app/dressing_layout.py) after loading the inputs. Compare cell hashes, the complete dressing summary before streaming metadata is added, all shot fields and the visibility report. The revised planner took 41.21 seconds in one standalone run. The two timings come from different runs under different machine loads. They describe one part of the build and say nothing about in-game FPS.

Both planners produced identical results for 417,911 saved placements plus 18 generated fixtures. All 155 dressing cell hashes matched the installation. The 47 cameras retained 20,397 spline samples, five refits and three height adjustments. No tape run passed clearance in either build. Also test a route with room for ribbons before generalizing the timing result. [Pole clearance tests](../app/test_stage_dressing.py) compare both banks with individual fitted poles. [Replay tests](../app/test_replay_cameras.py) compare batched and unfiltered edge intersections.

## Hafren canopy and grouping study

On 26 December 2026 we compared the original Hafren routes with the rebuilt Kuri Bush sprint above on ACR 26756580. The evidence supports a stored contribution to woodland shade alongside moving sunlight. We found no evidence that darkening a stand makes the renderer skip its trees. The study kept the installed lighting and plantings unchanged.

### What changes with the sun?

Repeat the seven Hafren North road views in [Lighting and exposure](#lighting-and-exposure) at noon and 15:45 with identical car, weather, dry surface, automatic exposure and camera order. At 2,160, 3,150 and 9,010 m add a view into the trees. Lower the road camera by 0.9 m, turn it 46° right and set pitch to −3° with a 58° horizontal field of view. Let exposure settle after each move. The offline replay study confirmed nearby instances in all ten poses at both times.

| Median display luma, scale 0–255 | Noon | 15:45 |
| --- | ---: | ---: |
| 2,160 m, gap between trees | 12.5 | 13.9 |
| 2,160 m, road | 98.1 | 112.9 |
| 3,150 m, gap between trees | 17.4 | 14.8 |
| 3,150 m, road | 141.3 | 111.1 |

For each view, sample the same rectangle at both times. Use the upper left as the origin and multiply the following bounds by 1,920 horizontally and 1,080 vertically. Round down and exclude the far edges. At 2,160 m use (0.347, 0.470) to (0.381, 0.608) for the gap and (0.350, 0.660) to (0.500, 0.900) for the road. At 3,150 m use (0.480, 0.600) to (0.520, 0.671) and (0.400, 0.650) to (0.520, 0.900) respectively. Take the median of 0.2126 R + 0.7152 G + 0.0722 B across all pixels in each patch. These small samples illustrate the final image after exposure and tone mapping. Each road and tree view has its own exposure.

At 2,160 m the sun moved from about 22° above the horizon to 6° and its yaw changed by 53°. The sun component allowed both precomputed and dynamic shadows in both sessions. It reported four cascades and a 250 m movable-light shadow distance. A global precomputed-shadow value changed from 0 to 1 between sessions. These settings cannot establish how much of an individual pixel came from either source.

### Where does the stored shade fall?

Both Hafren worlds have route-specific shadow maps and a sky lighting grid. The grid layout implies roughly 2 m horizontal spacing along the road and 8 m farther away. Its allocation takes about a tenth of the slots a uniform fine grid would require over the same area. This estimate describes stored samples. It cannot predict GPU memory use or FPS.

To check whether those samples follow the canopy, use distinct fine-grid columns 12–36 m from the centreline in plan view. Count trees within 8 m of each column. Estimate height from the model's maximum vertex height times mean instance scale, exclude harvested variants and retain trees at least 12 m tall. Compare the fourth channel of the first lighting coefficient at the bottom and top of each column. The arrows below compare medians for **no tall trees** with medians for **five or more**.

| Route | Columns | Bottom | Top | Bottom rank correlation with tall-tree count |
| --- | ---: | ---: | ---: | ---: |
| Hafren South | 67,364 | 1.087 → 0.256 | 1.632 → 1.641 | −0.832 |
| Hafren North | 142,524 | 1.186 → 0.235 | 1.756 → 1.743 | −0.862 |

The negative association held in all 71 qualifying 250 m sectors with at least 500 samples and a tall-tree count standard deviation of at least 0.1. Moving the tree lookup 200 m along either axis reduced the absolute route correlations to 0.15 or less. Nearby columns share trees, and the height estimate ignores tilt and crown shape. The shader's interpretation of the channel remains unknown. Its values cannot be converted into percentages of shadow or rendering savings.

### Treelines and instance groups

The nearest known treeline planes on both original stages were more than 83 m from the sampled road. For each plane, subtract its largest horizontal vertex radius from the distance between its centre and the nearest road sample, spaced about 1 m apart. This estimate assumes identity transforms where relative poses were omitted and ignores shader displacement. Those planes are unlikely to explain darkness immediately behind the first few trees.

We also applied the [placement census](stage-performance/METHODS.md) to the sprint's 5,597 foreground and exterior components. Place a 150 m horizontal circle every 100 m along the full spline, starting at 50 m. First count foliage inside the circle, then exclude instances beyond an explicit end-cull distance. Count each scenery group with at least one remaining instance once. The table gives medians across circles. The group counts include all sampled scenery.

| Route | Foliage in circle | Foliage after distance limits | Groups after distance limits |
| --- | ---: | ---: | ---: |
| Hafren South | 14,015.5 | 14,015.5 | 116.5 |
| Hafren North | 13,392 | 13,392 | 116 |
| Kuri Bush sprint | 17,952 | 11,164 | 166 |

Kuri had fewer candidate plants after distance limits but more groups containing candidates. The estimate omits gaze, occlusion, loaded cells and runtime quality settings. A group count cannot stand in for draw calls. The [moving replay measurements](#moving-replay-comparison-with-kuri-bush) predate any grouping experiment.

### How to test the two effects separately

1. **Grouping.** Keep placement IDs, transforms, meshes, lighting and draw ranges fixed. Compare spatial group sizes with the same moving camera and streaming path. Check component bounds, occupancy and late appearances when entering a bend. Larger groups may keep too many distant plants active.
2. **Canopy shade.** Hold grouping fixed. Derive a local openness estimate from the generated stage's mature trees. Compare the forest floor, road, clearings and upper crowns at noon, late afternoon, overcast and night. Keep the [original sky and sun isolated](#protecting-the-lighting). The stock lighting grid belongs to a different landscape.
3. **Performance.** Measure any change in distant shadow cost independently. Follow the [driving protocol](stage-performance/README.md#6-the-test-that-can-decide-the-performance-question) with repeated dry and wet passes. Report frame times, stalls and driver observations separately. Reject missing shade, visible popping or abrupt planting cutoffs even if the median frame time improves.

### Which tree shadows matter on the sprint?

The stock grid gives us a reason to try local shade. The [canopy experiment](../experiments/forest-canopy/README.md) uses only the trees in the generated world. It affects grass colour and makes no change to the sky, sun, exposure or time of day. Test this separately from the cost of shadow casting.

In a dry noon Free Practice replay of the sprint, keep the road camera still and restore the original component flags between variants. First record the original view. Then disable casting on visible tree components with no instances overlapping an 85 m sphere around the camera. Next disable all tree casting, then restore the original view. Reverse the middle two trials at alternating marks. Measure presentation intervals for about 4.25 seconds per state after settling. The 75 Hz ceiling limits the measured gain.

| Mark | Original FPS | Distant off | All off | Restored |
| --- | ---: | ---: | ---: | ---: |
| 780 m | 69.53 | 74.97 | 74.97 | 69.29 |
| 2,040 m | 67.36 | 74.97 | 74.97 | 67.41 |
| 3,150 m | 52.29 | 67.04 | 74.97 | 52.27 |
| 6,230 m | 56.04 | 74.97 | 74.97 | 56.13 |

Disabling all tree casting removed the stripes of sun and shade on the road at 3,150 m. Even the camera-relative test lit a patch of road ahead. Both were temporary diagnostic switches. A pickup in these stationary samples does not predict a driving frame rate.

The [forest builder](../app/new_stage_cook.py) instead protects a continuous corridor along the **entire route**. It uses horizontal distance to the nearest sampled road point, less half the longest sample interval and half the maximum road width. It separates trees beyond 65 m of clearance before forming groups. These distant trees stay visible and retain their foliage occlusion property. Only those groups get the no-cast flags used by small ground cover. No runtime camera switch, helper or global game setting is needed. Check low sun and distant valley slopes separately because trees outside that corridor can cast long shadows.

Partial forest groups of the same mesh and shadow class can share up to 100 m per horizontal axis in the surveyed area and 150 m outside. A spatial split keeps the 56-instance subtrees together inside each larger group. Full groups stay in their own tiles. The build signature distinguishes this layout and shadow policy from earlier forest builds. Desert builds retain their previous grouping and tree flags.

### Moving test after grouping and shade

Repeat the [three moving sweeps](#moving-replay-comparison-with-kuri-bush) on the same day and machine. First repeat the older build unchanged to measure drift, then install only the rebuilt sprint painting. Timing, road, 47 cameras, 417,911 editable placements, 115,715 exterior plants and the isolated sky and sun passed the build comparison. The full-length Kuri Bush stage retained its original content identity. The sprint changed three things together, so the comparison cannot apportion savings among them.

| Kuri Bush sprint | 780 m FPS | 2,040 m FPS | 6,230 m FPS | Pooled FPS | p95 ms | p99 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Unchanged baseline, 2,961 intervals | 60.39 | 62.33 | 65.17 | 62.63 | 19.21 | 21.30 |
| Regrouped, distant casts off, local shade, 3,244 intervals | 68.29 | 67.75 | 69.84 | 68.62 | 16.65 | 17.62 |

The baseline itself varied by 2.07 FPS from the earlier comparison. The new pooled result sits between the earlier South and North runs. Check the same sections from a moving car before drawing conclusions about driving. Wet weather, night headlights and low sun remain separate checks.

The new layout has 2,425 foreground and 1,617 exterior groups, down from 5,597 combined. Of these, 991 carry the distant tree flag. The scenery data file shrank from 951,427,616 to 748,455,824 bytes. Nine local material variants shade 185,304 of 345,121 eligible grass placements in 893 groups. The [understory study](../experiments/forest-canopy/README.md) describes the limits on colour changes. For a visual check, use identical dry noon views at 264, 2,448, 3,888, 5,892 and 6,504 m. Turn 45° right except at 3,888 m, where the camera faces left. Alternate cooked and unshaded grass on nearby components. Inspect the edge of the clearing and the verge for abrupt steps.

## Banked gravel checks

The 26 December 2026 checks on ACR 26756580 separated the [Welsh moss cutoff](#kuri-bush-wet-gravel-and-distant-ridges) from changes in reflected light on banked turns. All ten examined nonforest builds linked their roadside material to the same Elatia gravel as the lane. All five named Elatia Blend builds also matched texture coordinates modulo repeats and vertex colours across the gravel joins. Older unprofiled roads could have other coordinate discontinuities.

The ten matched dry and fully wet Kuri Bush Desert views showed no repeat of the Welsh moss cutoff. The spot at 832.6 m corresponds to 338 m on the shorter forest sprint. In the wet Pánuco forward views near 785 and 4,700 m the lane met the inside verge at a physical crease. These views predate the camber correction. A sharp bank can still be visible after a shading change.

The [camber writer](../app/camber_geometry.py) originally recalculated lighting normals and tangents independently from the triangles in each mesh section. Two copies of the same vertex could then reflect light differently. The revised writer carries the inner shading frame across originally smooth gravel joins, including where a narrow shoulder lets the lane meet the outer gravel directly. It preserves the distinct soil surface.

For the regression, start from each original unbanked painting and apply the same turns in memory with both writers. Compare every coincident pair that originally shared the shading frame, colour and compatible gravel coordinates. Check complete lane, world and collision bytes and permit differences only in eligible shoulder normals and tangents.

| Input | Largest gravel normal mismatch before | After |
| --- | ---: | ---: |
| Kuri Bush Desert, 64 saved edits | 10.51° | 0° |
| Pánuco forward, 81 saved edits | 44.58° | 0° |
| Welsh sprint, four simulated turns at four bank widths | 9.93° | 0° |

The largest Pánuco difference occurred at a direct lane-to-outer-gravel join near 4,707 m. For the sprint use 100 m turns centred at 338, 872, 2,238 and 5,100 m with added angles of +8°, +4°, −8° and −6°. Repeat with Original, 6, 10 and 18 m bank widths. All six cases passed the byte checks and both shading vectors matched across the tested gravel joins. The separate soil join retained its previous shading.

These results establish continuity in the generated mesh. Repeat the wet camera and driving checks on a rebuilt banked stage to assess the visible result. The [camber workflow](getting-started.md#add-camber-to-an-installed-road) can refresh eligible older banks. A scenery-only rebuild retains the previously approved edges.

## First preview on Hafren Ridge

The branch preview regenerated exactly 198,229 saved placements through the paged editor API. The final build took 231 seconds during another review, including 146 seconds on dressing and cameras. The cooked stage had 33,442 additional trees, 5,388 joined survey edges, zero open edges and 803,811,546 bytes in the build audit. Reading the installed Forward section confirmed the Hafren South lane material, two local shoulder bindings and shared local soil. The local shoulder and soil exports match their Welsh material templates and each binds three local control maps. The fresh build isolated the sky and disabled precomputed sun lighting. Only clear noon was checked live.

The installed 5.198 km timed stage produced 26 replay images with a nearby instance signal, including 19 matching first-pass cameras, three around the left-side drop near timed kilometre 2.1 and four elevated directions. Some banks and distant hilltops remain bare. The measured lane width stays at 4.2 m. The survey includes a steep left edge near survey station 2,141 m. Inspect this section when driving. The visual recipe does not flatten the driving surface.

| Offline starting grid | Mean presentation rate | 95th percentile interval |
| --- | ---: | ---: |
| Stock Hafren South, Afon Bidno to Severn | 25.76 FPS | 62.79 ms |
| Hafren Ridge, Welsh Forest | 25.73 FPS | 65.36 ms |

These are separate stationary cockpit samples lasting approximately 11.74 seconds each, with the same Škoda, dry noon, 1920 × 1080 and VSync. PresentMon recorded the primary swap chain with GPU and display tracking off after the desktop dropped to 1024 × 768 during earlier trials. Two clipped stock attempts were discarded. Both accepted samples have irregular pacing. The first replay run recorded 43.31 FPS across stationary views before this display change. Do not treat the earlier run as a comparable benchmark. There has been no timed driving comparison or moving pop-in sign-off.

For engineering verification, run the [forest tests](../app/test_forest_fill.py), [autofill UI tests](../app/test_greece_fill_ui.mjs) and [Stage Review tests](../build/StageInspection/test_inspection.py) together with the existing cook, contact, horizon and incremental tests. The public build remains separate.

## Second series — official stage comparisons

Reference captures cover 21 views of the original Hafren South and 26 of Hafren North on build 26756580. Use the full forward spline, offline practice and the Stage Review road, gravel and wide lenses. Compare dry noon scenes at the same camera height and field of view. The stock spline includes the run-up. Contour reports distances after the start line. Camera numbers alone do not identify the same part of a road. Keep sunlight direction and terrain differences in mind.

**C to D.** The first survey showed grey banks, disconnected tufts, weak tyre wear and less depth under mature trees. An inspection of Welsh stock material bindings, mask fallback colours and vertex ranges showed why a change of material alone left a gap. The previous recipe still supplied Greek mask channels and a constant dry road colour. Switch to a paired first-mask alpha and second-mask red with independent procedural variation. Keep both shader families on one set of local control maps and retain the isolated sky. Try a narrower lateral trajectory and a range of wear values along the route. Reuse all 198,229 editable placements and omit optional dressing on comparison drafts. The official material produced grooves, but high values gave excessive black ruts and longitudinal streaks reached the banks. Reject that calibration. Across 15 stationary matched poses, median window FPS measured 26.13 on C and 26.12 on D. The near-identical cadence limits performance conclusions.

**E.** Drive wear from heading change along the road and smooth patches of more or less wear. Fade the tyre mask before the edge of the driving lane. Shorten the shoulder, add an understory on the whole measured bank and graduate from short cropped grass to taller stems away from the wheel line. Test a denser mature canopy and a longer transition into distant stands. Generate the 288,598 editable placements in 20.7 seconds on the reference machine. The build added 54,221 outer trees. Across 15 matched views, median FPS was 26.15. Median per-window p95 was 65.03 ms, compared with 63.85 ms on C. Grey banks gave way to covered slopes, but the tyre tracks were too prominent at several stations. Grass and the pale patches of ribwort stood out against the darker forest floor.

**F.** Limit the strength of the wheel marks and let the worn stretches run longer. Test native Welsh grass colours without the brighter grass substitutions used on other stages. Extend young spruce stands past the survey edge. This trial generated 288,727 editable placements and 59,575 outer trees. Reject this one. The mesh default turned nearly black across large sections in the game. File checks alone would have missed it.

**G.** Reuse the placement list and change the grass material by road section on the disposable comparison build. Inspect a sunny curve and a shaded curve for each candidate where possible. WildGrass03 looked grey, Elatia01 was nearly black, and ServicePark02 looked cold in the shade. The earlier WildGrass02 looked rusty. Choose ServicePark01 for the olive and straw tones at 1,280 m and 3,710 m. Keep the existing ribwort substitution. Use the same material selection in the Driver view and stage writer. No distance-based material switching belongs in the preset. Median FPS across the same 15 stationary views was 26.09 and median per-window p95 was 64.65 ms.

**Full comparison build.** Narrow the dark grooves, reduce the maximum wear alpha and give the loose shoulder more space. Move the near grass back about 15 cm. Let the stand field open up in patches, with the same breaks continuing into the distant tree band. Preserve isolated lighting instead of sampling shade baked for a different road. Use one undo step for the generated foreground, the background and the default shoulder width. Keep custom widths. Restore stage dressing and replay cameras for the finished build. The 5.198 km timed test route generated 289,398 editable placements in 21 seconds. The foreground includes 33,857 stone clusters and 8,648 pieces of deadwood. The slope check reported 988 steep candidates.

The full comparison took 223 seconds, including 119 seconds on course dressing and replay planning. Readback found 53,685 outer trees in 1,455 cells and all 5,388 survey edges joined. The build contained 938,789,369 bytes. The grade fitting step reseated 176,022 patches and resized 4,343. All 26 cameras found nearby instances. The 15 common short windows gave 26.10 FPS and a 63.68 ms p95, using medians across windows.

**Understory revision.** The 615 m, 3,070 m and finish views showed a smooth green strip at the edge of open stands. Sparse saplings alone left a visible break. Keep the same foreground, but carry the wet patches and scrub clusters across the surveyed boundary. Use willows within 62 m and low grass within 35 m of the road centre. Fade both with distance. Reject points inside the original survey and on steep slopes. Preserve the open canopy. The outer placement count now includes ground cover as well as trees. The first full comparison left too little evidence of use on bends. Retain the lateral texture mapping and increase wear selectively on tight corners. Keep the dense woodland, grass and soil changes specific to the forest preset.

## Installed understory revision

The reference run used the same saved foreground as the preceding full comparison. The build reused the ground cache and took 245.48 seconds, with 114.47 seconds spent on dressing and cameras. It generated 80,654 visual placements in 1,667 outer cells, including 53,685 trees, 13,347 grass patches and 13,622 willows. The terrain fitter omitted 115 exterior candidates on steep slopes. The finished surface check examined 2,907,056 roots on 248,020 patches. It reseated 179,677 and resized 4,449. The audit recorded 971,873,457 bytes. Readback verified the saved road geometry, all 5,388 survey edges, the Hafren South gravel, local shoulder and soil maps, isolated sky and disabled precomputed sunlight. The saved foreground exactly matched all pages of the packaged editor's autofill response. Both the hand-painted layer and the original driving surface remain independent of the outer fill.

All 26 dry-noon inspection views detected nearby instances. Compare the outside of the curve at 615 m, the open grass to the left at 3,070 m and the approach to the finish. The new cover breaks up the smooth band at the rim. In the matched 15 short stationary windows the median was 26.10 FPS and the median per-window 95th percentile interval was 63.94 ms. The comparison build C measured 26.13 FPS and 63.85 ms under the same display conditions.

Hafren Ridge still has lighter shade beneath the spruce stands, more pink and green in the grass, and less deeply cut grooves on some corners. The far hills can appear smooth from overhead. Leave the surveyed drop near 2.1 km intact. Automatic replay planning reported no terrain obstructions but flagged possible vegetation in sightlines. The inspection poses and scripted camera traversals are independent of those production replay cuts. No wet-weather, night or timed driving sign-off.

### Moving replay comparison

Three offline traversals per stage used the Stage Review road camera and a moving streaming source at 20 m/s over 320 m. Each followed the local centreline with the same field of view, clear noon, zero wetness, 1920 × 1080 and VSync. PresentMon measured the primary swap chain. The first stock run overlapped the end of a build verification. Exclude both first passes and trim 120 ms from the start and end of each timing window.

| Stage | Start marks in metres | Intervals | Seconds | FPS | 95th percentile | Longest interval |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Stock Hafren South | 2,450 and 3,020 | 810 | 31.448 | 25.76 | 65.36 ms | 66.99 ms |
| Hafren Ridge | 1,820 and 3,520 | 810 | 31.459 | 25.75 | 65.14 ms | 66.90 ms |

The routes and scenery differ. The averages are nearly identical under these conditions, and the uneven pacing in both samples limits conclusions about capacity. This measures moving replay presentation. It cannot establish full-stage driving performance, absence of visible pop-in or behavior on other hardware.

Offline checks passed for 37 editor suites, 89 driver tests, the setup screen checks and 272 build and application tests. All nine Stage Review tests passed with the optional Lua 5.4 fixture available. The documentation check verified 49 Markdown files offline. The separate preview contains 2,004 files covered by the package manifest and has no automatic updater.

## Grass colour study

Keep the saved foreground and the exterior recipe fixed. The previous service park grass combines a strong colour variation map with an intensity of 2.0. In game this produced conspicuous pink and mint tufts. The ribwort also stood out against the banks. Use the dried-grass variation on the existing wild grass mesh, adjust the colour and highlights, and set separate values for ribwort and dry stems. The material instances live under the stage's own ForestGrass directory. Keep the mesh materials, textures, shader permutations and global game files intact. Rebuild old forest overlays before incremental reuse.

Compare 14 dry-noon replay positions with the earlier build at the same pose and lens. Measure six pairs of roadside and road patches at 615, 1,280, 1,860, 3,070, 3,710 and 4,320 m. Use the same rectangles on every Hafren Ridge pass. Seven reference pairs come from other locations on the original Hafren North and South. Compute a luma estimate on the captured RGB values with weights 0.2126, 0.7152 and 0.0722. Divide each grass median by its nearby gravel median and take the median across the pairs. This is a check of visible contrast under the game's exposure, not a direct measurement of the grass material. Other plants, shadows, soil and road wear affect the estimate.

The previous build measured 0.83 and the stock samples about 0.50. The first change measured 0.47. It removed the strongest pink and green tufts, but shaded banks looked uniformly brown. Increase the green contribution relative to blue for a more olive result. Lower the intensity of the dry stems again. In the editor, carry the RGB adjustment into the near view and the distant atlas without changing coverage. Load the ribwort colour and opacity atlas explicitly because the generic texture lookup misses its suffix.

The second grass pass kept a muted olive cast in shade and pale straw tips in direct sun. The grass-to-gravel ratio moved to 0.514 against 0.504 in the seven reference samples. The median of the patch red-to-green ratios was 0.987 against 0.960 in the reference. The blue-to-green values were 0.659 and 0.619. The road itself appeared brighter than in the preceding preview even though all four surface sections had the same hashes. Compare ratios and look at the frames together. A single global brightness adjustment would also change the gravel.

### Canopy and shrubs

Check the upper sides of each road view independently from the verge. At 1920 × 1080 take every third pixel between rows 55 and 360 inclusive within 630 pixels of either side. Keep pixels where green exceeds both red and blue by at least three levels. Reject views with less than 8% coverage. Divide the median luma of that sample by median luma in a 300 × 224 rectangle at (810, 724) on the road. Take the median of these ratios across views. This rough screen-space selection includes some other plants. Framing, visibility of the sky, scene exposure and the proportion of lit and shaded trees differ across stages. No two roads are identical.

Keep the isolated sky and dynamic sunlight. Use stage-local material overrides for the five spruce models, bare beech, silver birch and willow. Read all seven tree slots in native order so changes reach the near geometry, transitions, impostors and billboards. Use separate colour and subsurface settings for the near and distant representations. Preserve bark, geometry, shadows, drawing distances and leaf opacity. Driver view uses an approximate colour multiplier for the foliage on its textured meshes and distant atlas.

| Dry noon sample | Grass to gravel | Canopy to road | Median road luma in canopy test |
| --- | ---: | ---: | ---: |
| Original Hafren North, 13 road views | 0.50 | 0.277 | 83 |
| Original Hafren South, 10 road views | 0.56 | 0.396 | 64 |
| Previous preview | 0.832 | 0.416 | 94 |
| First grass correction | 0.465 | 0.456 | 117 |
| Second grass correction | 0.514 | 0.455 | 116 |
| Grass, shrubs and canopy | 0.525 | 0.325 | 125 |

Each custom pass uses the same ten road cameras for the canopy estimate, six grass patches for the verge estimate and four additional camera angles for visual review. The original-stage grass ratios use three North and four South patches. The final change lowered median canopy luma from 50.9 in the grass-only pass to 42.4, compared with 39.9 in the previous preview and 21.9 and 30.1 on the official roads. The canopy contrast is closer, though the overall scene still looks brighter and cooler than the originals. Some spruce tips remain blue-green. The final ratio of bright canopy pixels (90th percentile) to road luma was 0.56, below the original 0.63 and 0.76. Further darkening all tree foliage would risk losing detail.

The final build took 236 seconds. All 14 inspection views loaded. Readback verified 771 foreground and 1,574 outer tree and willow groups, 1,186 foreground grass groups, the 36 local canopy and shrub materials and three grass materials. The saved painting hash, geometry and driving surfaces, counts, timing gates and lighting flags were unchanged. The stage still has 289,398 editable placements and 80,654 exterior placements.

Median stationary presentation was 25.91 FPS against 26.11 in the previous preview across the same 14 viewpoints. Median 95th percentile frame times were 64.67 and 65.00 ms respectively. Short stationary samples cannot establish a change in driving performance. The moving results above predate this colour adjustment. Only dry noon was tested. The editor preview approximates the in-game tint.

The local preview passed 37 editor suites, 89 driver tests, the setup checks and 277 build and application tests. All nine Stage Review tests passed with Lua available. The package check covered 2,006 files and exercised all eleven foliage models in both preset states. Rebuild a saved Welsh Forest draft to use this update without replanting.

## Lighting and exposure

On ACR 26756580, the generated world retained the Hafren South weather actor, fog, atmosphere and post process settings. Both original sky components refer to the baked occlusion for a specific route. In a different survey those shadows fall in the wrong places. The shifted atlas heights and the disabled precomputed sun flag must stay in place. The existing [lighting comparison](surveyed-sand-study.md) describes this failure. Removing the donor shade also leaves the custom world without that local occlusion. Differences in the shape of the stands, amount of sky visible and road wear matter too.

### Controls

Use offline standalone Free Practice with uploads disabled. Compare at clear noon with the same car, road camera, 82° horizontal field of view, 1920 × 1080 display and zero snow and wetness. The fixed views have equal poses across custom builds. Reference views are on different roads. Measure the original game captures. Expect some variation in spectators and in auto exposure.

- On all three routes the real-time sky light was active at intensity 1.5, the sun intensity was 50 with a pitch close to −21.93°, and white balance was 6,500 K. The weather system altered exposure bias from the saved value and varied it by view. The sun directions agreed closely. The first temporary experiment varied only sky light colour in the generated world. The weather system restored white before the camera settled. Do not use that approach.
- At the usual slow replay rate a camera could inherit exposure from a previous location. In the same seven Hafren North views, median gravel luma changed from about 69 in the earlier survey to 88 on a fresh pass. A further 1.85 wall-clock seconds made very little difference inside a shot. Allowing normal playback after each move raised the median to 101. Capture order and timing can bias comparisons even when the menu settings match.
- The optional [Stage Review lighting mode](../build/StageInspection/README.md) records 52 seconds and allows 3.6 seconds of normal replay speed after the camera and streaming settle. The offline calibration used another 1.85 seconds in slow motion before saving. The default review mode stays fast.
- Compare three colour and contrast variants against an unchanged control in the same replay at each of eight road marks. The strongest adjustment shifted sunny gravel too far towards amber. Keep dynamic exposure, apply a narrower colour change on the generated stage and allow a little more contrast. Check the resulting native stage in a new session without trial adjustments.

### Reading the measurements

Use a three-pixel stride in both directions. Compute display luma from captured RGB as above. For the gravel sample use rows 684–923 and columns 825–1094, counting from zero. For a canopy proxy consider rows 42–353 and the outer 585 columns on each side, retaining pixels where green exceeds red and blue by more than two. Compare per-image medians across views. The red minus blue statistic describes the visible colour cast in display values. Stock marks are 2,160, 3,150, 4,520, 5,810, 6,700, 9,010 and 11,240 m North and 615, 1,720, 2,610, 3,150, 3,710 and 4,600 m South. The custom stations are 615, 1,280, 1,860, 2,100, 3,070, 3,710, 4,320 and 4,960 m.
 Classify the sampled patch as sunny at 3,150 and 6,700 m North, 1,720 and 3,150 m South and 1,280 and 4,320 m on the custom route. Other patches are predominantly shaded. A mixed patch can include both light and shade.

| Dry noon | Views | Scene P10 / median / P90 | Canopy luma | Canopy R−B | Shaded gravel luma / R−B | Sunlit gravel luma / R−B |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| Hafren North | 7 | 26.5 / 72.2 / 131.6 | 34.8 | 0 | 99.6 / −5 | 139.7 / 25.5 |
| Hafren South | 6 | 31.3 / 72.1 / 140.6 | 39.7 | −0.5 | 94.8 / −8.5 | 126.3 / 19 |
| Earlier build with foliage changes | 8 | 32.5 / 70.5 / 147.2 | 42.7 | −5 | 134.5 / −12.5 | 160.8 / 16.5 |
| Light warmth | 8 | 30.1 / 67.7 / 145.6 | 42.1 | 0 | 132.5 / −0.5 | 159.5 / 29 |
| More contrast | 8 | 26.2 / 62.4 / 140.4 | 37.6 | 0.5 | 127.1 / 1.5 | 154.9 / 31.5 |
| Strongest adjustment | 8 | 21.9 / 55.6 / 130.9 | 32.8 | 2.5 | 117.6 / 6 | 145.7 / 37.5 |
| New lighting only | 8 | 25.4 / 61.2 / 139.3 | 35.7 | −2 | 125.8 / −5 | 153.9 / 25.5 |
| Lighting and local gravel | 8 | 25.4 / 60.3 / 119.6 | 35.7 | −1.5 | 102.1 / −5.5 | 128.3 / 26 |

The three exploratory settings used RGB gain and shared contrast of (1, 0.96, 0.87) and 1.03, (0.93, 0.875, 0.785) and 1.065, then (0.825, 0.755, 0.655) and 1.085. The selected stage setting is (0.895, 0.861, 0.816) with contrast 1.072. The [world writer](../app/forest_light.py) adds only the gain and contrast fields and their flags to the existing post process component. Reject unexpected layouts and conflicting overrides. Leave the weather system in charge of exposure. Do not apply a second correction to individual trees.

The canopy and highlights moved into the reference range. The whole frame median was already similar to the originals before correction and became darker. The gap on the shaded gravel remained highly variable. In the same lighting pass the samples at 615 and 3,710 m measured 94.6 and 132.6. A wider sample of 480 × 200 pixels starting at (720, 725) measured 95 and 132. Both the lightest and darkest parts of the road varied. At 1,860 and 2,100 m the dark tail was comparatively weak. In these views the 10th percentile was only 24% and 22% below the median. This is consistent with varying road wear and amounts of shade. It cannot identify either as the sole cause. Lowering gain again would also darken the forest.

On the next pass scale the linear RGB of both existing gravel layers to 0.64 in a material instance scoped to the generated stage. Preserve the ratios within each colour, alpha, texture references, tyre mask, edge and soil inputs. This tests a change in diffuse response with the same weather and post process. The four ground section hashes, the three remaining material bindings and the entire main world package matched the previous build. At this width the blend starts directly at the lane. The only changed binding was on the lane.

The median shaded patch came within three display levels of Hafren North, sunlit gravel and canopy luma fell between the two reference medians, and the blue cast in shaded gravel was close to North. The comparison is approximate. The 615 m patch dropped to about 74, darker than the lowest North sample at 80, while the previously pale 1,860 m patch went from 125 to 100. The custom route's frame medians and 90th percentiles sit below both references. Its views include more enclosed forest, and the wear and the distribution of light still differ. A global brightness increase would lift the canopy and gravel together.

### Protecting the lighting

Compare the installed world and live camera values. The sun, captured sky light, cubemap sky light, atmosphere, weather actor and fog must match the earlier isolated build byte for byte. Verify that the donor sky volume stays 10 km below the new terrain and that the sun has precomputed shadows disabled. Keep the original surface section hashes, timing gates, 289,398 saved placements and 80,654 exterior placements. Verify zero open survey edges. Build from the existing forest painting to pick up the new lighting without regenerating placements.

Repeat at 15:45 with a low sun about 5.8° above the horizon. Inspect five road views at 615, 1,280, 1,860, 3,070 and 4,320 m and all four directions from the elevated camera at 3,070 m. Check the road and hillsides for the old fixed streaks and dark patches. The first low-sun review with the corrected lighting showed neither in these nine views. These checks cover two dry times of day. They do not cover every location, other weather, night, other display settings or driving performance.

The offline run passed 37 editor suites, 89 driver tests, setup checks and 280 build and application tests. All ten Stage Review tests passed in a separate run with Lua 5.4.
