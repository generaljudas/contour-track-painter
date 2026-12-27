# Forest pavement rendering study

The [forest pavement writer](../app/forest_pavement.py) is a separate visual path for a full Forest Pavement route without installed camber edits. It targets ACR Steam build 26756580. This study records the visual iterations in order. For the current physical surface see [tyre contact](forest-pavement.md#how-the-tyre-surface-follows-the-road). Earlier runs used a single tarmac material across the whole survey width.

## Reference and design

The [earlier pavement study](https://github.com/generaljudas/contour-track-painter/blob/experiment/pavement/docs/research-pavement.md) reported streaks on a trial that mapped the second texture pair across a whole repeat and held the fourth V constant. A Gates Pass test later showed visible wet polygons when adjacent triangles used separate weather settings. This experiment keeps one installed asphalt material across the lane. It never selects a wetness profile per face.

These reference measurements use the stock Munster 0201 road split. Its lane material is installed locally as `MI_MunsterAsphalt1`. The reference lane has five UV pairs. Contour's procedural mesh supports four. The following values describe input coordinates only. The cooked references do not establish which inputs the shader reads.

| Coordinate pair | Munster 0201 sample | Contour input |
| --- | --- | --- |
| First | U spans the lane, V changes by 0.256 per metre | U spans the measured lane, V changes by 0.25 per metre |
| Second | U spans 0.4937, V changes by 0.127 per metre | U spans 0.4937, V changes by 0.125 per metre |
| Third | Across and along gradients about 0.182 and 0.010 per metre | Offset from the bend-following path and distance along the survey |
| Fourth | Two transverse gradients of opposite sign, about 0.547 and 0.578 per metre | Two independent paths, with slopes of −0.54 and 0.565 across the road |
| Fifth | Approximately mirrored third pair | Unavailable on the procedural mesh |

Use original survey positions, widths and headings. Generate a smooth displacement from the 24 m heading change and stagger two wear paths. Snap their separation extrema to measured rows so a triangle cannot bridge an extremum with identical endpoint values. Keep the fourth pair unchanged when shifting origins, because both coordinates measure lateral offset.

## Shoulder and reflection trials

The first D2566 bake continued the asphalt edge material across the first 0.9 m shoulder and a further strip of verge. The Welsh soil maps select different layers in Munster's material. The in-game comparison showed a broad orange bank ending at a sharp green boundary. The asphalt was pale and the straight tyre marks were more prominent than on the Munster reference.

The second bake retained the original seven lane columns. On both sides, the shoulder has its own first U and finishes the material transition inside its existing width. A typical shoulder spans 0.9 m. On steep ground this still let asphalt trim climb the bank. The edge and the entire forest soil now share local control maps for the same Munster material family. Local sampling of several stock Munster texture headers showed a high blue channel on mask A and dominant green with some blue on mask B around tile 1005. The writer generates an original periodic field in those channels. It also adjusts the stage-local asphalt tint, tyre intensity and vertex-colour response. No donor terrain, route coordinates, lighting or game assets are stored in this repository.

The next dry comparison showed a continuous green bank and subtler tyre marks. It also exposed a pale stripe at the asphalt edge. In the Munster 0201 split, median alpha was about 48 next to the lane and 240 at the terrain edge. The first local implementation reduced that value across the whole shoulder when softening the tyre marks. The next iteration kept the lane value at the join, restored an outer alpha of 214–250 and reduced the external aggregate tint and specular response on a stage-local parent. The writer checks the parent references, public hashes and unchanged export bytes after relinking. The installed materials remain untouched.

After a wet run, the 818 m inspection shot revealed a transverse reflection seam across the bend. Projecting the station mesh through the recorded camera located a texture shift 863.78 m along the full survey, about 10 m ahead of that camera. The photographed diagonal tracked the projection within about eight pixels at 1920 × 1080. In the 86 m low shot, the next shift was about 36 m ahead, farther than the broad foreground reflection.

The original 16-repeat gravel period shifts the second layer by eight repeats. A fractional mask scale can expose a boundary even when the base textures agree. Munster's stored settings include a 0.04 wet mask V scale, 0.2 patch mask scale and 1.3 external trim tiling. Their exact compiled inputs remain unverified. The asphalt experiment therefore moves the origin by 100 fine repeats, 50 medium repeats and four slow repeats. Each of the three factors yields a whole number of periods for both fine and medium layers. The [gravel helper](../app/gravel_uv.py) still uses its original 16-repeat default and shifts all four V channels on gravel.

## Offline checks

Run the [synthetic tests](../app/test_forest_pavement.py) and [existing gravel tests](../app/test_continuous_ground.py) in the project's configured Python environment.

```powershell
& .\.venv\Scripts\python.exe -B -m unittest discover -s app -p test_forest_pavement.py
& .\.venv\Scripts\python.exe -B -m unittest discover -s app -p test_continuous_ground.py
```

The D2566 survey spans 2.046 km including the start and finish approaches. Checking the generated sections before packing gave the following results. A pair counts as collapsed when the smaller singular value of its gradient in 3D is below 0.000001 per metre. The half-precision check separately tests whether all three corners of a face acquired the same fine V.

| Surface | Triangles | Faces with any collapsed pair | Flat fine V after half conversion |
| --- | ---: | ---: | ---: |
| Lane | 30,600 | 0 | 0 |
| Shoulder and full edge fade | 10,200 | 0 | 0 |

An earlier projection left 24 lane faces with nearly collinear fourth coordinates and 12 cap faces at a single station. Snapping the extrema and keeping caps off the road material resolved those cases. The longitudinal origins on the lane and shoulder agreed modulo whole repeats. The first U acts as the edge mask and intentionally changes at the join. All shared normal components agreed within 0.000000000001. The other 67,543 ground triangles, including the end caps, use planar forest soil. The in-memory package pass bound the three new local material instances to the asphalt drawing, edge strip and soil. It verified triangle positions, material references and unchanged nonvisual exports.

Reading the packaged D2566 painting confirmed that the five precision boundaries added 35 lane vertices and 20 shoulder vertices. No triangle was added. Simulating half-precision input produced exact repeat differences of 100, 50, 4 and 0 at all five shifts. The additional fine V coordinate error was zero at the median and 6.25 cm at worst. Nominal 80 cm steps mapped to 75–87.5 cm in that simulation. These are texture-coordinate differences. Road positions and the contact surface did not move.

## Comparison in ACR

These checks used offline inspection cameras on Moulinet at clear noon and 100% starting wetness. The first wet run used the 16-repeat projection. The second used the 100-repeat projection with updated shoulder, lighting and tree cover. Both cameras at the 818 m mark looked into the same bend. The straight diagonal visible in the first wet run was absent in the second. The natural breakup of the reflection remained visible.

For a quantitative check, project the seven points of each texture split through the recorded camera pose and horizontal field of view. Interpolate the projected line across image columns, dropping the three outer columns on each side. At each pixel offset from −23 to +23 rows, measure the absolute luma change between one pixel above and one pixel below. Use bilinear sampling with RGB weights 0.2126, 0.7152 and 0.0722 on the 0–255 scale. Divide the line into eight equal horizontal spans. Find the offset with the strongest mean change in each span and count the largest set of peaks within any three consecutive rows. A straight discontinuity tends to align the peaks.

| Wet inspection | Station along survey | Aligned spans out of eight |
| --- | ---: | ---: |
| 818 m, first run | 863.78 m | 6 |
| 818 m, second run, same location | 863.78 m | 2 |
| 150 m, second run, road and low cameras | 199.83 m | 2 on each |
| 550 m, second run | 599.69 m | 3 |
| 950 m, second run | 999.39 m | 2 |
| 1350 m, second run | 1399.58 m | 2 |
| 1750 m, second run | 1799.94 m | 3 |

At the old 818 m cut, the strongest shared offset was seven rows below the projection. The average two-pixel change there fell from 14.56 to 7.08. Median values across all offsets were 6.71 and 7.55 respectively. None of the five new boundaries showed a comparable straight cut. The water pattern does recur, particularly in the views 400 m apart. This comparison covers a single road and weather setup, with other visual changes between builds. It cannot isolate the shader's internal calculation or establish that every road is free of seams.

The later shoulder experiment (v5) retains the same 100-repeat projection. It adds a stage-local copy of the outer material parent, links that parent to the local asphalt, restores the outer vertex alpha and changes the exterior RGB tint from 0.6 per channel to 0.155, 0.128 and 0.108. The wet comparison above predates this colour adjustment.

## Forest edge and variation trials

The third wet inspection used v5. The five 100-repeat boundaries again gave two or three aligned spans, with one at the old 818 m location. Luma change on the old line was 7.05 against a local median of 7.31. In dry conditions, the pale shoulder became a conspicuous continuous brown strip.

The next trial (v6) varied the first shoulder U around 0.18 to break up the visible strip. It also changed the exterior tint to 0.225, 0.217 and 0.201. For the two fine V channels, the new mapping uses the following position in metres along the measured survey.

```text
q(s) = s + 2.4 sin(0.0084 s) + 0.7 sin(0.017 s)
```

The offset is at most 3.1 m. Local scale changes by at most 3.206%. The 2:1 ratio between the two layers stays exact. At the former D2566 boundaries, successive 400 m samples now differ in phase by 3.23–4.97 m. The slow layer still uses physical distance. The writer identifies the shared row at each actual origin change before rounding to the coarser half grid. The fourth pair, physical positions, normals, colours and bend-following wear coordinates stay unchanged by this adjustment.

### Which material Munster uses in the forest

The installed Munster 0610 split binds `MI_MunsterAsphalt1Side1030OuterForest`, the forest inner strip and the standard asphalt lane. Matching the surveyed Munster road-section records to the installed material parents found 28 of 57 sampled outer sections using the forest variant. Many of these instances have names ending in `PhysGrass`, including 1028. The parent binding distinguishes them.

Both the regular and forest outer parents ultimately inherit from the Munster asphalt. The forest child switches the three trim inputs to the Forest1 texture family. It also changes the trim mask and height responses. Both the 1030 terrain and shoulder instances accept the same three local map slots. Their stock physical material is grass. The visual writer leaves the independent tyre surface alone.

The v7 trial links a local copy of the 1030 edge instance through the local forest parent, general outer parent and asphalt. The general parent supplies a 0.36, 0.41, 0.4 tint. The forest child supplies the darker and more varied forest floor. Mean RGB on the installed 64-pixel resident colour mips was about 105, 81, 67 for Forest1 versus 132, 113, 98 for Gravel1. The writer verifies parent references and local-only output paths. An isolated offline archive containing the Forward overlay and 11 local art entries passed byte readback and resolved all package references.

### Matched dry inspection

The same ten clear-noon D2566 views at zero wetness and zero snow provide a brightness check. At each survey row 4.5–20 m ahead, project each shoulder and compare its displayed luma with two points just inside the asphalt on the same side. The table gives the median of those ratios at three positions across the shoulder, from the lane outward. Foliage, perspective and shadows also affect these readings.

| Version | 15% | 55% | 95% |
| --- | ---: | ---: | ---: |
| v5, dark gravel trim | 0.99 | 0.84 | 0.82 |
| v6, variable first U | 1.01 | 1.02 | 0.90 |
| v7, forest floor trim | 1.01 | 0.90 | 0.83 |

In v7 the dirt looks more varied, yet the asphalt can still meet it abruptly. The steep bank in the 86 m forward view also shows stretched green streaks.

### Matched wet inspection

The third and fourth wet runs (v5 and v7) have the same ten camera poses, clear noon, 100% wetness and zero snow. At camera marks 150, 550, 950, 1350 and 1750 m, compare a 15 m road patch from 42 to 57 m past the mark in survey coordinates. Sample 151 rows with 65 points each across the middle 80% of the lane, project them into each image and subtract mean displayed luma within each row. The median Pearson correlation across the ten pairs of patches dropped from 0.780 to 0.553. The 950 and 1750 m pair still reached 0.797. This suggests less visible repetition at 400 m intervals. Shadows, reflections and persistent wear also affect this measurement.

With drift, the five D2566 precision boundaries moved to survey distances 197.43, 602.10, 998.59, 1401.99 and 1799.14 m. Between one and three of the eight spans aligned at each boundary. The old 818 m view had two aligned spans and a luma change of 6.10 against a local median of 6.42. The fourth wet run did not reproduce the original transverse cut in these samples.

### Matching both stock strips

The Munster 0610 mesh names the regular inner material. Its level supplies the forest override. Across 306 coincident inner and outer vertices, the texture coordinates agree within 0.00013. The inner strip reaches U≈0.195 about 0.387 m from the lane. The full transition to U=1 spans about 2 m in that sample.

The v8 trial adds a stage-local `MI_RoadInner` using the forest inner material and the same underlying asphalt. It places U=0.2 at 43% of the surveyed shoulder, giving the same 0.387 m inner width on D2566. The outer strip uses the remaining 0.513 m to finish the blend before the steep bank. Each original shoulder triangle is split in its own plane. Adjacent faces share a single crossing on each diagonal. At the route ends the new strip tapers to the lane vertex to leave both caps intact.

D2566 offline verification found 15,294 inner and 15,298 outer triangles in place of the original 10,200 shoulder triangles. The 30,600 lane and 67,543 soil triangles keep their original positions. The two strips share exactly matching normals and UV phases across 10,210 vertices, including precision duplicates. All three asphalt sections retained the expected half-precision shifts of 100, 50, 4 and 0. The [moving-camera test](forest-pavement.md#final-offline-checks) measures the whole stage. It cannot isolate the cost of the extra section and 20,392 extra triangles.

## Keep asphalt at the foot of the bank

The first two-strip version measured blend width in plan view. A hillside can rise more than a metre across a 90 cm shoulder. The first 38.7 cm of that strip then carried inner trim a long way up the cut. It was visible on a dry day. Water highlighted the error because the side of the bank also inherited some of the lane’s nearly horizontal shading.

The reference check covered 72 Munster road splits. The median inner width was about 38.5 cm. Projecting the outer seam back onto the nearest inner boundary gave an approximate uphill rise of 2.8 cm at the 95th percentile and 5.0 cm at the 99th. On the original Moulinet build these values were 49.4 cm and 70.2 cm. The section near 950 m showed a particularly high left bank. Near 818 m the shoulder was nearly flat. The latter is useful for checking reflection continuity but a poor test of the bank.

The writer now limits the change in height across the whole shoulder blend to about 12 cm on either a cut or a drop. The inner strip takes 43% of that distance. On level shoulders the original width stays intact. Both sides are evaluated independently at each survey row. The end caps meet the original endpoints. Each shared diagonal is cut once at each material boundary, with the new vertices kept on the original triangle. The forest soil covers the remaining slope. Its normal meets the outer strip at the new soil seam. The driving triangles, surveyed heights, physics, timing and road width stay in place.

On Moulinet, the largest inner rise measured across the 2,549 interior rows on both sides was 5.17 cm. The soil seam was within 12.02 cm vertically. The original lane stayed fixed. The proportion of inner-strip area on faces steeper than 45° fell from 21.3% to 4.7%. Across the Munster splits it was about 0.2%. The outer strip measured 21.6%, 4.7% and 2.7% respectively. These figures measure triangle slope in any direction, weighted by surface area. They include the effect of the underlying terrain. The soil still has to climb steeper cuts on Moulinet.

The first dry comparison used the existing draft to isolate the geometry and surface change. The second pass added [new ground cover](forest-pavement.md#shoulder-and-ground-cover-on-steep-roads) and a lighter forest-floor tint at the outer edge. For the dry and wet comparisons, check 150, 187, 550, 818, 950, 1,208, 1,350 and 1,750 m along the timed route. Include a low view at 150 m and a wide view at 187 m. Look for a dark line under the bank and for leaves or grass projecting above the lane. A clear view of the bank depends on the terrain and the direction of the sun.

## Let the pavement narrow before the bank

The first height-limited version still relied on finding nearly level space outside the measured lane. On a steep road that can leave almost no dirt between the tarmac and the cutting. Forest Pavement now starts the fade **inside** the measured edge on each side. The centre still follows the original path. The two visual boundaries can move independently, while the original physical road and its material stay in place. That early visual prototype retained smooth tarmac contact across the earth-coloured margin. The [current contact surface](forest-pavement.md#how-the-tyre-surface-follows-the-road) ends the tarmac at the visible edge.

The [surface writer](../app/forest_pavement.py) uses the available road width and the rise or fall across each shoulder. It filters the target half widths over distance and eases into and out of a restriction at a target rate of 4.5 cm per metre on each side. An abrupt survey change may leave too little space to meet that rate. In that case the cut stays inside the outermost lane column and leaves the centre open. At each survey cap the bands taper to the existing end vertices.

Each cut intersects the shared diagonals in their original planes. The inner material now lies on the lane margin. The outer material continues across the remaining flat margin, meets the former road edge and finishes on the height-limited shoulder. The two sides of that old edge share shading and texture coordinates. Precision splits still use the 100-repeat period. The tests check continuity, oriented surface area, cap seams, close survey rows and the visible width at a pinch.

A sample across 72 Munster road sections used nearest opposite boundaries of the main asphalt material. It gave a median separation of about 3.68 m with the central half between 3.36 and 3.89 m. It is a mesh estimate, sensitive to curvature, tessellation, junctions and the selection of material. It excludes both transition materials. Do not use this measurement as a fixed width for all routes.

The new US 129 evaluation used a separate 5.33 km survey with a fitted width of 5.02–5.29 m. The first geometry test left a median 4.06 m asphalt centre. After moving the start of the blend inward and smoothing the visible edge, the median measured 3.81 m. Of the 63 cm median inboard margin per side, about 30 cm carries the outer transition before the slope. The first 40 m and last 120 m are outside timing. The route, width estimates, LiDAR, meshes and samples are local to the test machine.

The first US 129 dry and wet passes showed a regular dark border. Leaf drifts started at the old physical edge, well away from the new visual seam. The next version varies the two onset positions independently over multiple car lengths, softens the blue cast and varies the wet soil mask over shorter distances. Both sides of the former material join still get the same value. On the same measured rows the central band now ranges from 3.62–4.03 m. The median inboard margin is 64 cm per side, with 31 cm of flat outer transition. The two join checks found no mismatched normal or texture coordinates on the asphalt and trim. In the three pavement sections, no triangle collapsed to a single value in the first longitudinal UV after half-precision conversion.

Only scattered groups of the two generated leaf meshes can appear further in. The [placement pass](../app/munster_forest.py) uses each leaf's saved anchor, the visible inset and the local lane triangle. It samples height and orientation again, limits the displacement to 1.05 m and leaves narrow clearances alone. The draft and its placement count stay the same. Manual assets, rocks and branches stay on their original side of the measured lane.

The next dry survey showed pale rows of long grass pointing out of the cut at 3.79 km. To preserve soil and herb detail, automatically generated long grass and willow now grow shorter in patches. The adjustment starts above a grade of 0.32 and reaches full strength at 1.04 rise per unit run. In steep areas the long clumps keep 37–83% of their prior size. The low tufts at the foot of the bank, leaf drifts, trees and hand-painted plants retain their sizes. Rebuilding uses the original saved anchors. The local asphalt tint was also brought closer to the installed material's brightness under tree cover. The lighting settings were left alone.

## Inside wheel paths

The [bend planner](../app/munster_cuts.py) measures heading change over 24 m and searches for local peaks at least 16° strong and 27 m apart. It checks the inside shoulder throughout the approach and exit. It avoids narrow strips, steep grades, the ends of the survey and any location without enough flat space before the soil seam. The centre of the scuff follows a shallow arc out of the lane and back. A shared mask steers the tyre marks and removes generated low growth during planting. The planner uses metres along the route, independent of camera positions.

The outer material carries the scuff. Two overlapping wheel passes disturb the same strip at slightly different offsets. Their surface normals shade shallow depressions. Only nearby triangles gain extra samples. Each new vertex lies on the original triangle. Shared edges use a single split pattern. Projection uses adjacent survey segments so that the closest two samples on opposite legs of a hairpin cannot form a shortcut. Leave the contact surface, the bank seam, wet projection boundaries and the other side of the road unchanged.

Check the same bend in dry and fully wet conditions, both at driver height and looking down the inside verge. Check a steep cut, a hairpin and a straight for stray marks. In the enlarged US 129 test, 38 inside verges qualified and planting removed 188 low plants. The centre of the wear reached a median 29 cm beyond the measured edge, which already sits outside the visible asphalt.

## Render checks

Compare the same low, forward-facing and elevated [inspection cameras](../build/StageInspection/README.md) in clear weather at zero wetness and again with wet pavement. Check the first and last turns, both hairpins, sharp grade changes and any visible transitions between material sections. Look for streaks, discontinuities in the specular reflection, abrupt grass stripes, repeated tyre bands and cracks that stretch along the direction of travel. Confirm that painted wear follows the road in bends. Verify material response in a real drive before drawing conclusions about grip or wet-weather performance.

For D2566, use inspection marks 150, 550, 950, 1350 and 1750 m to look through the new boundaries. The route starts 40 m before timing. Compare the same 818 m view at 100% starting wetness to check the original seam.
