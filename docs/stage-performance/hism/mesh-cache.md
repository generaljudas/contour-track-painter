# How big is the model inside a scenery group?

[Hierarchy study](README.md) · [Earlier order experiment](writer-check.md) · [Mesh reader](../../../app/mesh_bounds.py) · [Local probe](cache_probe.py)

**29 December 2026 · source preview · ACR build 26756580.** A tiny clump of grass and a tall spruce used to report the same local box and a 442.61 cm radius in the Contour group template. This is independent of how its instances are ordered. The source now uses the mesh's own seven saved doubles when it can verify them. This change leaves planting decisions, draw distances, shadows and the asset library alone.

## Evidence from ACR

The local probe opens the 4,741 generated maps in the [ten-world control](stock_pcg.csv). It requires the observed HISM class, PCG owner and a unique matching imported model for each component. It reads the property layout through field 9 and checks counts against field 10 and the saved inventory. This covers **15,209 groups, 796,573 slots and 114 distinct models**. It excludes other PCG owners and other instancing systems.

Every occurrence of a given model had the same local origin, half-extents and sphere radius. Those 56 bytes matched the model's saved payload exactly for **114 of 114**. A reconstruction from the first readable vertex stream agreed to within 0.00001 cm on 112 models. Two stump models had extra bounds. Copying a verified payload preserves that margin.

The [reader](../../../app/mesh_bounds.py) checks the property tail, nested box header, specific trailer, socket list against actual mesh-owned exports, optional material references against package imports and section table against the known position stream. It rejects unsupported, ambiguous, non-finite and impossible shapes. The saved box and sphere must contain the positions to 0.001 cm. The hierarchy uses the union with the observed positions, so that tolerance cannot shrink the measured envelope.

The broader catalog check below tests recognition, without a corresponding stock PCG control for every mesh. The editor can also display [landscape previews](../../editor-workflows.md#landscape-pieces) and materials. Those have separate paths.

| Readable models | Verified own bounds | Total |
|---|---:|---:|
| Trees | 162 | 162 |
| Bushes | 43 | 43 |
| Grass | 65 | 67 |
| Rocks | 350 | 353 |
| Fences | 81 | 82 |
| Props | 3,647 | 3,859 |
| Structures | 229 | 318 |
| Spectators | 7 | 27 |
| **Total** | **4,584** | **4,911** |

Of the 327 remaining models, 314 have unsupported layouts, 12 fail coverage and one fails the shape test. The catalog also had 33 entries with no readable static LOD. Some groups, such as structures, use a separate static component. Recognizing a model here does not make it eligible for placement.

## Two pairs of complete archives

Freeze a varied desert painting and a varied forest painting on the same North Wales Ridge survey. Compare the previous ordered writer (version 2) with version 3, including every transform slot in the final painting archives. The two static structures in the forest are separate and must match byte for byte. Each build also goes through the normal inventory and dependency checks. No stage was installed for this experiment.

| Sample | Groups | Active instances | Old larger | Old smaller | Already matched | Corner checks |
|---|---:|---:|---:|---:|---:|---:|
| Desert painting | 9,713 | 406,063 | 9,578 | 18 | 117 | 13,054,272 |
| Desert fixtures | 6 | 19 | 5 | 1 | 0 | 8,064 |
| Forest painting | 2,599 | 440,912 | 2,347 | 252 | 0 | 15,391,040 |
| Forest fixtures and surround | 1,569 | 118,354 | 554 | 1,015 | 0 | 5,328,512 |

All **13,887 instanced groups** matched their mesh cache. All 1,208,928 transform slots, including padding, matched byte for byte. The two cabin packages were identical. Placement IDs, grid cells and automatic camera reports (57 desert, 67 forest) matched. No omissions. The independent reader followed each node's serialized mapping and found zero misses in **33,781,888 corner checks**. These include repeated checks of a corner in a leaf and its parents.

The padded envelopes expanded 2,473 painted group boxes in the desert and 107 in the forest. No group box shrank. The largest change on one face was 2.77 cm. The reported distance from grid center to the farthest group corner changed by at most 4 cm for the desert and 2 cm for the forest. The [grid check](../../../app/engine/tools/goldhill_full_baked_package.py) still accepted every group.

The radius comparison counts **groups**, so dense clumps and small batches have the same weight. On the painted layer alone, the old radius exceeded five times the actual radius for 8,973 desert groups and 1,882 forest groups. It was under half the actual radius for 169 forest groups. This distribution cannot predict how many objects the renderer draws.

In the [writer probe](../../../build/VerifyInstanceBounds.py) another 33 small, full and dense samples pass deletion, vertical shifts and an artificial root rotation with the cache unchanged. These add 370,944 corner checks. The original ordered experiment and the legacy control still reproduce their 33 respective payloads.

## Reproduce locally

Use a [prepared source tree](../../development.md) with the bundled reader and set `CONTOUR_GAME_ROOT` to your own game. The probe uses its own temporary profile and prints counts. A comparison requires each local folder to contain its own `audit.json`, painting container and index. Use two full builds of the **same** frozen painting. Select files from the Windows workspace. Keep the owner's content and archives private.

```powershell
$probe = 'docs/stage-performance/hism/cache_probe.py'
python -B $probe
python -B $probe --catalog
python -B $probe --compare $orderedFolder $updatedFolder
python -B build/VerifyInstanceBounds.py --game $env:CONTOUR_GAME_ROOT --empty-pak $emptyPak
```

In a new LiDAR build `mesh_bounds_cache` records `mesh` or a fallback reason for each HISM. With an unknown layout the group retains the template cache and its measured vertex bounds. A repaint requires the new writer signature. Existing drafts, installs, pinned driver reproductions and camber copies keep their previous identities and layouts.

## What to test in motion

Hold the stage, painting, replay clock, light and graphics settings fixed. Compare version 2 with version 3 before changing grouping. Include a rapid pan across the verge, an exposed ridge and a tall tree line. Check for missing objects and unexpected changes in detail, then time [matched moving views](../README.md#6-the-test-that-can-decide-the-performance-question). The engine may rebuild or ignore some of the saved metadata. This study establishes archive correctness. Actual visibility, loading and frame times still need a drive.
