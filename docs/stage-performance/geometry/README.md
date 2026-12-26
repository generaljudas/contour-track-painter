# Geometry and streaming evidence

[Main study](../README.md) · [Methods](../METHODS.md)

26 December 2026 · Steam build 26756580 · 10 original rally worlds · 6 pinned Contour builds

**The same 350 m grid and 640 m loading range contain very different amounts of work.** At the busiest base-grid coordinate, El Habal registers 1,561 separate generated packages. Elatia registers 26. The El Habal surround is also a single 1.39-million-triangle section spanning 8.6 × 9.6 km. All three El Habal variants retain this geometry. These are independently testable sources of overhead. No live render, memory, visibility, draw-call or frame-time measurements follow from these file counts.

## How much scenery can a streaming query encounter?

Each base-grid square can hold many package references. For stock, count matching generated packages from the original world's index. For Contour, count only references that resolve to entries in the active painting overlay, excluding inactive host cells. The table excludes top-level gameplay. The square count covers occupied squares only. A package may contain several components and actors. One package can hold many visible objects.

| World | Squares | Packages | Peak per square | Median near | Peak near | Median near MB | Peak new per 25 m |
|:--|--:|--:|--:|--:|--:|--:|--:|
| AlsaceS2Munster | 298 | 492 | 17 | 57 | 79 | 25.6 | 21 |
| AlsaceS4Saverne | 128 | 295 | 14 | 64 | 100 | 21.6 | 14 |
| GreeceS3Elatia | 338 | 506 | 26 | 47 | 73 | 43.3 | 26 |
| GreeceS4Loutraki | 300 | 429 | 12 | 42 | 69 | 31.3 | 13 |
| MonteCarloS1Bollene | 244 | 510 | 30 | 58 | 123 | 39.5 | 30 |
| MonteCarloS2Sisteron | 381 | 575 | 18 | 51 | 69 | 19.9 | 18 |
| SwedenS1Vargasen | 651 | 803 | 11 | 32 | 52 | 5.7 | 11 |
| SwedenS3Fredriksberg | 487 | 566 | 10 | 27 | 48 | 6.0 | 11 |
| WalesS3HafrenNorth | 82 | 238 | 19 | 63 | 112 | 43.5 | 19 |
| WalesS4HafrenSouth | 75 | 157 | 7 | 47 | 67 | 29.1 | 10 |
| El Habal | 33 | 17,689 | 1,561 | 5,092 | 6,989 | 656.4 | 1,889 |
| El Habal 2× | 51 | 14,395 | 1,058 | 4,168 | 5,565 | 596.7 | 1,359 |
| El Habal 4× | 51 | 15,355 | 1,103 | 4,391 | 5,951 | 698.1 | 1,417 |
| Pánuco | 59 | 18,753 | 980 | 3,418 | 6,376 | 472.5 | 1,129 |
| Kuri Bush | 58 | 32,726 | 1,090 | 3,990 | 5,732 | 518.0 | 1,090 |
| Hairpin | 3 | 2,687 | 1,656 | 2,687 | 2,687 | 348.1 | 0 |

“Near” models a 640 m horizontal disk intersecting each occupied 350 m grid square at 25 m intervals along a cooked center spline. The decoder confirmed square centers and half-widths from the cell records. “Peak new” counts the largest number of references entering this mask between successive samples. It is direction-sensitive. The [stock measurements](stock_geometry.json) record the selected spline rank and length. Stock includes all base-level data layers regardless of variant eligibility. Contour uses Forward. The samples cover full splines including approach or runoff. No assumption about actual queueing, hysteresis, layer eligibility, unload delay, game overrides or what the camera sees is needed. Reversing the sampling direction can move the maxima.

MB means decimal megabytes of logical package records before compression. External mesh and texture dependencies, resident allocations, decompression costs and per-frame bandwidth are outside the measure. Hairpin's three occupied squares overlap the disk throughout the sampled route. That explains why its count stays high while its modeled additions remain zero.

For a first test, put several spatially related components in each package and preserve their individual bounds. Keep the existing grid and radius fixed for this test. Compare the same placement IDs, LODs, shadows and materials. Check package opens, streaming completion, actor registration, steady-state CPU time and transition spikes. Combining files and enlarging the spatial bounds of each rendering component are separate experiments. Keep a pilot in one small section until duplicate host content, hidden donors, cluster data, gameplay links and incremental edits all pass readback.

