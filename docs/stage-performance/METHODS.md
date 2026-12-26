# Methods and data dictionary

[Stage performance study](README.md) · [Hierarchy](hism/README.md) · [Geometry and streaming](geometry/README.md) · [Replay timing](timing/README.md)

This is the 26 December 2026 baseline for Steam build **26756580**. It combines a file survey, mathematical models and previous captures. The game supplied no per-pass profiler data. A stage’s appearance, an archive measurement, a predicted workload and a measured frame time each answer a different question.

## Verify the published results

Run from the repository root with Python 3.12. The checks use the standard library and the tables in this directory. They require no Steam installation, downloads, driver profile or private reader.

```sh
python -B docs/stage-performance/verify.py
```

[The main check](verify.py) reconciles the census, mesh levels, bands, roadside populations, grid totals, build identities, packing and the matched timing result. It runs the three appendix checks as well. These are consistency checks on published evidence. Independently extracting another game build or timing a new drive requires separate inputs.

## Compare two stages

```sh
python -B docs/stage-performance/compare.py
```

Open the printed HTML file in a browser. The [generator](compare.py) reads [worlds.csv](worlds.csv) and writes a local page under the repository’s ignored `.local` directory. Pick an original stage and a Contour build. Each bar pair shares a scale. Ratios divide the Contour value by the original value. The view covers all 60 possible pairings.

