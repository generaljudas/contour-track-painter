# Do the instance bounds match the scenery?

[Stage performance study](../README.md) · [Methods](../METHODS.md) · [Ten original worlds](stock_pcg.csv) · [Contour and Elatia comparison](audit.csv) · [Offline check](verify.py)

**Follow-up in source, 29 December 2026.** [New groups pass the mapped-corner and archive checks](writer-check.md). This page records the earlier builds. Its code links refer to the layout at [the audited revision](https://github.com/generaljudas/contour-track-painter/tree/6bf0970).

**The standard Contour writer pairs new bounding boxes with an old index order.** Across the measured El Habal, Kuri Bush and Free Draw Hairpin builds, 1,929,490 of 2,086,979 active instance origins fell outside their assigned leaf boxes. Changing just two index arrays in memory brought every tested origin inside both its leaf and its 14-slot parent. Pánuco already passed this test.

This is a reproducible inconsistency in the saved data. The archive cannot tell us whether Assetto Corsa Rally (ACR) trusts these boxes, rebuilds the hierarchy on load or uses a fallback. It cannot establish an FPS gain or explain which individual objects a player saw.

## How the mismatch arises

A hierarchical instanced static mesh (HISM) component holds many transforms for one mesh. A tree groups them into bounding boxes. The smallest boxes are leaves. A renderer can use a parent box to reject an entire region before testing its children. A leaf's range refers to **tree order**, which can differ from the order of stored transform rows.

[Epic's HISM reference](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Engine/Components/UHierarchicalInstancedStaticMesh-?application_version=5.5) describes how `SortedInstances` maps tree indices to source rows. In every component tested here, `InstanceReorderTable` was its inverse. Two mutually inverse arrays can still describe the wrong arrangement for the boxes.

* In the original worlds, 796,573 of 796,573 tested active origins fit when the reader followed the serialized mapping. Ignoring it put 707,530 outside. This establishes the direction of the mapping empirically.
* Contour's [standard writer](../../../app/native_foliage.py#L323-L395) replaces the transforms and rebuilds each node's box from contiguous **raw rows**. It retains the source component's permutation. Its readback checks the same raw row slices, so it can pass despite the mismatch.
* The [dense writer](../../../app/native_foliage.py#L254-L320) constructs identity tables. Tree index and storage index then agree. The [cooker's selection](../../../app/new_stage_cook.py#L249-L284) uses the dense path for the hillside showcase, Pánuco. The El Habal experiments applied it selectively to foliage. They left rocks and other props on the standard path.

The source links describe the implementation examined in December 2026. The relevant writer code was unchanged between revisions `c2a9a12` and `6bf0970`. A valid nonidentity mapping must be preserved when its boxes already follow tree order. A blanket conversion to identity would break the original-world control.

## Four Forward builds

The table includes both foliage and other instanced meshes on the tested Contour actors. A slot holds one stored transform. Active transforms exclude zero-scale slots. Neither quantity measures draws per frame.

| Stage | Groups | Active transforms | Stored slots | Misses in mapped leaves | Misses in tested parents | Misses after index test |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Free Draw Hairpin | 2,637 | 97,569 | 147,672 | 90,015 (92.3%) | 51,522 | 0 |
| El Habal | 17,312 | 736,843 | 969,472 | 680,989 (92.4%) | 323,781 | 0 |
| Kuri Bush | 32,225 | 1,252,567 | 1,804,600 | 1,158,486 (92.5%) | 626,816 | 0 |
| Pánuco | 18,006 | 1,311,625 | 2,002,448 | 0 | Outside intervention | Already identity |

All 52,174 components on the first three routes used the nonidentity 56-slot layout. Their combined **92.45% leaf miss rate** and **48.02% parent miss rate** count origins, including props. The two rates overlap. An origin can miss both tests. Neither rate is a percentage of objects invisible on screen.

Pánuco provides a separate control. If its frame times also degrade, investigate the other costs in the [main study](../README.md), including component registration, streaming, ground cover and terrain.

## What the packages cost

A standard generated cell in these builds retains seven foliage exports owned by actors outside the selected actor's component list. They total **107,927 bytes per cell**. Their presence is measurable even when they never contribute a visible instance. The [cell construction code](../../../app/native_foliage.py#L204-L250) preserves the source package structure while changing actor ownership and the live component list.

| Stage | Bytes in the seven other exports across all groups | Share of the complete paint files |
| --- | ---: | ---: |
| Free Draw Hairpin | 284,603,499 | 53.0% |
| El Habal | 1,868,432,224 | 71.3% |
| Kuri Bush | 3,477,947,575 | 76.1% |
| Pánuco | 1,943,333,562 | 66.3% |

Across the four stages, these exports account for **7.57 GB of 10.66 GB** of paint files, using decimal GB. The denominator includes the paint package, table of contents and bulk file once per stage. The export sizes measure stored payload. Removing them safely would require a valid dependency graph and verification of the resulting packages. The figures give no direct estimate of recoverable memory, loading time or frame time.

### Paired El Habal 2× builds

The two unbanked variants had the same 1,266,024 foliage placements. Compare the `Habal_2x_control` and `Habal_2x_optimized` rows in [audit.csv](audit.csv). The final banked 2× and 4× versions have separate rows.

| Metric | Standard 2× | Optimized 2× |
| --- | ---: | ---: |
| Foliage components | 26,892 | 11,348 |
| Foliage slots | 1,505,952 | 1,587,712 |
| Foliage hierarchy nodes | 1,640,412 | 1,735,892 |
| Active foliage origins outside mapped leaves | 1,155,454 | 0 |
| Foliage groups explicitly disabling both shadow flags | 0 | 8,672 |
| Complete paint files in bytes | 4,251,026,041 | 2,381,770,317 |

The optimized build adds 81,760 foliage slots and 95,480 tree nodes. Its paint files are still 1,869,255,724 bytes smaller. Avoiding 15,544 copies of the seven other exports accounts for 1,677,617,288 bytes of the drop. The pairing changes group size, placement order within groups, index tables and shadow settings together. It cannot isolate the timing benefit of any one change.

## Repeating the audit

### Check the published evidence without ACR

From the repository root, use Python 3.10 or newer with its standard library.

```console
python -B docs/stage-performance/hism/verify.py
```

The script checks both CSVs, reconstructs the principal totals and exercises a synthetic 56-slot group with unused slots. Distinct tokens stand in for disjoint boxes. A cyclic shift distinguishes the forward permutation from its inverse. The test covers a valid remap, stale remap, identity-only correction and the failure caused by forcing identity on a valid sorted hierarchy. It reads no game files and makes no edits. It cannot independently regenerate the observations from the aggregates.

### Select comparable inputs

For an independent archive check, use a read-only copy of a matching local build and the [public development setup](../../development.md). The original audit used ACR Steam build **26756580**. Before comparing a custom build, match its content ID and verify the paint files against its own build hashes. All eight paint sets were verified at measurement. The unbanked standard 2× archive was later removed during retention cleanup. Its saved measurements remain in the table. A new build with different inputs is a fresh experiment.

1. **Original worlds.** Enumerate all generated map packages for the ten rally worlds listed in [stock_pcg.csv](stock_pcg.csv). The 4,741 packages contained 15,209 matching HISM components on `PCGPartitionActor` or `PCGPartitionGridActor` owners. Both Swedish worlds use the latter. Check the component class and owner independently. Track unread components separately. There were none in this selection. Main-map proxies, other component classes, the grass registration system and Livigno are outside this test. These counts cover a subset of the scenery census.
2. **Elatia sample.** Among the generated Elatia packages, select uncompressed sizes strictly between 130,000 and 1,400,000 bytes. This gives 46 packages. Select components with the `HISM_` name prefix and verify their class. These 274 components and 33,232 origins are already included in the original-world comparison. Use the sample to check the source layout and cached mesh bounds.
3. **Contour.** Inspect the generated maps in each painting overlay. The audit selected the known 48-export layout in packages up to 1,000,000 bytes. All supported variants fit below 220,000 bytes. Check that export 1 is the HISM on actor 37 using zero-based export indices. Confirm that the actor's component list contains that HISM and its root. Resolve the mesh dependency. Classify game foliage as `foliage` and other instanced meshes as `other`. Verify that exports 0 and 2 through 7 have different owners from the selected HISM before adding their serialized sizes. Exclude these seven exports from the placement count. Reconcile component, placement and cell-byte totals with a separate census. Revisit the selection if a new writer changes the layout.

The public [container reader](../../../app/engine/remixer/stagegen/extract/iostore.py), [package parser](../../../app/engine/remixer/stagegen/extract/zen.py), [property reader](../../../app/engine/remixer/stagegen/extract/unversioned.py) and [instance and tree helpers](../../../app/engine/remixer/stagegen/build/foliage.py) cover the underlying records. [Dependency groups](../../../app/engine/tools/zen_dependency_edit.py) and [import resolution](../../../app/engine/tools/native.py) identify the active mesh. Work with copies in memory and keep source assets and individual transforms out of reports.

### Decode and test the mapping

Read the component property header, including explicit zero fields. In the checked layouts the first six populated fields are 2, 3, 4, 9, 10 and 15. They contain the sorted indices, built count, component bounds, cached mesh bounds, render count and random seed. Account for optional fields 18, 20 and 21 before the reverse index array in field 26. Validate the layout and counts before using any offsets. These field numbers are specific to the checked class and build.

Read the instance matrices and hierarchy using `find_instances` and `_cluster_tree`. In the measured records each matrix occupies 128 bytes and each node 64 bytes. Verify that both tables permute every slot exactly once and are mutual inverses. Include padding slots when checking the order and tree coverage. Exclude them when counting active origins. Work in component space. These layouts have no translated origin. Confirm that the component and root-box centres agree within 1 cm on each axis. Treat other layouts separately.

```text
N = stored slot count
require built count = render count = matrix count = N
require inverse[sorted[i]] = i for every index i in [0, N)
select leaves by the absence of children
sort leaves by first instance and require exact coverage of [0, N)
for each leaf and each index i in its inclusive first-to-last range
    row = sorted[i] for the mapped test, or i for the raw-order control
    skip if all three basis vectors of matrix[row] are zero
    origin = translation of matrix[row]
    count one miss if any axis lies more than 0.2 cm outside the leaf
```

Promote stored single-precision bounds to double precision before applying the 2 mm tolerance. Count a component as affected when at least one active origin misses. Use the same test for each contiguous 14-slot parent on standard Contour groups.

For the intervention, select only nonidentity Contour groups and require 56 slots. Replace **both** index tables with consecutive indices in a temporary copy. Decode again, verify that all transforms and tree nodes are unchanged, then repeat the mapped leaf and parent tests. Preserve row order, flags, padding, membership, scales and light settings. Save no modified package.

A matching pivot is a useful first check. It does not guarantee containment of every vertex or a moving branch. A mesh with a pivot outside its geometry also needs an explicit corner check.

### Read the aggregate tables

* `content_or_build` is the game build for the Elatia sample and the abbreviated content ID for a Contour build. The same `paint_trio_bytes` value repeats on both role rows. Use it once per build. Sum component, cell and other-export bytes across roles separately.
* `sorted_origin_misses` uses tree order. `raw_origin_misses` ignores the index table. `sorted_bad_groups` counts affected components. `tested_active` is the denominator for the identity intervention and its parent checks. Zero tested instances means the intervention did not run for that row.
* `cache_variants` and `cached_bounds` count distinct serialized field 9 bounds. In the Elatia sample, three boxthorn variants have cached radii of approximately 2.37, 3.50 and 4.43 m. Starwort has 0.57 m. Every tested Contour group retained the same 4.43 m template cache across different meshes. This field is separate from the node boxes tested above. Its effect on rebuilding is unmeasured.
* `explicit_shadow_off_groups` requires both `CastShadow` and `bCastDynamicShadow` explicitly false. `explicit_cull_groups` requires both start and end distances in the component. An omitted field can inherit a default. A serialized distance cannot establish the visible transition by itself.

## Tests before changing the writer

1. Keep the standard 56-slot groups, exact row order and render settings fixed. Correct the two tables only where the new boxes follow raw order. Independently validate transformed mesh corners against every mapped leaf and ancestor. Exercise partial groups, distant outliers and valid nonidentity layouts. Compare matched moving views and frame times against the unchanged build.
2. Test mesh-specific cached bounds separately. Check whether loading causes a hierarchy rebuild. Then trial spatial ordering, exact population counts and mesh-specific leaf sizes one change at a time. Preserve stable placement IDs and verify the [batching limits](../../../app/native_cook.py#L20-L58).
3. Test grouping neighbouring components into fewer packages separately from removing other exports. Check actor references, dependency closure, material overrides, [stream registration](../../../app/new_stage_cook.py#L285-L311), repeated transitions in both directions and load-time spikes.
4. Introduce a scenery writer revision in the [build signature](../../../app/new_stage_cook.py#L29-L42). Reject incompatible [incremental reuse](../../../app/incremental_paint.py#L510). The [camber path](../../../app/camber_scenery.py#L224-L255) also indexes raw ranges. Check deletion, append, undo, camber, full repaint and rollback in isolated fixtures. Preserve existing installs and geometry through migration. Archive correctness, runtime performance and driver acceptance each need separate evidence.