### Suggested driving windows

The [partition table](partition.csv) summarizes [5,037 original samples](stock_stations.csv) and [2,009 Contour samples](stations.csv) at 25 m intervals. The Contour rows list both full-spline distance and nominal distance from the timing gate. A negative distance indicates the approach. The timed flag is 1 between timing gates and 0 elsewhere. Join each build to [its stage label](contour_detail.csv). Use broad windows around these locations. The model has no calibrated prediction of the instant a hitch might occur.

- **El Habal** shows its largest increase in candidate package count from 3.110 to 3.135 km after green in all three pinned versions. The baseline Contour build adds 1,889 entries totaling 244.08 MB, the final 2× adds 1,359 totaling 192.65 MB and the final 4× adds 1,417 totaling 224.83 MB. The highest total counts occur around 3.59–3.61 km. Drive through 2.9–3.8 km with the same approach speed and steering line.
- **An independent reason to test that stretch** comes from the [timing study](../timing/README.md). The archived unbanked 2× road camera marked 3.125 km projects onto the finished 2× center spline at about 3.121 km after green. That costly stationary view falls inside the modeled transition. The overlap makes a useful stress test. It cannot tell us whether streaming contributed to the stationary rendering cost, and the tested builds differ.
- **Pánuco** shows its largest increase at 0.565–0.590 km and reaches 6,376 total candidates. **Kuri Bush** shows its largest increase at 3.535–3.560 km and the highest total near 7.51 km. **Hairpin** provides a useful control with the same modeled package set throughout the timed section.

## Original road and terrain

The [stock summary](stock_detail.csv) covers the package headers of all 4,741 generated level packages across the ten worlds. The table counts unique stage-local imported mesh names ending in `Track\d+_Road_\d+` and `Track\d+_Terrain_\d+`. It excludes cliffs, props, buildings, trees and other auxiliary meshes. Repeated imports of the same mesh count once. All 2,020 selected mesh packages were read. The reader identified three conventional levels of detail (LODs) for 1,976 meshes. Four meshes had two detected LODs and 37 had one. Three had unsupported layouts, two in Sisteron and one in Vargasen.

| World | Road | Terrain | Three LODs | High | Middle | Low | Track proxies | Tree proxies | Inline triangles | BG subset |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| AlsaceS2Munster | 72 | 61 | 130 | 2,179,306 | 1,151,230 | 596,622 | 44 | 210 | 346,566 | 98,971 |
| AlsaceS4Saverne | 60 | 74 | 130 | 2,494,572 | 1,156,021 | 619,916 | 41 | 82 | 317,588 | 20,664 |
| GreeceS3Elatia | 54 | 122 | 170 | 2,867,901 | 1,436,303 | 730,957 | 59 | 282 | 313,986 | 57,173 |
| GreeceS4Loutraki | 82 | 66 | 144 | 2,778,723 | 1,389,945 | 715,022 | 49 | 200 | 382,784 | 74,105 |
| MonteCarloS1Bollene | 110 | 131 | 238 | 3,991,660 | 1,914,907 | 1,043,440 | 68 | 179 | 812,928 | 32,453 |
| MonteCarloS2Sisteron | 96 | 122 | 211 | 3,522,974 | 1,748,207 | 920,548 | 63 | 263 | 499,654 | 76,478 |
| SwedenS1Vargasen | 269 | 155 | 418 | 8,459,130 | 4,054,503 | 2,169,305 | 94 | 342 | 652,998 | 286,631 |
| SwedenS3Fredriksberg | 176 | 109 | 280 | 5,367,735 | 2,633,067 | 1,385,450 | 68 | 275 | 450,424 | 121,723 |
| WalesS3HafrenNorth | 72 | 100 | 169 | 3,226,983 | 1,613,703 | 809,725 | 55 | 66 | 411,064 | 35,078 |
| WalesS4HafrenSouth | 36 | 53 | 86 | 1,550,601 | 782,967 | 403,545 | 29 | 58 | 243,614 | 47,041 |

