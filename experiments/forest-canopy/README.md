# Forest understory shade experiment

This is a developer experiment for a full Welsh Forest cook. The [Welsh Forest study](../../docs/welsh-forest.md) describes previous builds. The downloadable editor does not use this module.

## What the test changes

[canopy_trial.py](canopy_trial.py) estimates how enclosed each grass pivot is from the actual fitted tree positions. A tree starts contributing at 8 m tall and reaches full weight at 16 m. Its contribution falls with horizontal distance using a 6 m Gaussian scale and a smooth cutoff at 18 m. Elevation differences reduce the weight when a target is above the canopy or far below the root. The combined estimate saturates as more trees cover the same area. The estimate has no sun direction or time component.

Only the seven known tree meshes in the forest palette contribute to the trial cook. Manual props and unknown tree meshes contribute nothing. The adapter assigns one of four linear colour intensity multipliers to each existing grass component. It uses the least shaded pivot and the median shade, so a mixed component that reaches an opening stays at its original intensity. A component can only move one tier away from its neighbours with pivots within 1 m in 3D. This limits sharp transitions across groups and species. Three local materials already cover wild grass, ribwort and dry grass. The trial can add up to nine local variants. Each keeps the original export name and changes only the existing colour intensity parameter.

The road, sky, precomputed sun flag, ground meshes, trees and dynamic shadow settings are untouched. The trial shifts a grass material parameter permanently for the life of this build. It cannot predict how auto exposure, headlamps, rain, wind, time of day or snow will affect the result. The old Hafren probe and sun maps must remain isolated.

## Run the checks

Use the [development environment](../../docs/development.md). Run both checks from the repository root. The first uses only NumPy and SciPy. The second exercises the actual package writer with synthetic exports, an isolated workspace and no game.

```powershell
python -B experiments/forest-canopy/test_canopy_trial.py
python -B experiments/forest-canopy/test_canopy_material.py
```

For a standalone estimate, put the experiment directory on the Python import path. Call `shade(trees, targets)` with arrays of tree X, Y, root elevation and height and target X, Y and elevation. Use metres in one coordinate system. Each row gets an independent estimate from zero to one. To evaluate existing groups, concatenate the target rows in group order and call `levels(targets, group_sizes, estimates)`. The result indexes `GAINS`.

For an isolated local cook, make this module importable by the experimental worker. Hook the following call into [new_stage_cook.py](../../app/new_stage_cook.py) immediately after the final grass fit and before constructing the streaming world. Use a fresh, unbanked full forest build. Keep the resulting archive out of incremental reuse and use the normal installation plan review for any in-game test.

```python
if forest and not driver_trial and installed_base is None:
    from canopy_trial import apply_trial
    horizon_report['canopy_trial'] = apply_trial(
        fs, track.level, records + course_records, outputs, ground_art)
```

The caller supplies its in-memory packaging objects. The trial reads live transforms from the components and skips collapsed padding. It checks the level and source mesh, builds compatible material variants, verifies the modified dependencies, then reverses each change in memory and requires an exact match to the original bytes. It updates the original in-memory output list, material inventory and record overrides only after these checks.

## Offline measurements on ACR 26756580

On 26 December 2026 the original Hafren South and North lighting volumes provided 67,364 and 142,524 unique fine-grid sites between 12 m and 36 m horizontally from each centre spline. Use the 2 m horizontal sample spacing, excluding repeated upper borders, and interpolate the base of each terrain-following column from its height atlas. Estimate stock tree height as the highest vertex above the model origin times mean instance scale, excluding harvested variants. Compare the shade estimate with the fourth channel of the first spherical harmonic coefficient texture in its lowest layer. Spearman rank correlations were −0.905 on South and −0.921 on North. This is a spatial correspondence check on two reference worlds. Shader interpretation, pixel brightness and rendering cost cannot be inferred from it.

The following in-memory test read the existing Kuri Bush Welsh Forest Sprint built from [#156](https://github.com/generaljudas/contour-track-painter/pull/156). It retained all original groups. It used 96,146 tree placements and 345,121 grass pivots. The median grass group covered a 44.9 m horizontal bounding-box diagonal, making the mixed-group rule important.

| Intensity | Grass components | Grass placements |
| ---: | ---: | ---: |
| 100% | 810 | 155,268 |
| 96% | 505 | 96,112 |
| 92% | 378 | 71,690 |
| 88% | 137 | 22,051 |

No pivot below a 0.16 shade estimate changed. Of 1,607,514 pairs of pivots within 1 m, 1,501,673 had the same multiplier. The remaining 105,841 pairs differed by four percentage points. At 2 m, 659 of 5,497,084 pairs differed by more than one step. The nine uncompressed material packages totalled 541,593 bytes. The initial adapter took 5.93 seconds after the previous build had been read into memory. The bounded-memory version took 7.83 seconds in a separate run and retained all grass tiers. It batches the tree queries and uses nearest-neighbour distances instead of storing every adjacent pair of grass pivots. This excludes normal cook and installation time. Different group layouts will change these figures.

For the visual review, compare identical poses with the trial and original local grass instances. Check opening edges, steep banks, wet reflections, dusk and headlamps. Evaluate cost separately on the same moving route with only one change between builds. A reduction in material intensity alone gives no reason to expect higher FPS.
