# Faster camera and spectator planning

29 December 2026 · [Engineering index](../engineering.md#check-dressing-replays-and-stage-review) · [Comparison tool](camera_probe.py)

**The source preview spends less time finding places for cameras and crowds.** On an 8.42 km North Wales Ridge painting, the forest build spent 31.36 s on that step, down from 78.83 s. The full build saved 44.05 s. These timings measure authoring on one PC. They establish no change to frame times during driving or playback.

## Paired builds

Both checkouts used ACR build 26756580, the same prepared runtime, the same surveyed road, matching ground-cache reuse and a frozen draft for each ecosystem. Both drafts use [connected power lines](landscape/networks.md) and automatic dressing with tape and officials enabled. The two versions of each painting have identical project hashes, camera reports, spectator cells, package inventories and all six archive hashes.

| Painting | Placements | Cameras | Crowd and tape cells | Earlier planning | Updated planning | Earlier build | Updated build |
|---|---:|---:|---:|---:|---:|---:|---:|
| Forest | 442,928 | 67 | 184 | 78.83 s | 31.36 s | 207.82 s | 163.77 s |
| Desert | 408,915 | 58 | 318 | 44.37 s | 21.27 s | 142.18 s | 118.55 s |

Planning includes automatic cut placement, dressing and verification against the cooked spline. The total is the build worker's timer. The two do not add together. Times elsewhere in the build varied, and the forest run overlapped other offline checks.

## Where the time went

- **Runner paths.** On the forest painting 9,196 candidate escape strips produced no usable reactions. Test the whole strip against the same prop clearances before sampling the road. Check the far feet first. Every accepted path must still pass the complete slope and height grid, actor separation and replay checks. The desert painting retains four reactions.
- **Survey coordinates.** Calculate the lateral axes for a whole row of spectators or candidate tape poles together. Keep the original two-dimensional dot product, clipped tangents, world conversion, obstacle order and random sequence. This matters even where no barrier fits. The forest planner tried 30,701 placements and retained zero spans. The desert planner retained 560 spans.
- **Cameras.** A footprint penalty can already exceed the best score before a ground query. When checking a new tripod at its minimum elevation, a plane under the eye and all targets can reject entire edges more than 25 cm below the plane. Linear interpolation keeps those edges clear. Retain both endpoints near the margin. For a replacement view, early rejection can use a subset of targets distributed across the cut. Acceptance still needs the full check.

## Reproduce

Use a separate workspace for each checkout and the same local inputs. Compare [the earlier planner](https://github.com/generaljudas/contour-track-painter/commit/c8376117943a0bdfc3bb976e356c813add6936f5) with this speed change alone. Complete two full builds, with matching cache reuse. Use their build folders containing `audit.json` and the six generated files.

```powershell
python -B docs/stage-performance/camera_probe.py '<earlier build>' '<updated build>'
```

The tool reads local files, verifies archive digests and stops on a changed painting, writer, cache, dressing, replay or package inventory. It requires two full dressed builds. Later camera revisions that change the output must use a separate comparison.

Regression coverage includes [clipped tangents, both banks, escape strips and tape](../../app/test_stage_dressing.py) and [grade planes, long edges, crests and timing gates](../../app/test_replay_cameras.py). The [planner](../../app/replay_cameras.py) and [final clearance checks](../../app/replay_clearance.py) share the ray calculation. The [dressing writer](../../app/dressing_cells.py) uses the same [survey frame](../../app/stage_dressing.py) as before.