For a visual check, select two local road images from the same pose and move the divider. The page uses local image files in memory. It embeds no game images and sends no data. The historical pair was road view 7 at **3,125 m after the timing line**, from unbanked El Habal 2× optimized and 4× MAX, at 1920 × 1080 in clear noon conditions. Check the left hillside, the foreground, tape and spectators against [the recorded observations](README.md#the-3125-km-test). A static pair cannot diagnose the nearby shrub pop-in seen in motion.

## Which builds can be compared?

- The original levels are the full roads in Greece, Wales, Alsace, Monte Carlo and Sweden. Count each world once across direction and menu variants. The [Livigno check](livigno.json) records the four-spline ice school separately. Its recognized arrays are in its main level.
- The six Contour rows in [worlds.csv](worlds.csv) identify the paint builds examined in the installed survey. Use `build` to join Contour rows with `content_or_build` in [the independent readback](hism/audit.csv). The stock build number is shared across ten roads, so use `key` for those worlds. Use the accent-preserving `world` label to join the other census tables.
- The **installed** Habal 2× and 4× rows represent the finished builds. The paired 2× comparison used the **unbanked** standard and optimized paints, `3c51dfbbeef4` and `4221ebcf3522`. They share planting with the 2× descendant. Equal counts alone do not establish identical builds or camera poses. The standard paint was removed after its independent verification. Its historical aggregate row is preserved. See the [capture ledger](timing/README.md) before joining results.
- The [public code snapshot](https://github.com/generaljudas/contour-track-painter/tree/c2a9a12de5951e36cb9c2433a94346875bbf6ab4) and [study base](https://github.com/generaljudas/contour-track-painter/tree/6bf0970730b31eb86f49461848a1b0953c3ee6c4) agree on the normal foliage, cook and camber writers. The experiments are documented in [2×](https://github.com/generaljudas/contour-track-painter/pull/145) and [4×](https://github.com/generaljudas/contour-track-painter/pull/146). The source revision and the identifier of an installed output serve different purposes.

## Repeat the file survey

The original survey used a local build-specific package reader and property layout, a Node decoder and Python with NumPy, SciPy and pandas. Keep game packages, reflection maps, reader setup, coordinates, individual transforms, receipts, screenshots, raw traces and local script configurations on the owner’s machine. The public data include derived counts, relative distances and statistics. They cannot reconstruct the worlds. For another build, record the reader version and validate the layout before applying the following procedure.

1. Inventory each main level and all its generated map packages. Read both centre splines at approximately one-metre spacing. Check for written relative poses, then query the nearest horizontal sample on the denser curve for every point on the shorter array. The resulting p95 is a one-way consistency check. Use the denser curve for the placement census and the first extracted curve for the independent grid sweep. Accumulate full three-dimensional sample-to-sample length, including the approach and runoff.
2. Read recognized instanced mesh arrays, retaining owner and component type separately. Resolve each mesh through the component property and imported dependencies. Use a fallback only if one possible mesh dependency exists. Loutraki required this for four components and 124 records. Count a transform as live when its matrix is finite and the sum of squared entries in the 3 × 3 linear block exceeds `1e-10`. This removes collapsed padding. It does not determine on-screen visibility.
3. For stock positions use PCG partition, PCG partition grid, PCG grass container and instanced foliage owners with resolved root translation, identity rotation and scale, and no additional written component pose. Transform into metres. Keep unresolved frames separate. For Contour use the Forward spline, the live HISM export at zero-based index 1 owned by actor 37 of the expected 48-export packages, and the writer’s local-to-world translation. Check each build against independent paint totals. Exclude donor exports from the visible population.
4. Assign each origin to its nearest sampled road point in XY. Count both sides together in half-open metre bands. Use Euclidean distance in XY for circular samples. At sharp turns this can include more than one road arm. Use the separate height check to estimate sensitivity to steep ground. There is no depth test, occlusion, camera frustum or terrain visibility in the main census.
5. Count tree nodes and leaves from the saved hierarchy and measure slot occupancy including padding in the denominator. Verify remaps independently as described in [the hierarchy audit](hism/README.md). Reconcile component, active, slot and package-byte totals by build before comparing changes.
6. For each distinct mesh name, exclude destructible duplicates and validate the position, tangent, UV, colour and primary index streams. Require consistent vertex counts, valid index ranges and a multiple of three primary indices. Keep levels in serialization order even if the next buffer grows or has fewer than 24 vertices. Count triangles as primary indices divided by three. Impostor and billboard flags indicate referenced names only.
7. Audit persistent track and tree proxy actors for explicitly written hidden flags. Join HLOD instances with forced model 3 to the third buffer. Compare its triangle sum with the same population at the first level. Separately count treeline planes. Exclude both populations from the near-road census. For roads, ground, lighting and collision follow [the geometry procedure](geometry/README.md).

## Reading the tables

| File | Rows and interpretation |
|---|---|
| [scans.csv](scans.csv) | One row per world or build. Use full-precision `route_m` for rates. `records` counts recognized components before position filtering. `positioned` counts their usable instances. `cells` counts all generated stock maps or qualifying Contour placement maps. `bytes` sums those Contour map payloads. `near40_within10z` applies a separate absolute height difference below 10 m. Empty diagnostic counters have no recorded value. |
| [census.csv](census.csv) | Components grouped by world, position eligibility, owner, component class, role, mesh, resolution method and recorded settings. Select `positioned = 1` for the common census. Other rows retain proxy, stamp and unresolved populations. `largest_leaf` is a maximum. Slots, live instances, nodes, leaves, component bytes and band counts are sums. |
| [bands.csv](bands.csv) | Seven rows per world. Census fields `b0` to `b6` mean 0–10, 10–25, 25–40, 40–72, 72–125, 125–250 and 250 m onward. The lower bound is inclusive. Tree-folder and other foliage sum to the foliage count, including debris. The rock category uses the rock prop folder. Other families go to Other. |
| [properties.csv](properties.csv) | Counts by component type and explicit policy. Distances are centimetres. Empty settings are inherited or unknown. A recorded zero is explicit. In the grouped census `written` marks a present field whose exact value could not be decoded. The summary leaves it blank. `dynamic`, `field` and `cast` refer to dynamic shadows, distance-field lighting and cast shadow. |
| [assets.csv](assets.csv) and [mesh-buffers.csv](mesh-buffers.csv) | Per-world mesh totals and distinct mesh levels. Origin span is the median diagonal of the XY bounding box of each component’s origins, rounded per component to 0.01 m. Divide total live instances by total leaves for occupancy. Level lists are in storage order. |
| [circles.csv](circles.csv) | Start at 50 m and advance 100 m along the full spline, taking the first sample at or beyond each station. `r50` uses distance below 50 m and `r150` uses distance up to 150 m. `fol`, `cells` and `groups` count foliage, distinct packages and components with an origin in the circle. The `_end` variant additionally requires distance below a positive encoded end where present. |
| [worlds.csv](worlds.csv) | Full summary. `Km` suffixes normalize by full route length. `n25`, `n40`, `veg40` and `tree72` use the band edges above. `detail40` weights each near instance by first-level triangles. `single` counts placements with one recognized mesh level. `grass` and `grasspcg` describe class and owner and can overlap. `limited` counts positive end distances. `imp` counts instances on meshes with impostor references. Circle metrics are medians unless labelled P95. |
| [proxies.csv](proxies.csv) | Main-level track and tree actor counts, explicitly hidden actors and stock forced-level totals. Blank Contour buffer totals indicate no matching stock proxy analysis for that route. |
| [Grid data](geometry/partition.csv) | A separate 25 m sweep models base-grid package exposure. `gridCount` in the world summary counts base-grid packages. `packages` counts packages containing positioned scenery. `gridRefs` is median candidate references. `peakBin` is the largest single square. MB and GB are decimal. |

## Repeat the packing model

[packing.csv](packing.csv) compares the preserved original El Habal, 2× standard and 4× control planting. A zero tile width denotes the source layout. The original inputs were placement readbacks. To test a local alternative, use the same coordinate frame and tile origin for every candidate.

1. Group by `(floor(x / tile_m), floor(y / tile_m), mesh)` with distances in metres. Cap tree meshes at 112. Apply the row’s capacity to other meshes. Emit full groups and an exact-sized tail for each nonzero remainder.
2. For each mesh, divide Elatia’s live placement total by its leaf count, round to the nearest integer with ties to even, and clamp to 1–128. Use 1 for unmatched meshes. Sum the ceiling of each new component’s population divided by that target.
3. Per tile, add the ceiling of its new component count divided by 32 to the package estimate. Verify that every input placement remains and no modeled padding is present. Reassess material, ownership, streaming and layer compatibility before implementing any candidate. This model does not predict bytes or frame time.

For a new performance submission use a private copy of [benchmark.csv](benchmark.csv). Its 20 rows are planned tests. Record the actual settings and replicate order, retain the full traces privately, and publish aggregate measurements with the [driving protocol](README.md#6-the-test-that-can-decide-the-performance-question).
