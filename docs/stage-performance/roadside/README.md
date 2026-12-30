
# Roadside detail and streaming pressure

29 December 2026 · ACR Steam build 26756580 · Archive measurements

Bollène and Sisteron have 85,800 and 101,331 tall tree origins along 18.68 and 13.92 km respectively. A current Welsh Forest cook has 77,687 along 8.42 km and puts significantly more trees into a typical nearby view. Compare the foreground and component grouping before altering the skyline. On a different Contour cook of the **same Welsh road**, the desert has more small plants and many more components per view.

## What the driver is likely to look at

Sample forward and reverse views every 100 m using a 90° horizontal field of view, 16:9 framing, and an eye 1.6 m above the source spline. The numbers below are medians at 150 m from the eye after positive end distances have been applied.

| Stage | Candidate origins | Components | Tall plants | Plants up to 1.5 m | Origins with dynamic shadows or all shadows explicitly disabled |
|---|---:|---:|---:|---:|---:|
| Bollène | 3,344 | 44 | 213 | 2,762 | 3,058 |
| Sisteron | 4,168 | 43 | 132 | 3,555 | 3,929 |
| Elatia | 15,387 | 63 | 2 | 13,444 | 14,687 |
| Hafren South | 9,152 | 63 | 357 | 6,384 | 8,547 |
| El Habal | 14,941 | 427 | 1 | 13,037 | 0 |
| Welsh Forest trial | 4,876 | 68 | 671 | 3,632 | 3,949 |
| Welsh desert trial | 7,093 | 206 | 0 | 6,581 | 0 |

At 40 m, a typical cone contains 478 origins for Bollène, 669 for Sisteron, 1,855 for Welsh Forest and 1,515 for Welsh desert. Stock Monte Carlo uses the foreground more sparingly even though its hills appear wooded over long distances. At 640 m, the same cones contain approximately 1,987, 1,548 and 5,611 tall eligible origins for Bollène, Sisteron and Welsh Forest respectively. The Welsh trial gives a denser local canopy by design. The two Welsh builds use the same surveyed road, but the ensemble of assets, their distribution, native group capacity and lighting settings differ.

The counts in [the view table](views.csv) omit separate stock HLODs, baked proxies, terrain, buildings, decals and crowds. A plant qualifies when the approximate centre of its vertical extent is in the cone. Tall plants come from a tree folder and have a scaled local height of at least 6 m. Bounds, occlusion, fade interpolation, real-time shadow cascades, foliage motion, material complexity and renderer quality overrides remain unknown. An absent flag is unknown or inherited. The zero entries in the last column do not establish that those instances cast shadows.

### Detail choices have a large range

In the 640 m cones, every eligible tall origin in the three wooded cases resolves to a final mesh level with at most twelve triangles. Assigning each tall instance its initial mesh buffer gives typical per-cone sums of **9.73 million** triangles in Bollène, **6.44 million** in Sisteron and **29.76 million** in Welsh Forest. A model using the second level below 96 pixels of projected plant height and the third below 24 pixels gives **9.44**, **5.26** and **27.59 million**. The values differ even at the same thresholds because the scales, distances and mesh level chains differ. Those thresholds are a sensitivity example and cannot estimate the actual choice made by ACR. Wider 640 m figures are useful for evaluating asset families, while earlier close-level tables remain useful for soil and grass.

Stock geometry has another tool. Both Monte Carlo worlds have large forced-level proxy populations, and Bollène additionally uses treeline planes. These are exported separately from ordinary tree groups. The older [proxy census](../proxies.csv) reports 94,632 and 112,460 decoded tree proxy placements forced to model 3 in Bollène and Sisteron. Count them independently to avoid double-counting alternate representations. A tree's last buffer may already be cheap while the engine spends work registering near components, drawing masked pixels and shading shadows. [Instanced mesh and LOD behaviour in Unreal Engine](https://dev.epicgames.com/documentation/en-us/unreal-engine/instanced-static-mesh-component-in-unreal-engine?application_version=5.6) · [World Partition proxies in Unreal Engine](https://dev.epicgames.com/documentation/en-us/unreal-engine/world-partition-hierarchical-level-of-detail-in-unreal-engine?application_version=5.6)

## One scenery group per generated package

The [byte split](storage.csv) reads the complete audit and the live component of each verified HISM package, including outer woodland and instanced course markings. The fitted Welsh Forest contains 561,172 live transforms. Its desert counterpart has 408,917. The latter uses many more 56-slot groups, while forest packs lots of 224-slot groups.

| Welsh archive | Groups and packages | Bytes in the active HISM components | Other exports | Headers and remainder | Total foliage package bytes |
|---|---:|---:|---:|---:|---:|
| Forest | 4,165 | 139.24 MB | 468.13 MB | 32.51 MB | 639.88 MB |
| Desert | 9,777 | 117.29 MB | 1,098.90 MB | 72.79 MB | 1,288.98 MB |