High, middle and low in [the detailed breakdown](stock_lods.csv) estimate source triangles at each detail level by counting the first recognized triangle index buffer at each LOD. Shorter chains reuse their last level. A repeated depth or shadow buffer is never added to the main count. These estimates come from a layout detector with index-range checks. For 303 of the resolved meshes, auxiliary index buffer lengths vary. The totals for those worlds are less certain. In the two Greek and two Welsh worlds the recognized index counts agreed across buffers at each level. Actual screen-size thresholds, runtime selection, material passes and renderer settings remain unmeasured.

Hierarchical level of detail (HLOD) uses substitute representations for groups of objects. Track and tree proxies count `HLODTrack_` and `HLODTrees_` actors in the original persistent levels. All ten have one inline static mesh export per track-proxy actor by count. The inline column measures those embedded mesh exports as a group. The BG subset covers the main level's direct imports matching `MeshesTerrain/SM_.*Terrain\d+`, with other background sets omitted. Summing all detail levels and proxies as if drawn simultaneously would double-count alternative representations.

Elatia demonstrates the structure. Its 54 road and 122 terrain splits total an estimated 2.87 million high-detail triangles, 1.44 million at the next level and 731 thousand at the coarsest recognized level. The 59 inline static meshes total 314 thousand triangles. Another 19 named background terrain imports total 57 thousand triangles. The median larger XY side of the measured road split bounds is 171.7 m, compared with 175 m for terrain. The file structure supports dividing the landscape into smaller pieces and reserving lower-cost versions for distance. It does not establish the exact settings the original authors selected during gameplay.

## Contour road and terrain

The active Forward gameplay package is in the top grid level in [every pinned build](contour_detail.csv). It contains one procedural ground component with five visible sections, four distinct material references and a single shared component bound. The section reader verifies that UE mesh-section collision is disabled. The physics section below covers baked contact data separately. No alternate render LOD arrays were encoded in these five sections. The size column is the serialized component alone.

| World | Build | Road | Extension | Blend | Soil | Surround | Total | Surround % | MB |
|:--|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| El Habal | eff96d56d267 | 34,032 | 11,342 | 34,117 | 78,284 | 1,387,213 | 1,544,988 | 89.79 | 111.0 |
| El Habal 2× | cbe486bf0432 | 34,032 | 11,342 | 34,117 | 78,284 | 1,387,213 | 1,544,988 | 89.79 | 111.0 |
| El Habal 4× | caf47f403703 | 34,032 | 11,342 | 34,117 | 78,284 | 1,387,213 | 1,544,988 | 89.79 | 111.0 |
| Pánuco | 496ddedba45b | 89,160 | 29,540 | 90,132 | 58,648 | 1,204,087 | 1,471,567 | 81.82 | 113.1 |
| Kuri Bush | 0de1eaff4c70 | 121,308 | 40,449 | 144,874 | 57,293 | 1,320,181 | 1,684,105 | 78.39 | 132.2 |
| Hairpin | 5ec43432a8fe | 11,724 | 3,908 | 14,905 | 4,635 | 734,076 | 769,248 | 95.43 | 54.4 |

El Habal's road section spans about 3.0 × 4.0 km in world XY. The far-ground section spans 8.6 × 9.6 km. A component-level frustum test cannot discard the distant portions independently. Whether they reach later passes depends on the renderer and view. Keep collision, road masks, banked vertices, seam normals, projected UVs, camera positions and gameplay ownership intact when isolating the visual surround.

### A budget experiment

The generator already increases sample spacing with distance from the nearest survey rim. A distant bend on the same route can therefore retain high detail even when far from the current viewpoint.

The [scenario table](tile_model.csv) estimates the effect of separating the surround into 175 m regions. Group each existing triangle by its centroid, expand each region's bounding rectangle to enclose every vertex of its triangles, then allocate 100% of triangles through 250 m, 50% to 640 m, and 25% beyond. Preserve every other section at full density. These are illustrative design choices, with coarse ratios informed by the Greek mesh data. The thresholds are not a reverse-engineered stock LOD policy.

| World | Tiles | Near tiles at 640 m | Fixed surround | Fixed saving % | Moving surround | Moving saving % |
|:--|--:|--:|--:|--:|--:|--:|
| El Habal | 2,800 | 58 | 1,222,224 | 10.68 | 465,753 | 59.64 |
| El Habal 2× | 2,800 | 58 | 1,222,224 | 10.68 | 465,753 | 59.64 |
| El Habal 4× | 2,800 | 58 | 1,222,224 | 10.68 | 465,753 | 59.64 |
| Pánuco | 3,100 | 58 | 1,117,993 | 5.85 | 369,217 | 56.73 |
| Kuri Bush | 4,895 | 58 | 1,197,789 | 7.27 | 386,680 | 55.43 |
| Hairpin | 1,155 | 57 | 575,518 | 20.61 | 486,090 | 32.24 |

