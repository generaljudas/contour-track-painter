# Comparing foliage on a separate stage

The development cooker can compare two native layouts for the same placements.
This experiment uses an independent full-length Imperial Dunes copy with Greece Style Fill.
There is no new editor setting or change to existing draft formats.

## What the comparison measures

Increasing vegetation and changing the renderer in a single step makes visual differences
hard to interpret. For the El Habal experiment, keep the original installation intact and
freeze the additional survey placements in the copy's painting. Save the fitted exterior
rows separately. Preserve both inputs with the audit and verify their fingerprints on reuse.

The hypothesis is that grouping more instances of the same mesh can reduce streaming
overhead without removing any plants. Global loading and larger spatial spans would change
which scenery streams together. The trial keeps the existing 50 m limit and uses the
existing dense writer only for foliage. It supports 56, 112 or 224 slots and the writer's
ground-cover shadow settings. Positions within each 56-instance subtree are ordered by
Y after grouping by X. Static structures and other props retain their usual writer.

## Maximum profile

For a stress test, pass `maximum=True` with `optimized=True` on build 26756580.
The maximum profile groups up to eight 56-slot subtrees. It rounds only the final
partial group to the next 56 slots, keeps the 50 m limit and recursively splits
the longer horizontal axis to improve subtree bounds. It disables foliage shadow
casting and distance-field lighting. It leaves unrelated props and global game
settings unchanged.

| Mesh category | Fade start | Draw limit | Instance LOD distance scale |
| --- | ---: | ---: | ---: |
| Ground debris | 14 m | 23 m | 0.45 |
| Grass and low cover | 22 m | 38 m | 0.50 |
| Shrubs and trees | 265 m | 360 m | 0.35 |

These are per-component distance settings. The material and engine determine
the visible fade. Tall plants carry the distant silhouette. Check shadow depth,
approach pop-in and aerial visibility in the actual renderer. The placement
count is independent of how many instances are visible at a given moment.
Use `build_inputs.foliage_trial.max_render` to distinguish the profile from
ordinary dense or control builds. To compare layouts, count active transforms
on each side in fixed station intervals and check coverage close to the road
separately. Road curvature and overlapping banks can change the actual area.

## Running a local comparison

Use the configured development environment and the normal frozen project and install
workflow. In separate fresh build folders, supply each trial to the Python cooker.

```python
from build_modes import build
from foliage_trial import FoliageTrial

trial = FoliageTrial(fitted_rows, width=256, optimized=False)
audit = build(snapshot, directory, progress, draft_name=title, foliage_trial=trial)
```

Repeat with `optimized=True` on the same separate copy. The width is the terrain search
apron in metres from the survey rim. Measure actual planting reach independently from
the road centreline on each side. A larger apron alone creates no extra plants.
Use a complete frozen row list with distinct IDs. Use the same camera poses, light,
weather and road profile for both captures. Restore any final bank profile through
the normal camber workflow and verify it against the original before reviewing the
finished replacement.

A trial forces a full cook. It rejects official identities, driver recipes, partial
windows, inherited banked paintings and rejected exterior rows. It records the exterior
fingerprint, count, apron, optimization setting, capacity, default and emitted foliage
group counts in `build_inputs.foliage_trial` for stage versioning. Check package readback,
group counts, asset identities and transforms separately from frame times and driving.
Keep the reviewed build and its recovery files. The exterior rows are an experiment input
and a plain editor rebuild cannot reproduce the trial from the painting alone.

Run `python -B build/OfflineChecks.py` to exercise both layouts without the game.
No survey, project, game asset, installed file or trace is distributed with this experiment.