The active HISM component bytes include the padded transforms and hierarchy. The other exports include the live actor and retained stock-template payload. The biggest retained components in six sampled packages are other foliage arrays with 39,962, 27,707 and 20,450 bytes apiece. The writer deliberately removes the donor actors from the active actor array and keeps the related exports around. Treat the byte shares as serialized payloads. They do not establish which objects ACR constructs, when the compressed data is read, or how much VRAM it uses.

A 640 m horizontal streaming query over the actual base squares intersects a median **1,636** forest packages and **4,046** desert packages. The associated logical payloads are **253 MB** and **533 MB**. The largest changes into new squares add 483 forest packages or 1,318 desert packages between adjacent 25 m samples. Each excludes road, ground, dressing and other providers. Under [the same geometric query](../geometry/README.md#how-much-scenery-can-a-streaming-query-encounter), Bollène and Sisteron intersect a median of 58 and 51 **base-grid** packages across the entire generated stock layer. They contain multiple components in a package. Stock and Contour use many of the same rendering concepts. The difference in package structure is a candidate explanation for heavier loading and registration on a new Contour road.

The [packing calculation](packing.csv) leaves each component and its streaming square fixed. It asks how many package references would remain if a package could hold up to four, eight or sixteen existing components in a square. That distinguishes the cost of package fan-out from group culling. Up to four components per package takes the median forest query from 1,636 to **416** packages and the desert query from 4,046 to **1,014**. At a capacity of sixteen the medians are **110** and **256**. These are modelled reference counts. There is no corresponding packed build. An experiment needs to preserve the actor and component dependency graph, per-component material references, stored bounds, instance order, colliders and exact placement lists through painting and camber edits.

## Where to spend the next in-game comparison

1. **Separate package count from scene detail.** Measure a compact overlay against a byte-checked normal build using the same component boundaries. Test start load, moving load spikes and long stationary camera dwell. Use the sector where the cold query adds the most packages. Monitor CPU time, reads, hard faults and both cold and warm frame-time distribution.
2. **Keep the skyline and test the 40–150 m band.** Restrict experiments to the ground-cover class first. Vary ranges and shadows one at a time. Check backlit grass, headlights, wet terrain and camera approaches. A previous aggressive El Habal version gained stationary FPS but lost driver acceptance due to noticeable shrub pop-in. [Matched timings and driver verdict](../timing/README.md)
3. **Use distant proxies only where they preserve the profile of a ridge.** Check a long view and a hairpin where the substitution will be exposed. Verify the silhouette, leaf tint, transition, shadows and ability to drive both directions. Capture the same pose and weather for stock and Contour. [Repeatable live benchmark procedure](../README.md#6-the-test-that-can-decide-the-performance-question)

## Reproduce the archive measurements

Run the [aggregate verifier](verify.py) with standard Python 3.12 from the repo root. For extraction, use the [development environment](../../development.md), the pinned decoder and independent output and profile paths. Normalized coordinate surveys remain private. The only public inputs needed for rechecking the math are the tables.

```powershell
python -B docs/stage-performance/roadside/verify.py
python -B docs/stage-performance/roadside/read_archive.py "<forest cook>" "<new private forest census>"
python -B docs/stage-performance/roadside/read_archive.py "<desert cook>" "<new private desert census>"
python -B docs/stage-performance/roadside/measure.py "<corrected survey directory>" "<new results directory>" --archive Wales-forest "<private forest census>" --archive Wales-desert "<private desert census>"
```

Use the layout in [the original extraction guide](../landscape/README.md#methods-reproducibility-and-limits). Each source survey consists of the local world metadata, a route in driving order, metre-based world positions and the three basis lengths, plus mesh size measurements. Verify the common stock and historic Contour counts before comparing. For a recent Contour archive, provide a checked native folder with its audit and retained paint trio. The reader checks source chunk digests, world export references, active transforms and stored slot counts. It decodes positive end distances from the supported layout. It writes per-group measurements and positions only to the specified private directory. The built-in route reader uses the final Forward centre spline at a maximum one-metre target spacing. Neither script launches ACR or touches its installed files.

Choose the local heading from points 10 m before and after the station. Count in three-dimensional intervals around the eye independently of the grid query. Use the height times 960 divided by positive forward depth to express apparent height in nominal pixels. The scripts label unrecognized detail chains separately and exclude their triangles. The 25 m loading query checks distance to the 350 m square rather than to its centre and counts each included package once. Include route-pinned groups in each query. Exclude approach and stopping segments only if the question is specifically about timed running. These checks use the full source splines.

No new ACR timing was recorded for this study. The observations rank experiments and clarify what to measure when ACR can be used.
