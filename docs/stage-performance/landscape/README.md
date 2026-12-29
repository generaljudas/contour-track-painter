# What makes a road feel like a place?

**29 December 2026 · Steam build 26756580 · Read-only analysis and packing experiments**

A broad grass field, a cluster of aligned solar panels and a stack of timber each need a different placement rule. The strongest common feature is the space around them. Measure the support area first. Then decide how much existing cover should remain inside, how to soften its edges and which features belong together. Vary those decisions with terrain and seed. A road with no suitable site should still work.

These measurements extend the [26 December baseline](../README.md). They cover 14,306,576 positioned instances, 20,017 resolved mesh pivots and 1,759 route samples across ten stock worlds and six selected Contour builds. Only the stock worlds contribute to the landmark tables. No road coordinates, source meshes or archive payloads are included.

The [landmark experiment](../../landmarks.md) uses these measurements in the source editor. It tests the local survey before opening a field or placing a group.

## Compare two roads locally

From the repository root, run the following in a new output location. Python 3.12 and the checked-in tables suffice. Open the resulting HTML in a browser. It makes no network requests.

```powershell
python -B docs/stage-performance/landscape/explore.py "$env:TEMP/ContourScenery.html"
```

Try **Bollène** against **El Habal** at both radii. Switch to **Power lines** for a scaled comparison of Elatia and Sisteron, **Grass** for the two Greek worlds, **Landmarks** for the two Welsh ones and **Grouping** to test the same coordinates with different capacities. **Footprints** lists the pivot and size data used to screen candidate assets.

## 1. What qualifies as a field?

An asset name and a high count are weak evidence. In [the tile survey](fields.csv), a 10 × 10 m core tile has at least 12 origins of a selected species. An open core has no tall woody origin within 10 m of its centre. Compare the same mesh in two settings.

| World and mesh | Median road offset | Median scaled height | Core tiles | Open cores | Other grass per core | Woody origins per core |
|---|---:|---:|---:|---:|---:|---:|
| Elatia · FieldGrass 02 | 11.01 m | 1.49 m | 3,157 | 3,129 | 49.80 | 4.31 |
| Loutraki · FieldGrass 02 | 17.03 m | 1.47 m | 1,892 | 115 | 39.32 | 23.59 |
| Elatia · Wide wild grass | 67.28 m | 0.50 m | 2,624 | 2,581 | 2.12 | 0.06 |
| Sisteron · Wide wild grass | 37.58 m | 0.40 m | 2,245 | 2,005 | 3.37 | 0.08 |

At Elatia the wide wild grass has just 2.12 other grass origins per core, rising to 20.63 on its border. Woody origins rise from 0.06 to 0.57. This makes a useful transition target. The narrow field grass grows among other species much closer to the road. Its median vertical scale is 4.61, applied to a 0.323 m mesh. Do not transfer that scale to the wide grass.

**Design implication.** Find connected open ground with enough lateral depth. Choose a dominant species for the interior and mix smaller tufts into the border. Keep an irregular strip of existing shrubs. Check slope, field width, return bends and the original grass mix. A long winding verge can occupy many connected tiles without forming an open field. Loutraki-like cover can be left as understory.

## 2. Farmsteads, houses and solar rows

