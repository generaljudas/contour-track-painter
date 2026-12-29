# Ground sampling during authoring

29 December 2026 · [Stage performance study](README.md) · [Source](../../app/ground_sampling.py) · [Tests](../../app/test_ground_sampling.py)

On the same frozen North Wales Ridge draft, fitting ground cover fell from **50.21 s to 4.75 s**. The two builds reused the same validated road. Both produced 406,063 placements, 9,713 scenery groups and 57 replay cameras. All six generated archive files matched byte for byte. The complete build timer fell from 188.25 s to 157.23 s in this pair of runs. Work elsewhere in the build varied. The result measures authoring time. It provides no in-game frame time evidence.

## Why the first face matters

A point on a shared edge can be inside two triangles. Surfaces can also overlap at different elevations. Contour must choose the first containing triangle in the existing traversal to preserve planting height and slope. Choosing the highest surface or whichever triangle a parallel calculation finds first can change the result.

The original 16 m grid also defines the area used to propose foliage. A finer replacement would change that area. Instead, repeated height queries can use a separate 2 m lookup built from the same bounds. It groups by cell in stable face order. The point must pass the original bounding box and barycentric checks before a hit counts. An auxiliary index is released with its survey. The arrays retained for the four starter surveys ranged from 1.67 to 4.49 MiB each.

Small requests, custom adapters, very large triangles and high overlap use the existing candidate lists with bounded batches of point and triangle tests. Both paths preserve the first accepted surface, miss values, winding and grade convention. The auxiliary index allows up to 1,048,576 cell references. The tests include overlaps that span multiple batches.

## Repeat the survey check

Use the same Python environment and survey versions for both runs. Compare [the previous source](https://github.com/generaljudas/contour-track-painter/commit/4ce7d5bb86fd636496bd328dda4f375b891b0dec) with a checkout containing the change.

```powershell
python -B docs/stage-performance/terrain_probe.py --app '<previous checkout>/app'
python -B docs/stage-performance/terrain_probe.py
```

[The probe](terrain_probe.py) reads only the bundled starter surveys in a temporary profile. On each road it selects 8,192 triangles with a fixed seed. It samples a vertex, the centre, an edge midpoint and a displaced point for each triangle. The checksum includes all height, grade and gradient values in order, including misses. Compare the checksum and hit count for each road before interpreting time. The timer covers the first query, including auxiliary lookup construction.

| Survey | Hits out of 32,768 | Earlier | Updated | Checksum |
|---|---:|---:|---:|---|
| Hafren Long | 31,083 | 3.050 s | 0.100 s | Equal |
| Hafren Ridge | 31,129 | 1.537 s | 0.047 s | Equal |
| North Wales Ridge | 31,098 | 2.030 s | 0.068 s | Equal |
| North Wales Run | 31,127 | 3.120 s | 0.106 s | Equal |

In a separate Ridge pass, the 406,063 centre points shared 1,489 coarse cells with 45,207,929 possible point and triangle pairs. The updated sampler took 0.26 s after the lookup was built, compared with 4.60 s previously. A set of 974,556 synthetic root queries around the same painting took 0.62 s, down from 5.93 s. All returned arrays matched. These are individual local measurements. Different survey densities, machines and workloads will change the times.