“Fixed” chooses the nearest sampled centerline point to each rectangle and subtracts 25 m to cover sampling gaps and the route tail. “Moving” repeats the allocation from each 25 m station and reports the median. Savings apply to total visual ground triangle counts against the existing five-section component, before any other culling. The model does not produce meshes, evaluate image error or predict FPS. Counting an independent file per region would worsen the existing packaging problem.

For a visual pilot, start with a continuous coarse backdrop for the full view and a few replaceable near sections, keeping the driving surface unchanged. Preserve transition silhouettes with locked edge loops and identical border normals. Avoid overlapping opaque layers. First prove seamless replacement and fallback at a long vista, hairpin and blind crest in both travel directions. Test a mesh with the same original triangle count split into bounded components separately from the LOD test. That distinguishes spatial rejection from triangle simplification. Record missing geometry, shadow changes, new package count, visual popping and CPU overhead before expanding.

## Physics and light

| World | Collision meshes | Triangles | MB | Shadow imports | Probe imports | Sun flag |
|:--|--:|--:|--:|--:|--:|--:|
| AlsaceS2Munster | 1,800 | 2,875,605 | 60.4 | 4 | 6 | On |
| AlsaceS4Saverne | 461 | 2,698,482 | 55.8 | 4 | 6 | On |
| GreeceS3Elatia | 12,731 | 3,937,535 | 88.6 | 4 | 6 | On |
| GreeceS4Loutraki | 9,388 | 4,947,808 | 104.5 | 4 | 6 | On |
| MonteCarloS1Bollene | 1,409 | 5,499,990 | 131.0 | 4 | 6 | Omitted |
| MonteCarloS2Sisteron | 2,455 | 4,830,905 | 131.0 | 4 | 6 | Omitted |
| SwedenS1Vargasen | 50,323 | 12,775,869 | 274.2 | 4 | 6 | On |
| SwedenS3Fredriksberg | 13,939 | 6,909,043 | 143.1 | 4 | 6 | On |
| WalesS3HafrenNorth | 725 | 3,499,481 | 72.0 | 4 | 6 | On |
| WalesS4HafrenSouth | 546 | 1,666,117 | 61.9 | 4 | 6 | On |
| El Habal | 552 | 1,823,892 | 65.0 | 4 | 6 | Off |
| El Habal 2× | 552 | 1,823,892 | 65.0 | 4 | 6 | Off |
| El Habal 4× | 552 | 1,823,892 | 65.0 | 4 | 6 | Off |
| Pánuco | 551 | 1,933,600 | 67.2 | 4 | 6 | Off |
| Kuri Bush | 567 | 2,030,041 | 71.4 | 4 | 6 | Off |
| Hairpin | 551 | 1,701,289 | 62.6 | 4 | 6 | Off |

Collision totals in the [physics and lighting table](physics_lighting.csv) include only indexed mesh triangles in each stage's BakedData asset. Primitive shape data and other gameplay objects are outside this metric. [A separate topology check](host_collision.json) confirms that all six preserve the XY coordinates and indices of Hafren South’s 546 host meshes with 1,666,117 triangles. Contour alters heights where needed and appends five to 21 measured contact meshes. El Habal adds 157,775 triangles, matching the four foreground visual sections by triangle count. Pánuco's added contact data has three more triangles than its foreground display mesh. The difference warrants retaining independent checks of both representations. A host triangle is not necessarily queried during a drive. Collision cost requires a timing trace. Treat changes to this path as higher risk than purely visual experiments.

The sun column decodes the shipped Sun component's precomputed-shadows flag. The two Monte Carlo stages omit the field and their inherited setting is unknown. Import counts refer to baked shadow textures and SH probe coefficient assets. Every inspected Contour world still references donor texture names while explicitly clearing the sun flag. Simply enabling it could apply shadows from a different landscape. A useful experiment would require correct route-specific lighting data or an independently verified shadow-cost change. Neither the assets nor the flag establish a GPU-time advantage by themselves.

