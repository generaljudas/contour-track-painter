# Checking new scenery groups · 29 December 2026

[Original hierarchy audit](README.md) · [Source status](../../status.md) · [Node writer](../../../app/instance_bounds.py) · [Synthetic tests](../../../app/test_instance_bounds.py)

## What changed

In the source preview, each **new** scenery group uses the same order for IDs, stored transforms and culling boxes. Both index maps agree with that order. Each parent must cover exactly its children. Bounds round outwards when stored as single-precision floats. The reader reopens the generated package, validates its maps and checks every node, including padding. The geometry comes from the eight corners of the first readable mesh LOD. Animated foliage, displacement and mesh bounds extensions need separate consideration.

The [native writer](../../../app/native_foliage.py) uses batched matrix multiplication and range reductions. Packing, placement poses, count, padding, draw distances, materials, shadows and the template’s field 9 mesh cache stay fixed. This describes the isolated order experiment. The [subsequent mesh cache study](mesh-cache.md) changes field 9 separately. A frozen driver trial keeps its old writer behavior for reproduction.

On a normal repaint, the [writer signature](../../../app/new_stage_cook.py) prevents reuse of earlier groups. The editor can reuse the base road. Camber alone retains the parent’s layout. For a moved older cell, the [camber worker](../../../app/camber_scenery.py) follows its actual index map. Where the order differs it includes the assigned mesh corners in the bounds without changing the maps. It rejects an ambiguous mesh or frame in that case. Older dense cells can have bounds rounded slightly inward, so the worker allows one representable step before shifting a saved box. Unmodified groups stay untouched. Existing installs, saved drafts and protected builds are never migrated on open.

## Local check with an ACR installation

Use the [development environment](../../development.md) with the prepared decoder and Node runtime. Point the optional last argument at an existing empty mod template to include archive readback. The [probe](../../../build/VerifyInstanceBounds.py) reads the installed assets and writes its own temporary data, then removes the test archive. It makes no installation plan.

```powershell
python -B build/VerifyInstanceBounds.py --game '<ACR root>' --empty-pak '<package>/engine/remixer/stagegen/build/empty_mod.pak'
```

ACR build 26756580, seven asset and layout combinations, 33 cases. The synthetic placements use varied rotations and scales, a distant outlier and partial or full 56, 112 and 224-slot groups. An independent reader decodes both maps, follows every saved range and transforms each of the eight corners. It also checks the component box separately. The old control counts an active placement once per leaf if any coordinate misses by over 0.1 cm. For new nodes the allowed inward error is zero.

| Check | Observed |
|---|---:|
| Active placements outside old mapped leaves by the corner test | 272 |
| New cases with identical transform rows, payload length and field 9 cache to control | 33 / 33 |
| Successful deletions, each retiring the requested raw slot | 33 / 33 |
| Packages examined across new, edited, three camber variants and archive readback | 198 |
| Node visits across these packages | 20,934 |
| Transformed corner comparisons outside the stored boxes | 0 / 556,416 |
| New payloads read back byte for byte from temporary container | 33 / 33 |

A separate speed check timed the **encoding of one group** on a Ryzen 5 5600X, Python 3.12.16, NumPy 2.3.5. It compared revision `c941765` with the revised writer, using the same seven combinations and group sizes. Warm the mesh and variant caches once. Take the median of six blocks of three repeated encodes per case, then the median across the named cases. The last line is a subset. All 33 compatibility-mode digests matched the parent revision and all revised payload lengths matched, 4,632,608 bytes in total. The figures describe one machine and exclude first-use decoding, the rest of the cook and game rendering.

| Case | Earlier ms | Revised ms |
|---|---:|---:|
| Ordinary groups, 12 cases | 3.619 | 1.985 |
| Dense groups, 21 cases | 5.934 | 2.623 |
| Full dense groups, 3 cases | 11.134 | 4.003 |

## What still needs a drive

Use [matched moving views](../README.md#6-the-test-that-can-decide-the-performance-question). Hold the route, paintings, light, visibility, shadows and grouping constant. Watch the verge and distant canopy from both directions, include a replay pan, and log stalls, load time and frame times. There is no verified in-game speed or visibility result for this change.
