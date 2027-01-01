# Stage performance in Assetto Corsa Rally and Contour

**Research snapshot · 26 December 2026 · ACR Steam build 26756580**

[Forest Gravel hills and banks](forest-hills.md) compares the shipped 0.3.29 editor with the later source on an enclosed section and a steep road. It includes the Welsh references, survey checks and offline replay results.

[29 December follow-up](landscape/README.md) measures landmark clusters, open grass, Monte Carlo tree sizes and the cost of wider groups. Its offline comparison uses the same dated builds.

[Matched roadside views and archive byte accounting](roadside/README.md) compare Monte Carlo with recent forest and desert cooks of the same Welsh survey. They separate close cover, tall trees, mesh detail, components and package loading candidates.

[Authoring benchmark](terrain-sampling.md) measures ground queries and a complete offline rebuild with a frozen painting. The results concern the time spent making a stage.

[Camera and spectator planning](camera-planning.md) compares two more pairs of builds with identical layouts and archive hashes.

[Replay camera visibility](camera-coverage.md) compares changed camera layouts against identical roadside scenery.

[Scenery counts](#1-are-there-really-more-assets) · [Rendering choices](#2-where-the-original-stages-spend-their-detail) · [Hierarchy and streaming](#3-how-a-similar-population-becomes-more-work) · [Replay measurements](#4-what-improved-frame-time-in-a-real-replay) · [Experiments](#5-what-to-change-in-contour) · [Driving protocol](#6-the-test-that-can-decide-the-performance-question) · [Methods and data](METHODS.md)

**Keep Contour’s roadside planting. Change how it is grouped, how far each layer is drawn and how the distant landscape is represented.** The strongest comparison is El Habal against Elatia, the source of Contour’s Greece fill. Their foliage counts per kilometre within 40 m of the centreline differ by just 0.24%. Elatia has almost 50 times as many tree-folder placements per kilometre beyond 72 m. It also has a dedicated representation for distant trees and puts its local detail into far fewer components.

This comparison covers ten original rally worlds, the Livigno ice school as a separate check, four maintained Contour builds and two density experiments. The timing evidence comes from seven earlier PresentMon captures. There is no comparable stock driving trace in that evidence. We can explain the construction differences and identify performance improvements already measured on Contour. We cannot assign the stock FPS advantage to individual systems or guarantee a frame rate.

| Evidence | What a developer can act on |
|---|---|
| [Hierarchy readback](hism/README.md) | In three builds 92.45% of active origins missed their saved leaf bounds. Correcting just the ordering tables in memory cleared the misses. Test this change independently before attributing any FPS gain to it. |
| [Mesh bounds](hism/mesh-cache.md) | The source now reads each verified model’s own cached bounds. Two complete paintings on the same route passed the offline comparison. Check in-motion visibility and frame times separately. |
| [Geometry and streaming model](geometry/README.md) | A moving 640 m disk intersects a median 5,092 candidate package references on El Habal and 47 on Elatia. Measure load and registration costs in motion. |
| [Matched replay timings](timing/README.md) | With identical planting, the 2× changes improved interval FPS at all 16 stationary views. The median paired gain was 9.66%. Grouping, ordering and shadow settings changed together. |
| Driver feedback | The driver rejected El Habal 4× MAX v2 because nearby bushes popped into view. Keep this as a failure case. Its high stationary FPS does not justify making those settings the defaults. |

## 1. Are there really more assets?

Elatia has 1.57 million counted placements over 12.22 km of full spline. El Habal has 737 thousand over 6.53 km. Much of that apparent two-to-one difference comes from length. Within the same width of road, the gap shrinks again. **El Habal has slightly more near-road foliage per kilometre and fewer rocks.** Contour’s other maintained stages also carry substantial detail compared with the two original gravel regions.

[Compare any original world with any Contour build offline](METHODS.md#compare-two-stages). For the published table, divide each count by the full spline length before rounding.

The table counts nonzero-scale instances in the measured scenery families. A mesh is a reusable model. One placement of that model counts as one instance even if it depicts a whole clump of grass. Mesh types are distinct mesh names in those families. Foliage includes the game’s foliage folder, including plant debris. All placements also include the sampled rock and prop families. Distances use both sides combined. The final column counts tree-folder placements beyond 72 m per kilometre, including shrubs such as boxthorn. That matters for hillsides. A tree-folder placement can be a small sapling.

| World | Spline km | Meshes | All instances | All / km | Foliage within 40 m / km | Tree folder beyond 72 m / km |
|---|---:|---:|---:|---:|---:|---:|
| Elatia | 12.22 | 37 | 1,567,315 | 128,276 | 84,432 | 7,156 |
| Loutraki | 10.77 | 46 | 1,092,113 | 101,370 | 72,755 | 7,391 |
| Hafren South | 5.60 | 46 | 484,016 | 86,435 | 40,131 | 7,995 |
| Hafren North | 12.08 | 40 | 978,923 | 81,057 | 39,045 | 3,284 |
| Munster | 10.93 | 63 | 785,466 | 71,882 | 33,737 | 4,465 |
| Saverne | 9.51 | 67 | 500,374 | 52,595 | 40,414 | 2,753 |
| Bollène | 18.68 | 70 | 481,114 | 25,761 | 21,939 | 2,902 |
| Sisteron | 13.92 | 53 | 536,862 | 38,567 | 28,207 | 6,585 |
| Vargåsen | 19.29 | 37 | 260,842 | 13,525 | 8,256 | 2,800 |
| Fredriksberg | 12.80 | 34 | 215,213 | 16,808 | 10,062 | 5,440 |
| El Habal | 6.53 | 46 | 736,843 | 112,841 | 84,631 | 144 |
| Pánuco | 13.97 | 38 | 1,311,625 | 93,904 | 77,175 | 0 |
| Kuri Bush | 15.21 | 38 | 1,252,567 | 82,352 | 70,693 | 0 |
| Hairpin | 1.37 | 37 | 97,569 | 71,037 | 62,530 | 0 |
| El Habal 2× | 6.53 | 46 | 1,369,855 | 209,780 | 125,191 | 4,141 |
| El Habal 4× | 6.53 | 46 | 2,635,879 | 403,660 | 178,912 | 8,143 |

The total for the ten rally worlds is **6,902,238 positioned instances in 35,047 components**. They span very different environments. Sweden uses relatively few measured ground placements and extensive forest geometry. Its low counts cannot tell us how much snow, forest or rock fills the screen. Elatia is the best direct comparison for these Contour builds because they use the same types of gravel, dry grass, debris and shrubs.

Three different counts answer three different questions.

- **Variety.** El Habal uses 46 distinct mesh names in the measured set and Elatia uses 37. This says little about buildings, bespoke structures, effects or materials outside that set.
- **Local detail.** Elatia has 111,683 total placements per kilometre within 40 m and El Habal has 100,520. Restricting this to foliage gives 84,432 and 84,631. In the first 10 m the total is 74,415 versus 52,895. El Habal makes up ground at 10–40 m. Restoring a detailed road edge and letting low cover thin earlier is worth testing.
- **Depth.** Elatia has 87,434 tree-folder placements beyond 72 m, including 59,212 beyond 250 m. El Habal has 939 beyond 72 m and none beyond 250 m. Pánuco, Kuri Bush and Hairpin have none beyond 72 m in this set. Distant terrain can look bare even with very dense planting nearby. The 4× Habal test reaches 8,143 per kilometre beyond 72 m, above Elatia’s 7,156. The [3.125 km observations](#the-3125-km-test) show why placement counts alone are insufficient.

The 72 m threshold comes from the [original Greece fill study](https://github.com/generaljudas/contour-track-painter/blob/c2a9a12de5951e36cb9c2433a94346875bbf6ab4/docs/research-greece-fill.md). Here the bands are horizontal distances to the nearest point on the sampled spline. Contour’s painting algorithm uses a surface-following distance. Those two measures diverge on steep banks. A bend or nearby parallel road may affect more than one camera even though an instance is counted only once in the route census.

[All stage metrics](worlds.csv) · [Seven distance bands](bands.csv) · [Per-mesh evidence](assets.csv)

## 2. Where the original stages spend their detail

### Ground cover has its own controls

Supernova studio director Mauro Notarberardino described redesigning grass and ambient occlusion for high-speed travel, including changes to rendering and level-of-detail transitions. That is direct developer testimony. The files let us examine the authoring choices, while the details of ACR’s renderer remain proprietary. [Intel interview](https://game.intel.com/stories/time-to-burn-rubber-rev-up-for-early-access-assetto-corsa-rally/) · [505 Games overview](https://505games.com/introducing-assetto-corsa-rally/)

Across the ten original worlds, **5,893,069 of the measured 6,902,238 instances** use the game’s CustomGrassRegistererComponent. A total of 5,960,608 across all measured component types have an explicit positive end-cull distance. The mix varies by region. Elatia puts 1,409,728 placements on 1,315 components in PCGGrassContainer actors. In every one of these components, density scaling and cull-distance scaling are enabled, dynamic shadows and distance-field lighting participation are disabled, and reflection-capture and real-time sky-capture visibility are off. Another 3,356 instances use the grass component on a different owner. The grass system even handles pebbles and saplings.

| Elatia grass-container population | Instances | Start / end | What to take from it |
|---|---:|---:|---|
| Three merged pebble meshes | 297,737 | 80 / 100 m | Put small stones on an explicit range too |
| Most dry ground cover, debris and some young plants | 1,054,979 | 100 / 150 m | Use separate quality and shadow settings |
| A second population of the same grass clump | 57,012 | 100 / 200 m | A mesh can have more than one role |

These are component values before any game quality scaling. They do not prove an exact on-screen fade. [Epic’s foliage documentation](https://dev.epicgames.com/documentation/unreal-engine/foliage-mode-in-unreal-engine) explains the material support required for a gradual fade. A hard disappearance can still occur. Elatia’s boxthorn HISM groups often omit a distance override. Its small limestone uses an explicit 300 m end in this survey.

**Contour already uses hierarchical instancing.** The ordinary El Habal, Kuri and Hairpin builds reuse a boxthorn layout even for grass and stones. They have no explicit start/end overrides or dynamic-shadow-off override in these measured components. An absent property inherits its default. It cannot prove an infinite range or an active shadow. Pánuco already suppresses shadows on 1,297,942 placements, including much of its pebble layer, and still has no explicit end range. Keep it as a separate control.

[Decoded component policies](properties.csv) · [Contour writer](https://github.com/generaljudas/contour-track-painter/blob/c2a9a12de5951e36cb9c2433a94346875bbf6ab4/app/native_foliage.py#L254-L395)

### Distant trees can be extremely cheap in geometry

The mesh survey read the vertex, tangent, UV, colour and primary index streams for 320 named meshes. Earlier tools assumed that each successive geometry buffer was smaller and had at least 24 vertices. Some tree transitions actually **add nine vertices**, followed by buffers of only nine and twelve vertices. The older assumption missed them. The same underlying stock meshes are available to Contour. The open question is which representation ACR selects at a given screen size.

| Mesh | Triangles in successive stored levels | Consequence |
|---|---:|---|
| Boxthorn 03 | 4,838 → 4,846 → 8 → 10 | The second level still carries high geometry cost |
| Boxthorn 01 | 3,222 → 3,230 → 8 → 10 | The large saving begins at the third level |
| Blackpine 01 | 3,416 → 3,424 → 8 → 10 | Impostor and billboard materials are referenced |
| Pebbles Merge 02 | 371 → 149 → 63 | Pebbles benefit from both LOD and range |
| Dry Straw 01 / Grass Clump 01 | 44 / 56, one level each | Earlier LOD switching alone cannot simplify them |
| Field Grass 02 / Plant Debri 02 | 4 / 8, one level each | Draw distance, shadows and cluster cost deserve priority |

**Elatia contains 105,437 tree proxy instances with ForcedLodModel set to 3.** Epic documents this as selection of zero-based LOD 2, the third representation. Every one of these Elatia placements resolves to an eight-triangle buffer. The geometry arithmetic comes to 843,496 triangles for that whole proxy population versus 488.6 million if the same transforms used their first buffers. These are alternative whole-population sums. They cannot be converted into frame time, as camera visibility, alpha-tested pixels, shading, depth passes and transitions still matter. Across all ten worlds, 840,252 of 846,179 such forced-level placements resolve to at most twelve triangles.

Elatia also references **3,364 treeline planes** using a two-triangle base and a regional material. All ten original stages have HLODTrack and HLODTrees actors. The six Contour main levels still contain the same 29 track and 58 tree proxy actors inherited from Hafren South. All 87 per build are explicitly marked hidden. They describe Wales, so re-enabling them would be incorrect. I found no matching replacement proxy layer for the new routes. Count the original proxy records separately so they do not artificially inflate the local tree counts.

[Mesh levels and material indicators](mesh-buffers.csv) · [Proxy audit](proxies.csv) · [Epic’s forced LOD definition](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/StaticMeshComponent?application_version=5.6) · [How World Partition proxies work](https://dev.epicgames.com/documentation/unreal-engine/world-partition-hierarchical-level-of-detail-in-unreal-engine)

### Detail also comes from the road surface

Elatia’s generated packages contain 282 NewDecalComponent exports and 612 StaticMeshActor exports, counted separately from instances. An earlier independent material survey associated 177 of those decals with gravel tyre marks. Its material associations and visibility are provisional. Use a small number of meaningful features at braking points, cuts and road transitions. Test their screen coverage before adding a continuous decal pass. Glass, wetness, wind, dust, crowds, weather and shadow updates need their own timings. Neither the number of assets nor the compressed file size measures their shading cost.

## 3. How a similar population becomes more work

### The hierarchy matters at two scales

A component groups repeated meshes. A hierarchical instanced static mesh, or HISM, also has a tree of smaller bounding boxes. The final boxes are called leaves. The engine can use them to reject or select parts of the group. A component, a leaf, a streamed package and a GPU draw are four different things.

| Same mesh | Elatia instances per component | El Habal instances per component | Elatia active instances per leaf | El Habal active instances per leaf |
|---|---:|---:|---:|---:|
| Plant Debri 02 | 2,934 | 54 | 140.1 | 0.97 |
| Dry Straw 01 | 2,167 | 49 | 30.4 | 0.87 |
| Grass Clump 01 | 883 | 44 | 21.0 | 0.79 |
| Pebbles Merge 02 | 2,784 | 54 | 6.0 | 0.96 |
| Boxthorn 03 | 86 | 13 | 1.0 | 0.22 |

Elatia’s largest observed leaves carry 46 dry-straw plants, 36 grass clumps, eight merged pebble meshes or a single Boxthorn 03. For the first three, multiplying the maximum by the first-level vertex count gives 4,048, 4,032 and 3,952 vertices. This suggests a useful experiment with a vertex budget per leaf. Other meshes depart from this pattern, so 4,096 is a candidate value to test. It is not a proven ACR constant.

El Habal reserves 56 slots and 56 leaf boxes per group, including unused slots. It has **969,472 leaves for 736,843 placements**, versus Elatia’s 258,851 for 1,567,315. Even the 2× and 4× writers retain one leaf per slot. Larger groups alone address only part of the problem. Sampling a 150 m horizontal circle every 100 m, Elatia has a median 37,653 placement origins in 112.5 intersected components. El Habal has 34,466 in 891 components. That is about eight times the components near the car for a similar population. The circle includes all directions and ignores occlusion.

### A reproducible indexing defect comes first

The standard writer at the study revision computes cluster boxes over raw instance rows while preserving the donor’s nonidentity ordering tables. Epic defines SortedInstances as the remap from the tree to the source array. Testing both interpretations is informative. The original stock PCG instances fit their remapped boxes. Contour’s standard batches fit in raw order and often fail in remapped order.

Across **El Habal, Kuri Bush and Hairpin**, **1,929,490 of 2,086,979 active origins (92.45%)** lie outside their assigned leaf under the saved remap. Another check shows 1,002,119 of the same origins miss the 14-slot parent as well. A readback experiment changed only the two mapping tables to identity in memory. Every tested origin then fit both its leaf and parent. Pánuco already passes, as do the dense foliage groups in 2× and 4×. Their ordinary prop groups still exhibit the mismatch. The engine might rebuild or bypass this data at runtime. The measured defect warrants a fix even though the FPS effect remains unknown.

A second issue is the cached mesh extent. All 46 El Habal meshes carry the same Boxthorn 03 cache with a 4.43 m radius. A native Starwort example uses about 0.57 m. The [second writer check](hism/mesh-cache.md) compares these fields with the actual mesh, including saved extensions, independently of the ordering change. It checks transformed corners up through every ancestor.

[Independent readback and stock controls](hism/README.md) · [Per-build results](hism/audit.csv) · [Epic’s HISM definition](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Engine/Components/UHierarchicalInstancedStaticMesh-?application_version=5.5)

### Package counts on the same grid

All 16 primary builds use **350 m squares and a 640 m loading range**. The analysis swept a disk of that radius along the full road in 25 m steps and counted all base-grid package references in squares it touched. The stock sample includes direction-dependent data before runtime filtering. The Contour sample includes the active paint layer and excludes inactive host packages. Package payload totals omit external meshes and textures.

| World | Busiest square | Median nearby references | Median logical payload | Largest addition in 25 m |
|---|---:|---:|---:|---:|
| Elatia | 26 | 47 | 43.3 MB | 26 |
| Loutraki | 12 | 42 | 31.3 MB | 13 |
| Hafren South | 7 | 47 | 29.1 MB | 10 |
| El Habal | 1,561 | 5,092 | 656.4 MB | 1,889 |
| Pánuco | 980 | 3,418 | 472.5 MB | 1,129 |
| Kuri Bush | 1,090 | 3,990 | 518.0 MB | 1,090 |
| Hairpin | 1,656 | 2,687 | 348.2 MB | 0 |

The 108-fold difference in median references between El Habal and Elatia is a measure of potential package-management work. It does not mean 108 times the draw calls or 108 times the I/O. ACR can retain, prefetch or exclude packages. Hairpin is particularly useful because its three squares remain in range throughout, despite a high package count.

Each ordinary placement group gets its own generated map package. Seven additional foliage exports from the source template remain outside its live actor. Across the four maintained stages, these repeated payloads account for **7.57 GB of 10.66 GB** of paint archives. This is physical file data. It cannot be counted as visible instances or guaranteed removable space. A compact writer must rebuild export indices, dependencies, streaming references and ownership correctly.

[Geometry and streaming appendix](geometry/README.md) · [All grid measurements](geometry/partition.csv) · [25 m stations](geometry/stations.csv)

### The ground has a different problem

Among 2,020 original road and terrain split assets, 1,976 had three recognizable levels. Three could not be decoded. Elatia has 54 road and 122 terrain splits totalling roughly **2.87 → 1.44 → 0.73 million** triangles across levels, retaining the last available level for shorter chains. Its 59 track proxy actors and low-cost distant terrain sit alongside that system.

El Habal’s road, verge, soil and horizon share one procedural component with five material sections in the top-level Forward cell. The surround alone contributes **1,387,213 of 1,544,988** visual triangles and spans 8.6 × 9.6 km. The whole component has a broad visibility bound. No equivalent distance-switched chain was found for those sections. This does not establish that the GPU processes every triangle every frame.

Contour already samples the horizon more coarsely away from the route. That still leaves the ground around every distant bend detailed. In a hypothetical 175 m tile model with relative detail weights of 100%, 50% and 25% at 250 m and 640 m, a fixed distance to any part of the route reduces whole-ground triangle count by 10.7%. Re-evaluating per viewpoint projects a median 59.6% reduction. This is a design sensitivity test, with no measured FPS benefit. Keep a continuous coarse base and test a local high-detail layer with matched borders, normals, UVs and no overlapping surfaces.

Eight original worlds explicitly enable precomputed sun shadows. Both Monte Carlo worlds omit the flag. The six Contour builds explicitly disable it while retaining donor texture references. Keep the Wales shadow maps disabled. The BakedData collision audit also found fewer indexed collision triangles on El Habal than in nine of the ten stock worlds. Preserve road contact, wall queries, timing, physical materials and camber while testing the visual path.

[Terrain scenarios](geometry/tile_model.csv) · [Stock meshes](geometry/stock_detail.csv) · [Lighting and collision](geometry/physics_lighting.csv)

## 4. What improved frame time in a real replay?

An earlier controlled El Habal trial kept 1,266,024 foliage placements and all 16 unbanked camera poses fixed. Eight road locations each had a road and wide view. The optimized 2× cook raised capacity, changed local ordering, corrected foliage remaps and suppressed shadows on small cover. Foliage groups fell from 26,892 to 11,348. Total foliage hierarchy nodes actually rose from 1.64 to 1.74 million. Each change deserves its own follow-up.

| Median of 16 view statistics | 2× standard | 2× optimized | 4× MAX unbanked |
|---|---:|---:|---:|
| Frame-interval FPS | 61.32 | 68.27 | 74.97 |
| Mean GPU busy | 15.93 ms | 14.55 ms | 9.93 ms |
| p95 frame time | 17.54 ms | 15.25 ms | 13.39 ms |
| Display intervals over 20 ms | 22.30% | 9.79% | 0% |

**All 16 paired 2× views improved.** The median of the individual FPS gains was 9.66%. The median paired GPU saving was 1.38 ms. Four incomplete standard views used retakes. Dropping those pairs leaves 12 improvements out of 12 and a 10.56% median gain. Standard ran first. The samples last about 2.26 seconds each, at clear dry noon, 1080p, 75 Hz with synchronization, on a Ryzen 5 5600X and RX 6700 XT. One run order and short stationary windows limit the conclusion. These were archived captures, with no fresh drive in this investigation.

The 4× version changes planting, group capacity, lighting flags, LOD scales, draw distances and dressing. It uses start/end ranges of 14/23 m for debris, 22/38 m for grass and 265/360 m for woody foliage. It also disables shadows and distance-field lighting on the trial foliage. Non-foliage props remain separate. Its cap-limited results show headroom and a quality tradeoff. They do not isolate the cost of adding plants.

### The 3.125 km test

In the 3.125 km road view, GPU busy time was 29.20 ms for 2× standard, 25.84 ms for 2× optimized and 10.03 ms for 4× MAX. Matched road images from the unbanked optimized 2× and 4× MAX runs show thicker cover in the MAX foreground. A band of shrubs disappears from the hillside left of centre. Tape and spectators also change. Treat the hillside as a quality check, and avoid relying on the aggressive MAX range as a universal preset. [Compare local captures](METHODS.md#compare-two-stages) with the same camera position and field of view. The original frames remain private.

In the recorded 4× camera cone, applying the category end distances reduces 122,417 plant origins within 360 m to 5,904 geometric candidates. This simplified calculation ignores loading, visibility, screen coverage, mesh extent and scaling. Another useful comparison is 2× optimized at 3.125 and 4.050 km. Both have about 11,000 in-cone plants within 100 m, yet the GPU took 25.84 and 12.50 ms. A single nearby count cannot explain this difference.

### Diagnosing the rejected 4× build

The complaint concerns **nearby bushes in motion**, distinct from the missing distant hillside in the still. All 96,635 tree-folder placements in the installed 4× build carry a 0.35 LOD distance scale and 265/360 m start/end distances. The Boxthorn 01–05 meshes are all in that group. They did not accidentally inherit the 23 or 38 m short-cover limit. The dense foliage remap also passes the hierarchy check. Either problem may still involve runtime visibility or data outside those fields.

Freeze the 4× painting and replay path. Record the first appearance of specific shrubs using consecutive frames and distance to the shrub. Compare the same pass in both directions and at two speeds. A whole patch arriving late and staying present after reversing suggests a streaming or registration issue. A repeatable jump on the same shrub at the same apparent size suggests a detail transition. A repeated hard cutoff at a fixed world distance suggests culling or a missing material fade. Several causes can produce the same symptom.

- Restore only the woody LOD scale to the donor default and preserve the encoded draw range. Compare the switch from the high-detail transition to the eight-triangle impostor frame by frame.
- Restore only the woody start and end overrides to the donor behaviour, retaining the trial LOD scale. Then test both restored. Keep ground cover, groups, material overrides and shadows unchanged.
- If the symptom persists, hold render settings constant and compare preloaded versus moving playback, real mesh-cache bounds versus the template cache, and smaller spatial clusters one variable at a time. Require an actual driver pass before accepting any replacement.

### Long freezes need a separate test

The finished banked MAX run had 19 frames of at least 100 ms across the full trace. Three stalls inside the 106 trimmed views lasted 918, 1,607 and 3,020 ms. A 19.26-second gap occurred between samples. After that gap, the nine remaining stalls over half a second align with a **15.005 s cadence**, with some skipped intervals. GPU busy on the three in-view stalls was around 12 ms. A periodic CPU, memory, capture or engine task is worth investigating. The timings do not identify which one. Four later 12-second road samples were smooth inside each window, but each is shorter than one cycle.

[Timing appendix](timing/README.md) · [Matched views](timing/pairs.csv) · [Stalls](timing/max-stalls.csv) · [Camera cone counts](timing/pose-budget.csv)

## 5. What to change in Contour

Start with an isolated copy of the 3.125 km El Habal section and keep the full road in the package so the streaming context is representative. Preserve every source placement, transform, seed and camera for the first experiments. Each row below is an independent intervention. Once a row passes, repeat the comparison against the last accepted build. Keep the earlier build available to detect interactions.

| Priority | Change | What would show that it worked |
|---|---|---|
| 1. Correctness | Use consistent cluster and instance indices on the 56-slot path. Then test real per-mesh cached bounds separately. | All leaf and ancestor bounds fit, original placement IDs and transforms match, and no disappearance in motion. Log load time and FPS independently. |
| 2. Ground cover | Keep group sizes fixed. Test small-cover dynamic shadows off, then distance-field lighting off, then ranges and scaling. Include pebbles. | GPU busy falls in the 3.125 km view. Inspect midday, low sun, headlights and wet ground for losses. |
| 3. Hierarchy | Compare exact live counts, spatial sorting and mesh-dependent leaf sizes separately. Start small for shrubs, larger for straw and debris. | Fewer nodes and less padding without excessive visibility spill, popped clusters or unexpected rebuilds. |
| 4. Packaging | Keep components unchanged. Pack multiple spatial neighbours into each generated package, then test a minimal export graph. | Fewer package references and registrations, lower warm and cold p99 times, no broken references, stale cells or duplicate actors. |
| 5. Far scenery | Place silhouettes only where the route sees them. Test one real LOD 2 boxthorn proxy group with no collision, then verify switching and lighting. | The left hillside stays populated at 3.125 km, with no double rendering, gap, flicker or deep shadow. |
| 6. Terrain | Split only the visual surround into a continuous coarse landscape and independent high-detail areas. Keep all existing tyre contact data. | Lower GPU time at a fixed camera and in repeated motion. No seam, floating plant, gravel UV, horizon or collision regression. |

### A concrete first packing target

The packing model regrouped the archived El Habal coordinates mathematically without dropping any of its 736,843 placements. The model bins by horizontal tile and mesh, allows exact-size batches, caps tree meshes at 112 and packs up to 32 components per hypothetical package in each tile. Leaf counts use the rounded observed Elatia instances-per-leaf for the matching mesh, bounded to 1–128, with one for unmatched meshes. It assumes compatible materials, ordering, layers and ownership. The engine writer has not been shown to support these layouts.

| El Habal model | Components | Packages | Leaf boxes |
|---|---:|---:|---:|
| Installed | 17,312 | 17,312 | 969,472 |
| 64 m tiles, 224 cap | 7,563 | 570 | 56,571 |
| 128 m tiles, 224 cap | 5,012 | 250 | 55,500 |
| 128 m tiles, 1,024 cap | 2,750 | 184 | 54,446 |
| 256 m tiles, 4,096 cap | 1,205 | 72 | 53,789 |

**Start with the 128 m / 224 case** because a 224-slot writer already exists and the spatial limit keeps groups local. First isolate package aggregation while retaining component bounds, then test closer grouping to approach the model. Large bounds can retain work behind terrain, and new tile boundaries can concentrate loads. The last row minimizes file count in this model. It has no demonstrated runtime advantage. [All three planting models](packing.csv)

### A distance trial that protects the view

1. Test Elatia-like pebble 80/100 m, debris and dry grass 100/150 m, with the 100/200 m grass-clump variant only on exposed places. Match the measured small-cover flags in separate passes. Verify behaviour at low, medium and high foliage quality. Avoid assuming that copying a component class will register it with ACR’s custom grass system.
2. Compare a shorter intermediate test, such as 30/55 m for debris and 45/80 m for grass. Keep woody settings unchanged. Test the 14/23 m and 22/38 m MAX values only as an aggressive comparison. Keep measured minimum coverage around the car and look for rapid fade bands in replay.
3. Preserve the tall shrubs and the skyline. Survey visible hills and passes from multiple stations. Use the actual stock impostor material where supported and measure the cross-fade. Do not simply remove every shrub at 360 m. Check that shadowing, tint and wind agree as the high-detail group replaces the distant one.

At the study revision, the relevant code paths were [native_foliage.py](https://github.com/generaljudas/contour-track-painter/blob/c2a9a12de5951e36cb9c2433a94346875bbf6ab4/app/native_foliage.py), [native_cook.py](https://github.com/generaljudas/contour-track-painter/blob/c2a9a12de5951e36cb9c2433a94346875bbf6ab4/app/native_cook.py) and [the cell registrar](https://github.com/generaljudas/contour-track-painter/blob/c2a9a12de5951e36cb9c2433a94346875bbf6ab4/app/engine/tools/goldhill_full_baked_package.py). Version the writer signature. Cover deletion, partial batches, append, undo, camber and full repaint in regression tests, including archived old builds. Reject incompatible cached cells for new cooks. Keep saving manual, retain LiDAR ground and preserve pinned installs. The [HISM appendix](hism/README.md) traces the other paths.

## 6. The test that can decide the performance question

Use offline Free Practice. Start with Elatia and Loutraki as art references, Hafren South as the host reference, El Habal as the main test and Pánuco as an already-correct index control. Hairpin provides a useful steady package set. Use a fixed car, cockpit camera, field of view, clear dry noon and identical resolution, upscaling, shadows, foliage, mirror, motion blur and driver settings. Record versions, temperatures, RAM and VRAM budgets. Keep the user’s normal settings recoverable.

- **Separate FPS headroom from smoothness.** Use uncapped measurements without VSync for headroom when available and a second pass with the usual 75 Hz settings. At 75 Hz the frame budget is 13.33 ms. Preserve complete capture windows. Do not discard slow frames as outliers.
- **Hold, then move.** Record at least four minutes without parallel photo generation in the 3.125 km view and at a quieter control. Shift the start time and reverse the camera order to test the 15 s cadence. Then make full-speed cockpit passes with matched speed bands. Run the same replay twice before comparing changed builds, and verify that a real drive gives the same direction.
- **Test the transitions.** Drive El Habal from 2.9–3.8 km after green. The largest modeled jump is at 3.110–3.135 km in all three Habal builds. Original El Habal adds 1,889 candidate records, 244 MB. The projected 2× replay pose lies in that interval. The highest sustained package population occurs farther along at about 3.6 km. Also test Pánuco at 0.565–0.590 km, Kuri at 3.535–3.560 km and El Habal at 4.050 km as a camera control.
- **Separate loading from rendering.** Log PresentMon frame and displayed intervals, GPU busy, CPU time, process disk reads, hard faults, working set and dedicated and shared GPU memory. If supported, sample actual loaded primitives, render-thread and GPU pass times, shadow passes, LOD distribution, masked overdraw and registration times. Record unavailable counters as unknown. Time-correlated disk or registration spikes strengthen the case for packing. High steady GPU time that falls with reduced pixel resolution points toward shading. Neither diagnostic alone proves the cause.
- **Control repetition.** Alternate A–B–B–A and B–A–A–B order across at least two blocks. Keep first-load and warm results separate. Compare matched segments by run, reporting p50, p95, p99 and maximum frame time, counts over 20, 33.3, 50 and 100 ms per minute and seconds stalled. Report capped and uncapped results separately. Use independent runs as replicates, since adjacent frames share conditions.
- **Accept on performance and appearance together.** An improvement should exceed repeat-to-repeat variation at the slow sections and leave p99 and stalls no worse elsewhere. Compare the same driver-height and wide shots in daylight, low sun, wet conditions and night. Reject visible gaps, straight planting cuts, floating objects, disappearing shade, flickering or duplicated vegetation. Verify unchanged driving geometry and spectator safety. Keep an isolated rollback per change.

[Benchmark recording sheet](benchmark.csv) · [25 m candidate changes](geometry/stations.csv) · [Full capture evidence](timing/README.md)

## 7. Scope, uncertainty and reproducibility

**File evidence.** The survey read the ten full rally worlds and all 4,741 generated map packages once per census pass. Forward, reverse and partial menu variants share world content. The ten main levels were checked separately for proxies and treelines. The [Livigno ice school](livigno.json) has four centre splines, nine generated maps and 79,820 recognized instances in its main map. Its topology differs from the long roads and it is outside the normalized comparison. The six Contour overlays include 7,404,338 populated HISM slots, with overlap between variants. The populations should never be added together as total unique scenery.

**Which records count.** On original maps the common census covers recognized instance arrays on PCG grass, both PCG partition owner types and instanced foliage actors. It uses the build-labelled property layout and import dependencies. Four Loutraki components with 124 records used single-mesh dependency fallback. The positional comparison omits 19,410 additional transforms across six non-Greek worlds with unresolved frames, and excludes unrecognized arrays, main-level stamps, separate building and blueprint actors, spectators, spline meshes, decals, duplicate proxy layers and landscape effects. On Contour it counts only the live scenery component in each recognized 48-export placement package. All counts exclude zero-scale padding. Individual plants within one mesh are not enumerated. Reused instances in overlapping layers cannot be completely ruled out.

**Geometry checks.** Positions use the available root translation and local instance matrices. The two original road curves have no written relative pose fields and one-way nearest XY p95 separation under 0.4 m. We used the more densely sampled axis for the census, and the first extracted spline for grid exposure. Full spline distance includes approaches and runoff. Sample spacing is approximate. Hairpins, elevated crossings and far-away fields can be assigned to the nearest road arm. No terrain ray test, occlusion, quality selection or active gameplay-layer test enters these counts. Buffer reads use a validated layout for this build and do not establish the runtime shader, LOD threshold, Nanite use, dynamic-lighting method or actual draws.

**Evidence quality.** The independent [stock tree audit](hism/stock_pcg.csv) matched 15,209 original PCG HISM components containing 796,573 active transforms in ten worlds. Every mapped origin fit its leaf at 2 mm tolerance. Ignoring the remap produced 707,530 misses. The separate [Contour check](hism/audit.csv) verified eight paint trios during the study, including the two unbanked 2× variants. The historical 2× standard archive was subsequently removed in a separate cleanup. Its measurements, coordinate statistics and frame captures remain. The six pinned installed builds, actual capture sessions and modeled alternatives are deliberately distinguished. Runtime behaviour and driver acceptance remain open.

[Methods and data dictionary](METHODS.md) · [Verify the tables](verify.py) · [World summary](worlds.csv) · [Grouped census](census.csv) · [Roadside samples](circles.csv)

### Using this study in future changes

Keep these tables as a dated baseline. In a performance pull request, identify the build, changed setting and matching control. Report archive checks, measured frame times and driver observations separately. Use a fresh copy of the [benchmark sheet](benchmark.csv) for each test series and link the new results from the [roadmap](../roadmap.md). A successful package check alone cannot close a driving or appearance issue.