**Correction on 29 December.** The initial survey treated some offsets from a parent as world positions. Recomputing these positions changed 12 of 58 rows covering pylons, street lighting and cabinets. The [correction and checks](networks.md#correcting-the-earlier-landmark-table) explain the effect. The grass, tree, packing, building, solar, timber and hay findings stand.

[The landmark sample](sites.csv) counts resolved actors, including distant ones. Clusters use simple distance links. A cluster can contain separate properties.

- **Sheds and farm buildings.** Elatia has 20 matches across nine meshes. Eighteen lie within 150 m of the road. At a 40 m link distance these form ten groups of up to four. Within 8 m of a building pivot, the mean low woody count is 0.25. In the surrounding ring, the mean for the same area is 1.68. Loutraki’s 12 farm matches form three groups and retain more shrubs. Distinguish the building footprint from the entire yard.
- **Dwellings.** Sisteron has 104 matches across 19 types. Only 19 are within 40 m and 44 within 150 m. Loutraki has two, both near the road. The [footprint probes](footprints.csv) measured about 41 × 39 m for one Greek residential compound and 3.72 × 6.03 m for a Monte Carlo cabin. Treat each compound as a large site. A plausible cabin location may be much too small for a house.
- **Solar.** Elatia’s 63 modules form two groups at a 12 m link distance. All have a nearest neighbour within 10° of their own axis modulo 180°. Median spacing is 5.02 m. The module is 5 m across local Y. Forty-nine have the two nearest neighbours on approximately opposite sides. No tall woody origin occurs within 8 m of a module pivot. Reserve an aligned row as a unit and leave room at its ends. Choose the number of modules from available level ground.
- **Hay.** None of Elatia’s 22 round bale pivots touch another at a 20 m link distance. Their median nearest neighbour is 25.52 m away and only three are within 40 m of the road. Use a few widely spaced accents in a compatible opening. Do not turn a field into a row of roadside markers.

## 3. Timber, power and lighting

All 319 F–K log matches on the two Hafren roads are within 40 m. North has 220 logs and 24 linked groups. South has 99 and five groups. The median road offsets are 5.73 and 6.25 m. In South all 99 logs align within 10° of the nearest neighbour. Their median horizontal pivot spacing is only 0.19 m. A stack has multiple heights. A placement algorithm using one ground height cannot safely reuse that spacing. The 9.236 m log begins near its pivot and reaches 9.192 m along local X. Use both ends to sample support and check road clearance. A flat timber laydown can use one supported layer with a small number of short logs.

The [inventory](inventory.csv) counts 212 baked cable actors in Elatia, 546 in Bollène and 1,156 in Sisteron. The three pylon counts are 72, 201 and 400. A pylon mesh alone contains no evidence of the intended wire span. At Sisteron, 259 of 389 eligible nearest-neighbour triplets form an angle of at least 150°. That does not establish which poles share a wire. In a [separate endpoint check](networks.md), 104 of 388 nearest-pole guesses there lacked a corresponding link in the measured network.

A connected line needs real socket coordinates, one owner per span, sag, cross-road and terrain clearance, continuity as cells load, and handling for a missing or removed support. Check both approach directions in game. Treat radio towers, street lamps, portable service lights and electrical cabinets as separate families. Of 35 street and pole light matches, 33 lie within 40 m. Only two of 32 portable lights do. A resolved lamp mesh says nothing about an active light source.

## 4. Monte Carlo and the cost of coverage

Bollène and Sisteron contain 85,800 and 101,331 tall woody origins. Both place distant trees in nearly every direction around a typical driver. The archive for standard El Habal has 81 plants in this size class across the entire road. It is a shrub landscape. Its main burden in these tables is the number of close placements and their groups.

| Route | Origins within 100 m | Groups within 100 m | Tall within 100 m | Origins within 360 m | After written ends | Groups after ends | Tall remaining |
|---|---:|---:|---:|---:|---:|---:|---:|
| Bollène | 5,592 | 64 | 424 | 28,583 | 11,803 | 191 | 3,224 |
| Sisteron | 6,686 | 60 | 261 | 28,787 | 12,574 | 182 | 2,008 |
| Hafren South | 15,999 | 83.5 | 655.5 | 68,341.5 | 27,644.5 | 211 | 5,905 |
| Elatia | 24,411.5 | 84 | 3 | 101,046.5 | 40,142.5 | 190 | 504.5 |
| El Habal | 22,257 | 601 | 2 | 87,082 | 87,082 | 2,112 | 7 |
| El Habal 4× | 51,140 | 385 | 2 | 300,659 | 32,580 | 755 | 7 |

Each column is the median of [circular samples](views.csv). The last three columns apply only explicit positive end distances within 360 m. An engine can scale or override those values. A component can also be streamed out or hidden. An origin is a pivot, a group is a component with at least one qualifying origin, and neither is a draw call. These six Contour archives predate some current forest work. Use this as a contrast between construction choices and include a fresh forest build in the next drive.

The [road-distance bands](bands.csv) make two observations possible. First, 26,194 of Bollène’s tall origins and 57,123 of Sisteron’s lie at least 360 m from the nearest road. Second, every tall origin in those two worlds resolves to a mesh with at most twelve triangles at its coarsest recorded detail. The data do not show which level the engine actually selected. For example, Bollène’s tall plants beyond 1 km would sum to 64,016,354 triangles at finest detail or 112,270 at coarsest. The two estimates explain the leverage of distant substitutes. Neither estimates triangles per frame.

**Experiment order.** Correct the [leaf indexing defect](../hism/README.md) and verify transformed corners. Preserve the foreground and vary grouping on identical planting. Test distance and shadow changes on low cover separately. Add skyline trees using measured silhouettes and small final detail levels. Record the same camera path and settings for each change with the [benchmark protocol](../README.md#6-the-test-that-can-decide-the-performance-question). Include CPU, GPU, loaded components and drive-time spikes. No new FPS result is claimed here.

## 5. Same plants, larger groups

The [packing trial](packing.csv) holds all placement origins constant and uses the existing 56, 112 and 224 slot capacities. It measures the cost of keeping the entire group when its horizontal box touches a 100 m circle. Ignore the tree's finer rejection for this test. It isolates one downside of wider grouping. Compare the result to the earlier [package model](../README.md#a-concrete-first-packing-target), which uses hypothetical exact-size storage.

| El Habal | Groups | Stored slots | Median groups touching | Median candidate origins | P95 candidate origins |
|---|---:|---:|---:|---:|---:|
| Archive | 17,312 | 969,472 | 613 | 26,514 | 32,721.6 |
| 50 m · 56 | 18,507 | 1,036,392 | 621 | 25,060 | 31,074.4 |
| 50 m · 224 | 9,485 | 1,079,736 | 328 | 27,113 | 34,029.2 |
| 80 m · 224 | 6,425 | 906,472 | 236 | 28,479 | 33,408.2 |
| 128 m · 224 | 4,991 | 835,016 | 198 | 28,891 | 35,545.6 |

The 80 m layout reduces median intersecting groups by 61.5%, with 7.4% more median candidates and 2.1% more at p95. At 128 m the median group reduction reaches 67.7%, with 9.0% more candidates. The short Hairpin test is more sensitive. Its median candidate population rises from 24,943.5 to 31,387.5 under the widest option. Compare 80 and 128 m on a return bend before choosing a wider default. The archived 4× build already occupies 15,032 components. An 80 m rebuild would increase that to 15,546, so a single packing policy could move an already tuned case backwards.

## Methods, reproducibility and limits

- [Verify](verify.py) uses only the checked-in tables and the [original census](../worlds.csv). It checks totals, containment, percentile order, distance bands, shape ranges, archived slots and population preservation. Run `python -B docs/stage-performance/verify.py`.
- [Footprint probe](footprints.py) needs a configured source checkout and the supported game. Run `python -B docs/stage-performance/landscape/footprints.py new-probes.csv` with a disposable Contour workspace. It reads finest detail vertices in metres and builds one component in memory per listed mesh. Existing colliders, material behavior, visibility and native bounds still require separate checks.
- [Spatial measurements](measure.py) and [packing](packing.py) consume a local normalized survey prepared using the [original extraction rules](../METHODS.md). Raw extraction inputs are excluded from the repository. Run the scripts with a survey directory and respectively a new output directory or CSV path. They do not reconstruct missing poses.
- Each world uses `KEY.npz` with XYZ `route` sampled in driving order and `pts` grouped by component, both metres rounded to 1 mm and 1 cm respectively, and `scale` with three basis lengths, vertical basis Z and yaw in degrees, rounded to four places. For stock worlds, `KEY.json` must declare `frame` equal to `world-v2` after applying the [attachment correction](networks.md#correcting-the-earlier-landmark-table). The JSON contains `world`, ordered `components` (asset basename, role, live, slots, end_cm, dynamic, cast, wpo_cm), `roots` (type, mesh path, cell, XYZ metres, pitch/yaw/roll degrees, XYZ scales) and actor `types` counts. `dimensions.json` maps mesh basenames to X/Y/Z spans in metres and finest triangle count. All 320 counts matched [mesh buffers](../mesh-buffers.csv).
- Count only finite, non-collapsed transforms in supported frames. Use the denser stock centre spline, including approach and runoff. Sample views at the first station at or beyond 50 m, then every 100 m along the 3D curve. Distances to origins are horizontal. The tables use nearest sampled road point, so classifications can change near thresholds. A tall woody origin uses tree-folder membership and at least 6 m of local Z extent after scaling. It can include a scaled shrub. The 36 sectors use tall origins after end distance checks in the outer 40–100 m or 100–360 m ring. They ignore hill and crown occlusion.
- Inspect core tiles on a world-aligned 10 m grid using eight neighbours. Repeat the largest-component test with both axes shifted by 5 m. Only six named meshes with at least 1,000 instances per route are considered. Companion grass matches other basenames containing `grass`. The border is a union of adjacent non-core tiles. A nearest-neighbour tree measures openness independently from the grid.
- For landmark families, retain decodable world transforms with a single resolved static mesh dependency. Some objects, blueprints and unresolved roots are outside this sample. Match the family patterns in the script. Measure the nearest other pivot in XY. Group by connected distance using the `links_m` column. A usable triplet requires the first neighbour beyond 1 m and the second within the link radius. The 8–24 m ring has eight times the inner disc’s area, so divide its counts by eight. Overlapping actor neighbourhoods weight dense groups more heavily. A baked cable actor count has no one-to-one relation to a pole, a circuit or a span.
- For the grouping experiment, bin positions by horizontal tile, mesh, end distance, dynamic shadow, shadow casting and world position offset distance. Split oversized groups along their longest horizontal dimension at a capacity boundary. Keep every origin once. The calculation omits material differences, component transforms, runtime streaming, mesh extents, collision and fine leaf rejection. The archive control uses the recorded real group membership. Test dependencies and placement identities independently before changing a writer.