## Reproduction and limits

Run the [public consistency check](verify.py) from the repository root with Python 3.12. It uses the standard library and reads the tables in this folder. It never reads a game installation.

```sh
python -B docs/stage-performance/geometry/verify.py
```

The check reconciles the 4,741 generated package records by grid level, 2,020 mesh classifications, 7,046 distance samples, 16 lighting and collision rows, six Contour section totals and both estimated savings. To inspect the arithmetic by hand, sum the Elatia road and terrain rows in [the LOD breakdown](stock_lods.csv) separately for high, middle and low detail. For a modelled saving, subtract the candidate surround count from the current surround count, then divide by the original **whole ground** total. For El Habal, (1,387,213 − 465,753) / 1,544,988 gives 59.64% after rounding.

The published data allow these aggregate calculations to be checked. Independent extraction requires a locally available copy of the corresponding game build and, for Contour, compatible built stages. The aggregate data cannot recreate a map, supply missing meshes, rerun the spatial queries or measure a frame. No game packages, world positions, personal data or installation receipts are included. [Study methods](../METHODS.md) explain the wider evidence and its limits.

### Repeat the measurements on a compatible installation

1. Use the original game containers as read-only sources. For each rally world, enumerate its generated level packages once, read their headers and collect unique same-world road and terrain split imports. Read the [static mesh layout detector](../../../app/engine/remixer/stagegen/build/mesh_clip.py). Require recognized position and index buffers with in-range vertex references. Count indices divided by three at each detail level. Keep unsupported meshes in the inventory with unknown triangle counts.
2. For each original world, sort the two generated packages containing a center-spline export by ascending package path. The one-based selection rank and full length appear in [stock measurements](stock_geometry.json). For the six Contour builds, use the final Forward gameplay package. The original survey checked the main level, gameplay and baked contact chunks against each Contour build’s local audit. [The cooked spline reader](../../../app/engine/remixer/stagegen/extract/splines.py) sampled curves at approximately 2 m before interpolation by cumulative 3D arc length. The foliage census uses a finer interval, so its lengths can differ slightly.
3. Read each level’s spatial grid. The [grid reader](../../../app/engine/remixer/stagegen/build/wp_hash.py) describes the layout. Check the grid-count field and its location before decoding. The grid exports in the ten original worlds used either a four-byte or a five-byte prefix. Use package references that resolve to the selected source. Check all grouped base entries share a center and 175 m half-width. Count packages once per grid entry, including logical byte length before compression.
4. At every 25 m station starting from the spline origin and stopping before its end, compute the shortest horizontal distance to each occupied base square. On each axis, subtract 175 m from the absolute difference to the center and clamp to zero. Sum the squared results and include the square if that sum is at most 640². Sum counts and bytes over included squares. Newly included squares come from set difference against the previous sample. The first sample records zero additions. Aggregate payloads use full precision before rounding. Each distance row reports logical MB to two decimal places.
5. Use [Contour ground measurements](contour_geometry.json) to check section counts, material references, dimensions, grid and scenario summaries. The order of triangle counts and horizontal dimensions is road, extension, blend, soil and surround. Dimensions are widths and depths in metres. To repeat the tile experiment, group triangles by the floor of each horizontal centroid component divided by 175 m. Measure distance to the expanded tile rectangle and apply the two allocations above. Repeating the spatial part requires local geometry.
6. Count [baked mesh indices](../../../app/engine/remixer/stagegen/extract/bakeddata.py) separately from display meshes. The original comparison tested the retained host index arrays and horizontal vertex components for exact equality before counting changes in height. Check the directional light’s explicit precomputed-shadow flag independently of its texture imports. An absent setting remains unknown.

### Source map

- [Terrain sampling](../../../app/imperial_dunes.py#L180-L207), [top-level surround assembly](../../../app/dune_surround.py#L210-L250) and [section validation](../../../app/engine/tools/procmesh.py#L135-L175).
- [Spatial registration](../../../app/engine/tools/goldhill_full_baked_package.py#L38-L100), [host actor suppression](../../../app/engine/tools/lidar_host.py#L100-L148) and [contact preservation](../../../app/engine/tools/lidar_native.py#L91-L149).
- [Sun settings](../../../app/sand_transition.py#L226-L263), [development setup](../../development.md) and [licensing and credits](../../licensing.md).
