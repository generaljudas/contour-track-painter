# Forest Gravel hills and steep banks

[Release status](../status.md) · [Forest Gravel](../getting-started.md#choose-your-ecosystem) · [Earlier Welsh trials](../welsh-forest.md) · [Performance protocol](README.md#6-the-test-that-can-decide-the-performance-question)

**In source after 0.3.30.** Choose Forest Gravel once for a new gravel road. For an existing Forest Gravel painting, run a full build from its saved draft. Applying Autofill again would replace generated rows, including edits to them. Installing a new editor does not change an installed stage. Banking alone keeps the frozen layout.

The aim was to see rolling wooded hills through existing openings and to make an uphill cut look different from the drop opposite it. A full build also repairs sharp folds in the visible banks. For the new mix of plants and loose stones, save a separate draft and run Forest Gravel Autofill on that copy. The near shadow policy, lighting and gravel wear profile are unchanged. Driver view shows the terrain and the original outer trees. Judge the final distant planting and materials in offline Free Practice.

## Establish the control

The old Hafren Ridge candidate C captures came from a development pass with terrain revision 3. Use a fresh build of a known painting to represent the shipped preset. The numbers below identify different parts of the pipeline.

| Fingerprint | Contour 0.3.29 | New full gravel build |
| --- | --- | --- |
| Generated row prefix | `welsh-forest-v2-` | Same |
| Gravel profile | `hafren-gravel-v4` | Same |
| Forest writer | 11 | 12 |
| Terrain revision | 6 | 7 |
| Forest wall repair | None | Same version 2 as Desert Gravel |
| Forest bank recipe | None | 1 |

The control was a 1.705 km test section of a longer survey. It retained the same road, hills, timing, extra visual width of 5.5 m per side and 96,428 editable placements. A build from the downloaded editor reproduced the reference writer, ground and horizon reports from [the release source](https://github.com/generaljudas/contour-track-painter/tree/572ad86c632c4ecb1b80e4832ca47ee939305439). Repeat comparisons use the same saved draft. Record each installed plan ID and the per-view camera transforms with the local captures.

[Stage Review](../../build/StageInspection/README.md) supplied dry, clear noon replay views with the HUD hidden. Compare road level, shoulders and several elevations. At the same clearing, look in four directions at 38 m above the road. Use an additional overhead pass to expose texture boundaries hidden by crowns. Original ACR Hafren North and South are visual references from different roads. Compare their stand shapes and sight distances separately from the pose-matched test stage.

## Read the original Welsh landscape

The original Hafren views show a fairly low, broken skyline. Some hillsides have dark plantations running across the slope, others have light fields and just a few groups on the crest. A single ring of trees all the way round the road makes each of those views look the same.

The main levels in ACR build 26756580 have these groups on the centred treeline plane. Measurements below are counts of transforms and median dimensions. A panel depicts a group of trees. These counts cannot tell us how many trees are visible in a frame.

| Level | Standard panels | Median width × height | Small far panels | Median width × height |
| --- | ---: | ---: | ---: | ---: |
| Hafren North | 4,393 | 15.0 × 17.4 m | 782 | 3.9 × 4.5 m |
| Hafren South | 5,250 | 16.4 × 25.0 m | 594 | 7.7 × 5.5 m |

South also has 393 smaller panels from a third group. The median distance to the nearest panel across the groups was 9.4 m in North and 7.4 m in South. That spacing, the changes of height and the breaks between stands informed the placement rules. The survey and local road determine the new hills. Contour does not reuse the placement coordinates of either original route.

## What changed

1. **Keep the survey.** The previous blend started changing measured hillside elevations at about 140 m. On this section the absolute height error for retained samples in the 275–310 m band reached 160 m. [The continuation](../../app/forest_relief.py) keeps accepted samples at their actual heights. Bin the rim so closely spaced road points cannot outweigh a nearby ridge. Taper weights at the last neighbour to prevent jumps between bends. Blend from the nearest measurement toward a regional height field, with more room on large climbs. The [surround](../../app/dune_surround.py) starts smoothing beyond the existing outer forest at 365 m.
2. **Line up the ground.** An early trial used a separate projection based on the route midpoint. Overhead views showed that the installed Hafren North material actually uses world position. A known offset on both axes confirmed the orientation and scale. [The background pass](../../app/forest_background.py) fits a single projection to the planted area and tests translations to keep pale clearings away from the soil boundary. It changes only three scalar parameters on a stage-local material. Colour and normal texture references resolve from the supported local game installation.
3. **Hide the join.** A fixed distance left conspicuous steps where a light field met dark soil. Within the overlap, solve a minimum cut on neighbouring triangles. Longer edges and brighter ground cost more to cross. Keep any triangle with a vertex inside 175 m on local soil and all triangles wholly beyond 310 m on the hills. Both sections use the same positions and normals at the join. There is no overlapping terrain sheet or additional collision.
4. **Plant in layers.** Continue the [editable forest and outer planting](../../app/forest_fill.py). [Low-detail spruce](../../app/forest_skyline.py) overlap the thinning outer stand from 205 m and taper out by 815 m. Broken groups of Welsh treeline panels reach up to 2,350 m. The native Hafren stages use both full and small treelines. Match the typical 15–17 m width of the larger strips, clustering and openings. The new pass favours darker areas of the map and slopes facing the route. It samples the centre and four points along each base, sinks the roots, rejects excessive slope changes and limits how far a strip can turn away from the route.
5. **Bound the cost.** Limit the new layer to 16,500 low-detail spruce and 10,400 panels per stage. Both use route-resident groups of up to 448 instances in 56-slot blocks. The [native writer](../../app/native_foliage.py) checks material identity, transforms, bounds, shadow flags and the forced spruce LOD on readback. Only the automatic outer spruce beyond 205 m and additional distant spruce use the fourth level of detail. A separate stage-local billboard material keeps those crowns from appearing pale against nearby panels. Both additional spruce variants occur in the original North and South stages. The [inventory test](../../app/test_forest_skyline.py) checks every tree, plant and small rock in the base palette against both stages. These visual-only groups do not enter the draft. Per-stage limits can thin the effect on long routes.

## Verification

The [offline tests](../../app/test_forest_skyline.py) exercise survey retention, placement, projection orientation, the join, empty and steep cases and separation from paved forest. Run `python -B build/OfflineChecks.py` and `python -B build/CheckDocs.py` in a prepared checkout. Local game checks below used build 26756580.

| Test on the same section | 0.3.29 | New hills |
| --- | ---: | ---: |
| Open survey edges | 0 | 0 |
| Slope at the 95th percentile, 250–360 m from the route | 48.49° | 9.75° |
| Maximum slope in that band | 65.91° | 20.62° |
| Outer plants rejected at cliffs | 313 | 0 |
| Existing outer pass after slope tests | 29,417 | 29,730 |
| Median distance to the terrain skyline in the clearing | 1,414 m | 2,290 m |

The slope figures describe a particular survey. They do not specify a maximum allowed grade. Separate geometry checks included mountain roads, a long survey, a drawn route and a starter without hillside measurements. Actual steep slopes remain. The skyline estimate takes the highest elevation angle along each of 360 horizontal bearings from 38 m above the road, sampled every 8 m from 70 m to 3.9 km. These are terrain measurements before trees obscure the view.

### Check the join on other roads

Compare the same triangle mesh with two ways of choosing the offset. The first scored average brightness in the overlap. The second samples three points 42 m apart across each local boundary and scores the median. The cut can bend around a thin pale trail. It has less freedom when the whole band crosses an open field. Use the same penalty as the cut to rank the 169 translations.

For each resulting join, count the percentage of shared vertices where the smoothed background luminance exceeds 85 on the 0–255 texture scale. This is a diagnostic for exposed light edges. It cannot account for lighting or how much of the join the driver can see through the forest.

| Geometry | Single band | Three samples |
| --- | ---: | ---: |
| Test section | 2.36% | 2.36% |
| Full survey behind the section | 12.24% | 3.72% |
| Mountain road | 1.05% | 1.05% |
| Forest starter | 4.39% | 2.99% |
| Drawn switchbacks | 1.72% | 1.72% |
| Long survey | 4.69% | 4.69% |

## Read each side separately

An enclosed 1.705 km road tests the skyline through the trees. Its near banks barely rise three metres, so it misses a failure mode. For a second trial we reused 3.10 km of gravel with sharp bends, cut faces, shelves and long drops. We kept the road, terrain input, camber, event settings and 5.5 m visual width. The new forest came entirely from the preset.

The Hafren comparison uses the installed versions of North and South. At two-metre intervals along each route, measure height every half metre to either side. Classify each side by sustained grade across 4.5–10 m from the centre, filtering over five stations. Reject overlap at tight bends, the end areas and original instances more than 75 cm vertically from their sampled surface. Count plants on the horizontal footprint of each strip, accounting for the shorter inside of a bend. These comparisons describe density and composition. Differences in cutting shape, sunlight, grass scale and occlusion still affect the view.

### Compare steep uphill verges

Counts per 100 m², 5–10 m from the centre, rising 25–37°. The first two rows are reference measurements. The two Contour rows use the same banked road and different preset versions.

| Route | Area in m² | Wild grass | Ribwort | Dry grass | Willow | Spruce | Loose rock |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Hafren North | 9,916 | 50.17 | 26.62 | 4.81 | 0.81 | 1.65 | 5.78 |
| Hafren South | 6,670 | 38.83 | 17.09 | 6.04 | 1.30 | 1.29 | 3.94 |
| 0.3.29 | 2,675 | 112.11 | 13.64 | 13.87 | 5.42 | 5.42 | 0 |
| Updated Forest Gravel | 2,675 | 48.71 | 25.79 | 7.85 | 0.90 | 0.97 | 6.39 |

Across comparably steep downhill verges the rock densities were 0.07 in North and zero in South. The new loose rock pass therefore follows rises only. The original Welsh banks alternate tree clusters with open sections. On the test road, each of 39 steep uphill 20 m sections used to contain young trees. Afterward 15 of 39 were open. The Welsh references were about 29–56% open by that measure. The generator uses slope and available space for placement decisions.

### Apply the rule once

* [Autofill](../../app/forest_banks.py) samples three overlapping strips per side and compares their signed grades. The nearest strip drives the gravel transition. The upper strips detect a second rise behind a level shelf. Sustained relief thins woody plants unevenly, exposes pockets of loose stone and leaves ribwort below clumps of taller wild grass. The steepest supported grass follows the bank up to 75° with the same root checks as ordinary ground cover. On drops, cover returns closer to the lane. The farthest proposals ease back into the ordinary forest. The level forest retains its original random sequence.
* [The gravel mapper](../../app/gravel_surface.py) evaluates both sides at the measured plan distance, after the original survey profile has established the road width. The rising side keeps grit visible longer. The falling side reaches soil earlier. Both keep the far endpoint at soil and preserve the lane. The existing full-width join on drawn routes stays in place.
* [Wall repair](../../app/desert_folds.py) runs on the measured soil before shading. The same height correction seats foreground scenery and outer trees rooted on the survey. The test copy went from 28 flagged folds to zero. It replaced 199 triangles locally, added 8,504 vertices and moved the surface by at most 38 cm. The repaired bank has the same 40,924 foreground points and 78,159 triangles as the repaired Desert Gravel version. Both keep the original driving vertices, physical ground and tyre data.
* [The steep-face material](../../app/forest_cuttings.py) reuses the Welsh gravel-to-soil transition on rising outcrops. Grade, aspect, height, distance and connected patches of turf control the amount of exposure. Every original face draws once. Survey rims, material joins and holes end at the soil setting. Cambered refreshes keep the original installed transition recipe.

### Check the bank from the next bend

At normal eye height one face looked covered from nearby and almost uniformly green from the previous bend. The old grass fade ended at 76 m. In the [native batching step](../../app/new_stage_cook.py), separate generated wild grass at scale 2.4 and above on the verge, bank and steep strips. Fade those clumps from 100 to 170 m. The smaller plants, hand painting and tree shadows keep their existing settings. This changed the visibility of 9,833 clumps on the test road in 56 batches. Replaying the original camera poses with the same saved painting showed the effect on the approaching cut.

A second issue showed up on a short shelf. Grass stood on a convex corner at the top of the gravel fade. The root fitter had to shrink one broad tuft to 7.5% of the proposed size to prevent floating. Moving that corner would change the approved transition. Two rules address the plant instead.

* During Autofill, sample four opposing pairs of points 1.2 m from a proposed bank tuft. A tilted plane balances across the centre. When the centre is over 20 cm above the mean of an opposing pair, try eight nearby positions. Accept a new centre only if it more than halves the worst discrepancy and remains clear of the road, other turns and manual rows on the same rising side. Save the chosen coordinates directly in the draft. On the 3.10 km survey, 83 tufts moved. Their median worst discrepancy fell from 26.5 cm to 5.7 cm. The enclosed survey kept all its original placements.
* At build time allow a generated tuft to sit deeper before reducing its size. On this additional attempt, limit the extra seating depth to 14% of the final height and at most 14 cm. Check the median root depth against 22% of the final height. Reject unsupported samples and keep the pre-existing air gap limit. Hand painting and other plants retain their previous fitting rules.

A separate check read the transforms of all 2,638 extra wild grass tufts from the installed components. It projected 12 root samples per tuft onto the finished, cambered surface. All 31,656 samples had ground below them. The largest gap was about 28 mm. With the original fitting, 139 of 2,638 tufts shrank below one third of their intended size. Deeper seating reduced that to 30. Choosing better footing during Autofill reduced it to 15. The tuft on the shelf went from 7.5% to full size. The exposed green patch is smaller, though the shape of the shelf is still visible.

### Check for one-off changes

The test setup copies survey and road settings and chooses inspection cameras. No hand painting, local terrain replacements or special cases for the test routes enter the preset. Compare a fresh run of `greece_fill.start` with `forest=true` against every page of the saved draft and the installed build snapshot. Check placement IDs, assets, positions, orientations, scales, draft digest and the paired `forest_360` setting. [The isolated replay](../../app/test_forest_autofill.py) repeats this through the editor API with different stage IDs. The enclosed test matched all 96,428 editable placements. The bank test matched all 160,379. Distant scenery and final root fitting are generated at build time.

The same read-only workflow also ran on five other surveys between 2.05 and 7.67 km. They included a tight drawn route and a mountain road with frequent grade reversals. Check the uphill sign, clearance and valid support for the added stones and tufts, then verify the distant budgets and placement distances. These additional surveys received no installation or driving test.

## Measure the cost of the hills and bank planting

The [20 replay measurements](forest-banks.csv) cover the 3.10 km road. They compare 0.3.29 against the new hills, repaired walls, bank planting and extended grass visibility. The later changes to tuft positions and root depth received separate visual and geometry checks. These timings predate those two adjustments.

Each version ran in two separate ACR sessions, once in each camera order. After a warm-up, four cameras followed the road and one looked across the drop. Each moved 320 m at 20 m/s. All six paths matched at every one of 161 poses. The setup used clear dry noon, a Ryzen 5 5600X, Radeon RX 6700 XT, 1920 × 1080, 75 Hz with VSync, an 80 FPS limit and foliage and shadow quality 3. PresentMon recorded the main swap chain. Exclude 120 ms at each end before differencing CPU frame start times.

| Version | Intervals | Total seconds | Average FPS | Median ms | 95th percentile ms | 99th percentile ms | Worst ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.3.29 | 9,835 | 157.73 | 62.35 | 15.68 | 19.09 | 21.43 | 25.49 |
| Hills and banks | 10,063 | 157.65 | 63.83 | 15.02 | 18.79 | 20.80 | 23.78 |

The percentiles pool the raw intervals within each version. The CSV reports each camera separately. Neither sample contained a gap above 33.3 ms. Both control runs came first, so cache or temperature effects could account for a small difference. These short replays give no indication of a large regression on this PC. A full drive at speed and other hardware remain untested.

## Compatibility and recovery

The saved preset ID remains `forest_360`. Full builds reject stale writer signatures. [Incremental reuse](../../app/incremental_paint.py) also requires a complete current horizon report. Old drafts stay editable, and installation still requires review of a managed plan with ACR closed. Forest pavement keeps its earlier writer and terrain. Desert Gravel and Imperial Dunes keep their own planting and materials.

For comparisons, save a separate test draft and retain the original stage. To reproduce the released hills use the [0.3.29 editor](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.29) with the same saved painting in a compatible workspace. Never substitute an old candidate screenshot for that control.
