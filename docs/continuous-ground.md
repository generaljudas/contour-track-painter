# Continuous dirt on LiDAR stages

**Use one soil layer across the landscape and fade the worn gravel into it.** The physical road edge can stay precise while the visible edge varies along the route. The [Hafren Ridge test](#hafren-ridge-crowd-and-dirt-lab) received positive feedback with this treatment at 5.5 m per side.

## Free Draw hairpins in the source preview

[Bank fitting](../app/horizon.py) spreads large elevation changes across nearby Free Draw verges and limits abrupt slope changes at the shoulder and between turns. The lane, shoulder and horizontal footprint stay fixed. Older sketches use the revised heights in memory for ground sampling, preview and new builds. The original road file and sharing baseline stay intact. A fresh build is needed to update an installed stage. Very close roads at different heights can still require steep banks.

Where the physical verge narrows, a visual gravel margin can continue onto the 360° terrain. [The ground writer](../app/continuous_ground.py) measures clearance to both lane edges in three dimensions. Sampling around each point softens the peak between two close edges. Driver and fresh gravel builds use this field across the join. The builder assigns each visual triangle once and reuses the edge material at the seam. Measured surveys, pavement and the pinned driver recipe keep their existing treatment.

Check both directions of a hairpin at the default 5.5 m extension, at a smaller width and with the extension disabled. Compare the inside pocket with a straight and an adjacent road at another elevation. [The mask and section tests](../app/test_continuous_ground.py) check these boundaries. In-game material appearance still needs a drive.

## Gravel precision on long roads

The [Greek gravel survey](greek-gravel-survey.md) measures how the stock stages map the lane and shoulders and describes a separate test for repeated tyre marks on the verge.

The original coordinate grows by one repeat every 3.6 m. Simulating half-precision storage on a long road can make adjacent rows identical, especially beyond 3.69 km. [The overlay writer](../app/gravel_uv.py) subtracts a whole number of repeats from all three corners of each triangle. It splits render vertices at the joins so interpolation stays continuous. The original survey, world cache, collision and timing remain unchanged. Camber edits share the shading adjustment across these joins.

Version 0.3.25 also processed the gravel extension and roadside blend. Gravel writer 2 limits the change to the driving lane in section 0. It verifies the input section hash before editing, even where the shoulder shares its material. The authored width and fade stay in place.

Rebuild existing stages to pick up this change. Check gravel detail, wheel tracks and both shoulders on a long drive, particularly around 3.69 km and 7.37 km. Binary checks verify texture phase and geometry. The exact runtime precision and visual result require an in-game comparison.

### Gold Hill edge experiment

[GoldHillGravel.py](../build/GoldHillGravel.py) prepares a separate paint replacement for the 69 m Gold Hill test copy. This historical experiment predates Elatia Blend. Use the configured workspace and provide the existing plan ID with `--parent-plan`. Trial 3 requires the verified trial 2 painting as its control. The tool prints a new managed plan for review and stops before installation.

The first trial simulated 7.2 km of travel. The driver saw angular patches on both sides despite matching coordinates at the lane edge. Under simulated half precision, 20 shoulder triangles and 240 fade triangles lost longitudinal texture variation. The old face selection extended solid gravel across the first verge cell in places, jumping from 0.9 m to 2.54 m.

Trial 2 uses the actual short route distances. It keeps the lane precision correction, ends solid gravel at the original 0.9 m shoulder and returns the remaining faces to the native roadside material. The first interior mask sample eases into the existing ramp. The outer fade, lane width, triangle positions, collision, timing and stage menu inputs remain fixed. The package checks for flat blend triangles and collapsed longitudinal texture samples. Long offsets are exercised in synthetic tests only. This trial requires the short course's specific layout and matching boundary normals.

Trial 2 looked natural near the marshals, but tyre patterns appeared on the verge and a straight colour boundary remained visible. Trial 3 tests the [Greek survey](https://github.com/generaljudas/contour-track-painter/pull/141) observation that the lane usually occupies the middle half of the second texture coordinate. Each side previously continued another 1.569 repeats beyond the lane. The replacement assigns U1 from 0.25 to 0.75 on the lane and spreads each remaining quarter across the corresponding shoulder and verge. It checks both joins and verifies that restoring U1 recovers each original section byte for byte. The blend mask and all longitudinal coordinates stay fixed.

Run `python -B build/test_gold_hill_gravel.py` for synthetic checks. In offline Free Practice compare the marshal area, arch and bend under matching lighting. Inspect both shoulders from low and cockpit views. Check the repeated ruts separately from the straight line. Watch for sideways stretching, a change in apparent road width or a return of blocky gravel. The GPU sampling precision and appearance still need a driving check.

## Why the earlier builds showed lines

The earlier dune build gave the player three distinct surfaces. The driving mesh used a layered gravel material with dirt, grit, soil, normals and roughness. The verge repeated one pale gravel color texture with a flat normal map. The dunes had a separate matte material. A road-width edit cut the terrain at a fixed offset and moved the shader change to that cut. The sand bake matched only the average gravel color near the rim. Even two identical average colors can respond differently to side light.

The cached mesh also computes lighting normals independently on each surface. On the bare Hafren Ridge Forest starter the median difference at the road to shoulder join was 3.46°. At the shoulder to verge join it was 15.65°, reaching 54.31°. Matching rock or grass placements cannot change these inputs.

## What the original stages show

On ACR build 26756580, two sampled road splits contain a separate strip of triangles between the central road and surrounding terrain. Its first texture coordinate runs from approximately 0 at the road to 1 at the outside on both sides. The roadside and terrain materials of each tile reference the same pair of local blend masks and the same normal texture. Elatia's roadside parent has the trim, external blending and noise mask switches enabled. The road's third color layer and the first terrain layer both reference the same soil-and-gravel texture.

| Sampled road and terrain split | Material pair | Median distance to road at outer U | Matching inner normals | Matching outer normals |
| --- | --- | ---: | ---: | ---: |
| Elatia 0906, split 0 | GravelRoadside1030 and TerrainMatBlend1030 | 1.99 m | 1,211 / 1,211 | 1,128 / 1,128 |
| Hafren South 0004, split 0 | GravelRoadside1001 and Terrain9MatBlend1001 | 2.02 m | 1,141 / 1,141 | 1,154 / 1,154 |

Run `build/AuditGround.py` in the source checkout with the interpreter from a complete Contour package and an isolated workspace. It uses the stock file index with mods excluded. It matches split-local 3D positions within 0.01 cm and counts roadside vertex records, including texture splits. The width estimate uses the nearest central road vertex for each roadside vertex within 0.01 of U = 1. The findings cover these two samples. The switch values and vertex data do not establish the exact pixel shader calculation or runtime material overrides.

## How Contour builds Desert Dunes

On a full LiDAR route, choose **Autofill → Desert Gravel v2**. Save the draft and use **Build & Install**. The ground treatment runs automatically. The preset keeps the vegetation and 360° landscape together.

The default dune choice is `elatia_360`. Earlier IDs `wales_360`, `loutraki_360` and `continuous_dunes` resolve to the same build treatment. Opening a painting leaves its settings and saved revision intact. An ordinary stage with the earlier dune materials needs one full painting rebuild, even for a small scenery deletion. Later compatible edits can reuse the new surface. Rebuild any pending install plan made with the old gravel material.

### Imperial Dunes

The optional `imperial_360` background uses the [USGS Salton Sea survey](https://www.fisheries.noaa.gov/inport/item/79201), 1 m ground tile `USGS_1M_11_x67y365_CA_SaltonSea_EarthMRI_2021_D21`. [imperial_dunes.py](../app/imperial_dunes.py) pins the source URL, byte count and SHA-256. The 390 MB file stays in the workspace under `surveys/imperial`. Choosing Imperial Dunes starts preparation in the background. Opening a painting alone never fetches it. Driver preview and build automatically fetch a missing or damaged file and work offline once it is cached.

New fills applied with Imperial Dunes use the same terrain field on both sides of the closed survey rim. The falloff varies spatially and by plant family. The [apron fitter](../app/dune_fade.py) uses real surface slopes, road clearance and tree footprints. Driver view shows these nonselectable plants once fitted. It caches the display transforms while retaining a coarser background mesh. A full cook fits them again into separate scenery cells up to 54 m outside the survey. The exterior is procedural and does not follow individual manual moves or erasures. Removing the whole generated layer disables it.

Existing saved fills keep their fitted workspace layout when eligible. The original fallback extrapolates from the last 9 m of ground. Switching an inward-tapered fill to Imperial without regenerating also uses this fallback. For fully continuous coverage, reapply with the intended background selected.

The fill reuses overlapping crops of the same measured dunefield in a common orientation. The result is scenery assembled from real elevations. It does not reproduce the geography around the imported road. A single mesh covers the full route and extends at least 2.5 km beyond both ends and sides. Spacing increases with distance and route length. Nearby branches of a hairpin share a surface. The build checks the boundary, carries the survey normals across it and keeps the surround free of collision.

Contour enlarges the measured field 3.2 times horizontally and vertically. This gives the driver fewer, larger crests while preserving slope angles away from the join. Relief blends in over 90 m. The road and its collision stay at their original scale. For low sunlight, the shading normals gradually tilt towards vertical on steep distant faces. This softens dark streaks while leaving the measured silhouette intact.

The gravel blends into soil over a nominal 6 m on the existing verge. Contour projects the nearby sand onto the nearest survey edge segment. This keeps the texture aligned even between surveyed points. The first 4 m outside the survey have extra texture resolution. Coarse grain fades over the first 6 m. The bank continues at its measured slope and eases into the fill over 11 m. A separate 6 m rise over 155 m places the stage lower in the basin.

At the survey edge, [sand_transition.py](../app/sand_transition.py) starts a single sand material that continues to the horizon. Soil colour fades to gold over 42 m. Wind ripples use generated colour and normal detail with constant roughness. The last detail fades from 200 to 265 m. Both ends of the texture have padding so distant ridges sample the same gold. The build disables precomputed sun shadows for this choice. Real slopes and objects can still cast shadows.

On Gold Hill the previous two materials produced a pale ring where they met on the ridge. Changing the transition colour left a pink strip at the same distance. With a single material the strip disappeared from the start-line view. A painting built with the earlier transition needs one painting rebuild before incremental placement edits can reuse its dunes. Check the ridge under low sunlight and from above.

An aerial check on a 10 km road also showed streaks in the grain near the finish. The second texture coordinate follows the route and curves around the ends. Mirroring every 48 m keeps it between zero and one so the grain retains precision near the end of a long stage. A build from before the scale and ripple changes needs one painting rebuild to refresh the mesh and textures.

Switching backgrounds requires rebuilding the painting. Compatible placement edits can reuse the verified result. To revert, select the previous background, save and rebuild. The preview uses a coarser surface and approximate materials. Check the join from the car, turns, both end views, distant detail and frame time in the game.

### Default ground implementation

- [continuous_ground.py](../app/continuous_ground.py) finds the left and right edges from each survey row. The base road retains its seven-column driving section. The final visual overlay splits texture seams without changing the triangles. It partitions the other original triangles into extra gravel, a transition and soil. The width targets the middle of the transition. A small side-specific variation breaks up long straight lines. The nominal ramp spans 2 m and contracts when there is less room. Zero or disabled extension starts the ramp at the actual road edge. Vertex interpolation and coarse LiDAR spacing affect its rendered width.
- [ground_masks.py](../app/ground_masks.py) pairs local material instances using the installed Elatia shaders. They share two new periodic control maps and a neutral tile normal. The new maps use independent channels, wrapped borders and eight mip levels. Broad variation is procedural. The mask strengths are an artistic choice. No Elatia route-shaped mask is projected onto the new road. The terrain parent retains its stock distant shading inputs.
- Coincident ground normals are averaged, with the driving mesh taking priority at the road edge. The [dune mesh](../app/dune_surround.py) takes the measured rim normals, including interpolated normals at any newly split edges. The outer soil and dunes share one material reference and one world-space coordinate field. Dunes remain collision-disabled. Explicit terrain brush strokes still replace entire triangles and can make new edges.
- The physical surface, timing, placement records and driving width are independent of this appearance. A different preset requires a full paint cook. The cached world can be reused. Custom-timed showcase routes still require their dedicated build helpers.

## Bare terrain checks

Bare Gold Hill and the unscaled Hafren Ridge Forest starter at 5.5 m passed binary archive, dependency and geometry checks. All 90 and 5,354 road-edge records respectively matched the adjoining normals and all four road UV channels. The two surrounds reported 124 and 5,388 matched rim vertices and zero open survey edges. At shared soil and dune records the maximum absolute UV difference was below 0.000000015. The two end caps also meet the road and trim directly. These cap faces cannot all share the soil material.

All four prepared starters passed triangle and shared-boundary checks at 0, 5.5 and 12 m per side. At 12 m the transition reaches the dune rim on some routes. A separate short test preserved 14 explicitly painted faces. The packaged GeoTIFF fixture built and rolled back nine files in a disposable game folder.

## Hafren Ridge Crowd and Dirt Lab

On 14 December 2026 the driver described both the road blend and spectators on **Hafren Ridge 115% - Crowd and Dirt Lab (Forward)** as an “absolute success.” Use this 6.026 km timed stage as a visual reference for the combined result. The build changed both the ground treatment and the extent of the gravel, and added crowds. The feedback cannot isolate the contribution of each change.

| Setting or check | Installed showcase |
| --- | --- |
| Reference stage | Hafren Ridge – Greece Soft Fill 115%, retained separately |
| Road texture width | Reduced from 12 m to 5.5 m per side, with a nominal 2 m transition centered on that offset |
| Driving surface | Same 4.83 m driving section, byte-for-byte |
| Ground continuity | 5,364 shared road-edge records, 1,554 shared rim normals and zero open exterior survey edges |
| Existing scenery and replay | 698,386 fitted placements and 66 replay cameras retained |
| Native crowd addition | 2,212 group members, 40 separate escape actors at 18 sites and 352 tape spans |

All nine installed files matched the build's SHA-256 hashes. The four ground modules matched Contour `369b2d9`. The local showcase recipe also used replay cameras from Contour `79f8fcf` and the native crowd tools from Stage Lab, now preserved at `bb999bc`. The [historical reproduction check](development.md#historical-hafren-crowd-lab-reproduction) reconstructs the paint chunks and compares them to the accepted stage. A saved Contour painting holds scenery and ground settings. The cooker generates the native crowd actors.

New LiDAR routes use the showcase ground settings automatically. To match the visual extension on an older dune project, set **Road texture width → Custom width** to **5.5 m**. Other saved widths, including 12 m, are respected. Use **Save As** for a comparison draft, then **Build & Install** with ACR closed.

### What made the spectators work

The previous gray figures were ordinary instanced meshes. The driven trial used ACR's Wales crowd manager and 539 native spawners with per-person representation, clothing, accessories, animation and look attributes. There were 2,174 ordinary members and 38 high-resolution members, with the latter near the start and finish. The separate 40 runners each had a skeletal body, animation sequence and an upstream spline trigger. Actor and reaction component chance were both set to 1. The game controls runtime activation.

The layout sampled actual triangles, favored outer bends and avoided large scenery and replay viewpoints. Median nearest-neighbor spacing was 1.16 m. The high-density section from 3.40 to 3.50 km contained 81 group members plus four runners. The first two runner pairs were on the driver's left at 102 m and right at 357 m. Slipping sequences were set up near 1.014 and 3.482 km. These distances and counts come from the installed data. The driver accepted the overall appearance without reporting which individual sequences played.

### Release scope

Contour applies continuous dirt with **Desert Gravel v2** and generates [stage dressing](getting-started.md#stage-dressing) independently during an ordinary build. **Dense** uses the showcase spacing and adapts the layout to the current survey, scenery and cameras. The original archive and local recipe contain the inputs for exact historical reproduction. [Release checklist](roadmap.md#hafren-showcase-release-checklist)

## Automatic build checks

With the 115% survey and the normal 5.5 m Desert Dunes setting, the packaged worker reproduced all five visual ground sections and all eight ground asset chunks of the installed showcase byte for byte. It matched 5,364 road-edge records and reported zero open survey edges. This check used the ordinary `elatia_360` choice without generating foliage.

The default Desert Dunes build, a saved `continuous_dunes` project and a project with no background each passed a nine-file fixture installation and rollback through the workflow approval step. The editor kept the selected background and width through fill, undo, redo and regeneration with all four supported dune IDs and the background disabled.

## Follow-up comparisons

1. Compare a retained earlier build with the current surface on the same bare survey at 5.5 m per side. Hold the camera, time and weather fixed. Then compare 5.5 m and 12 m on the current build to isolate the width change. Check road readability, inside bends, the end caps and the view over a crest.
2. On the 115% showcase, inspect the open right verge at 1.21, 3.36 and 5.64 km from green. Look for a bright line in side light, changes in grain, repeated patches and popping. Repeat in wet conditions. Contour uses four road UV channels while the sampled static meshes have five.
3. Check crowd reactions, clipping, audio and replay cuts separately. Measure frame times in the busy 3.40–3.50 km section and in an open section. These checks and wider testing across routes remain open.

See the [surveyed sand study](surveyed-sand-study.md) for the accepted Hairpin ripple pattern, the 54 m foliage experiment and low-sun comparisons.

## Elatia Blend 1.0

New Free Draw and imported LiDAR roads start with Elatia Blend 1.0. A complete **Desert Gravel** fill and background select [Elatia gravel and wheel tracks](desert-autofill.md) on a fresh editor build. Forest Gravel uses Hafren gravel. The standalone driver and the original practice fixture retain their pinned recipes. The writer operates on existing continuous dirt overlays and references the installed game materials. It does not package stock textures.

The editor records `profile` (`elatia-blend-v1`) and `label` (`Elatia Blend 1.0`) in `ground_style.surface_trial`. The profile ID also enters the recipe as `build_inputs.surface_profile`. Repainting requires both records to agree and carries the ID forward. The earlier unnamed study builds retain their original identifiers.

The reference survey measured 54 road meshes in Elatia and 82 in Loutraki. Both commonly put the lane in the centre half of UV1 and continue into the outer quarters on the shoulders. Stock road meshes have five 32-bit UV pairs and varying vertex masks. The procedural overlay has four pairs. The writer approximates the dry look with existing channels, a low-wear mask and Elatia’s typical 4.05 m longitudinal pitch. The two locations use different terrain and lighting.

For a fresh lane-localized overlay, `gravel_surface.apply(forward, ground_report)` returns the visual package and the updated lane digest. Run before fitting camber. Preserve the unbanked result for later edits. A new build records `surface_trial` in both ground style and build inputs. Banked refreshes recover the installed mapping before applying camber and verify the lane digest. Older banked roads retain their approved mapping. The terrain partition can omit the solid shoulder when the fade starts at the measured edge. The original version 2 precision step remains part of the base recipe.

The mapper derives width from the survey coordinates. The solid driving band ends at the measured edge. It uses the same roadside material on the original shoulder and the trim. Texture variation follows distance along the route. A local origin moves by whole repeats per triangle, with binary spacing chosen so adjacent origins agree in half precision. The writer checks duplicate vertices, end caps, triangle coverage and unrelated exports. A constant station on an original end cap is allowed.

Test with fixed external replay views across lighting conditions. Compare wheel marks, both shoulders, shadowed bends and long straights separately. Gold Hill trials 6 and 8–11 showed why clean UV checks alone cannot certify appearance.

Pánuco Forward was sampled at 21 external replay views from 28 m to 13.28 km. At clear noon the sharp dry boundary softened near the start and the lane retained detail on the late bend. Separate sessions with 50% initial water and 50% initial snow showed wet reflections and more pronounced parallel tracks in snow. The other buildup setting was zero in each session. These stationary comparisons leave motion, changing weather and general rollout untested.
