# El Habal replay evidence

[Stage performance study](../README.md) · [Methods and limits](../METHODS.md)

**The two 2X controls held planting fixed.** Both unbanked 2X builds contain 1,266,024 foliage placements, with the same road, crowd and 16 camera poses. The optimized version changed spatial grouping, capacity and ground-cover shadow flags together. It cut the group count from 26,892 to 11,348 and improved FPS, mean GPU busy time and p95 frame time at every pose. The data cannot assign the gain to one setting.

The December 2026 captures used offline ACR 26756580, clear dry noon, 1920 × 1080 at 75 Hz, Ryzen 5 5600X and Radeon RX 6700 XT. The seven retained PresentMon files each record one acr.exe swap chain with SyncInterval 1. The camera is stationary during each window. No stock drive or full-speed Contour drive is measured here.

**Driver verdict.** The driver rejected the finished MAX version because nearby bushes popped into view while driving. Keep MAX as an example of a visual regression. Its high stationary FPS does not justify adopting the settings. The individual cause remains unresolved.

## Builds measured

The experimental variants use the 6.20 km El Habal – La Noria Forward route. Neither the original showcase (`eff96d56d267`) nor the banked 2X trial (`cbe486bf0432`) was timed here. Use the content IDs to distinguish builds with the same route and camera stations.

| Variant | Content ID | Foliage placements | Foliage groups | Maximum slots per group |
|---|---|---:|---:|---:|
| 2X standard | `3c51dfbbeef4` | 1,266,024 | 26,892 | 56 |
| 2X optimized | `4221ebcf3522` | 1,266,024 | 11,348 | 224 |
| 4X MAX unbanked | `629c50cc2619` | 2,532,048 | 12,327 | 448 |
| 4X MAX finished | `caf47f403703` | 2,532,048 | 12,327 | 448 |

The 2X and 4X labels refer to multiples of the original 633,012 foliage placements. Counts include grass, debris and woody vegetation and exclude zero-scale padding and props. A group is a hierarchical instanced static mesh component. The 2X optimized and MAX writers both kept each group within a 50 m span. MAX subdivided the planting spatially and used these experimental settings.

| Category | Fade start | End distance | LOD distance scale |
|---|---:|---:|---:|
| Debris | 14 m | 23 m | 0.45 |
| Grass and other short cover | 22 m | 38 m | 0.50 |
| Woody plants | 265 m | 360 m | 0.35 |

Both MAX variants also disabled foliage shadow casting and distance-field lighting. These are encoded settings. The images and timings cannot establish which settings determined the distance at which a particular bush appeared.

## Matched camera results

Each row reports the median of 16 separate view statistics. Each view has about 2.26 seconds of data. The 4X rows changed planting, grouping, LOD distance scale, fade ranges, shadows, distance-field lighting, crowds and tape. The final 4X version also has 19 camber edits. There is no timed 4X standard control.

| Build | FPS by frame intervals | FPS by fixed window | Mean GPU busy, ms | p95 frame time, ms | Share displayed over 20 ms |
|---|---:|---:|---:|---:|---:|
| 2X standard | 61.32 | 61.49 | 15.93 | 17.54 | 22.30% |
| 2X optimized | 68.27 | 68.35 | 14.55 | 15.25 | 9.79% |
| 4X MAX unbanked | 74.97 | 74.77 | 9.93 | 13.39 | 0% |
| 4X MAX finished | 74.97 | 74.77 | 10.00 | 13.40 | 0% |

The median paired FPS gain in 2X was **9.66%**, ranging from 4.10% to 18.28%. Median paired savings were **1.46 ms per frame** and **1.38 ms of GPU busy time**. Standard ran first. Four incomplete standard views were replaced by complete retakes. Excluding them gives 12 improvements in 12 pairs and a median gain of 10.56%. Eight locations with two views apiece and one run per variant leave order, cache and exposure effects unresolved. The result supports a follow-up experiment with separate switches and reversed run order.

**3.125 km road is a useful stress case.** With 2X standard, 2X optimized and 4X MAX unbanked it cost 29.20, 25.84 and 10.03 ms of GPU busy time respectively. FPS reached 34.05, 38.53 and 74.97. The matched images show a visual trade-off between 2X optimized and MAX unbanked. Near grass thickens, while a band of shrubs on the distant hillside left of centre disappears. The tape also moves. Keep this view in the visual check and look for the hillside changing abruptly when approaching at speed.

## Geometric check at the same cameras

We projected each foliage placement origin from the archived package readbacks into the recorded 16:9 camera cone. A group counts once if at least one origin qualifies. Draw calls were not measured. Each value is a median over 16 poses. The common 100 m and 360 m ranges are comparison distances chosen for this analysis. Actual 2X draw ranges remain unknown.

| Build | Plants within 100 m | Groups within 100 m | Plants within 360 m | Groups within 360 m |
|---|---:|---:|---:|---:|
| 2X standard | 9,828 | 286 | 44,417 | 1,176.5 |
| 2X optimized | 9,828 | 124.5 | 44,417 | 483 |
| 4X MAX unbanked | 14,621 | 117 | 84,296.5 | 486.5 |

For the 4X planting at 3.125 km road, a uniform 360 m cone contains 122,417 plant origins. Applying the MAX category end distances of 23 m for debris, 38 m for grass and 360 m for woody vegetation leaves 5,904. The largest reduction applies to short cover. This calculation illustrates what the distance policy targets. It omits mesh extent, occlusion, terrain, loaded cells, quality multipliers, fade, LOD, shadows and the engine's actual culling decisions. It cannot count draws, pixels, visible plants or GPU work. The identical-category test on 2X is hypothetical.

The 2X optimized road poses at 3.125 and 4.050 km illustrate why a single radius is inadequate. They have 11,169 and 11,030 origins inside 100 m but cost 25.84 and 12.50 ms of GPU busy time. At a kilometre the cones contain 253,189 and 30,690 origins. Other poses with long sightlines were much cheaper, including 5.125 km road at 211,589 origins and 13.11 ms. Test sightline, cover cost, terrain occlusion and shadow range independently.

## Hitches in the finished 4X pass

Among all 106 road and wide windows, including the matched 16, 88 reached 74.5 FPS. Fixed-window median was 75.22 FPS, consistent with integer counting in short windows at a 75 Hz cap. The first pass had 19 frames of at least 100 ms across the full trace, including transitions. Three intersected the trimmed samples.

| Pose | Frame time | Previous frame displayed | GPU busy on long frame | Fixed-window FPS |
|---|---:|---:|---:|---:|
| 2.250 km wide | 918 ms | 880 ms | 11.63 ms | 46.90 |
| 2.500 km road | 1,607 ms | 1,574 ms | 12.42 ms | 5.94 |
| 2.750 km road | 3,020 ms | 2,988 ms | 11.58 ms | 0.00 |

Zero means no CPU frame started inside that sample. The longest frame, 19.26 seconds, occurred between windows near 1.750 km. Preview processing ran alongside the original pass. Follow-up road windows of about 12 seconds each at 1.750, 2.500, 2.750 and 3.125 km without parallel preview generation had a worst overlapping frame of 13.61 ms. A separate 123.9 ms frame occurred between repeats. The 2.250 km wide view was never repeated in this set.

**A timing clue deserves a longer test.** After the longest freeze, every remaining frame above 500 ms in this trace began on a roughly 15.005 s cadence. Six consecutive starts were followed by three more at skipped intervals. The actual starts in seconds from trace start were 151.056, 166.061, 181.066, 196.071, 211.077, 226.082, 271.097, 301.107 and 331.118. Fitting these nine starts to ticks 0, 1, 2, 3, 4, 5, 8, 10 and 12 gives a 15.00513 s period with under 0.05 ms maximum residual. This is a retrospective pattern in one VSync-paced capture. It does not identify a process or timer. The modest GPU busy values give little support for seconds of continuous GPU work on those frames.

Repeat a full pass without previews, then vary camera order and dwell. Hold one camera for at least four minutes, since 12 seconds is shorter than the observed period. Log process CPU activity, disk reads, page faults and memory usage alongside frame times. Check whether stalls track wall time or traversal of specific cells. Preserve cold passes, warm passes and transitions separately. Repeat in motion with stock and Contour routes under the same conditions.

## Reproduce the published calculations

Run this from the repository root with Python 3.12. The [verification script](verify.py) uses only the standard library and these public tables. It reads the saved aggregates and prints the matched medians, paired improvements, geometric checks and stall timing fit.

```sh
python -B docs/stage-performance/timing/verify.py
```

| Table | Unit of observation |
|---|---|
| [Camera windows](windows.csv) | 158 complete windows, including four longer repeats recorded separately |
| [2X pairs](pairs.csv) | Differences for the same 16 road and wide views |
| [Geometric counts](pose-budget.csv) | 16 views for each of three unbanked builds at seven common radii and one category-specific filter |
| [Long frames](max-stalls.csv) | 19 first-pass events and one repeat event of at least 100 ms, including transitions |
| [Summary](timing.json) | Aggregate statistics before rounding individual table rows |

The `m` field gives metres along the stage. In the long-frame table, `start_s` is elapsed time from the beginning of that capture. Empty `overlap` values indicate events outside the trimmed samples. Blank interval rates and GPU means indicate insufficient frame starts. The category-specific columns ending in `max_ends` apply the three MAX end distances to each planting as a geometric exercise. The `displayed_gt20_ms` field counts rows, while `display_gt20_pct` reports a percentage.

### How to repeat the measurement

1. Fix the game build, graphics options, resolution, sync, car, replay, dry weather and noon lighting. Record identical road and wide camera poses for each comparison at 250, 1,125, 2,250, 3,125, 4,050, 4,350, 5,125 and 6,000 m. The wider survey used 125 m spacing with additional chosen stations and the finish. Exclude aerial shots.
2. Record the game process with PresentMon. Verify the active swap chain, camera alignment, streaming readiness and nearby instance presence before measuring. Use the same clock for sample boundaries and frame starts. Deduplicate overlapping captures. Mark incomplete views and retake them separately. Keep stalls in every complete window.
3. Use 2.50 seconds for matched views, 1.25 seconds for the other survey views and 12.25 seconds for long repeats. Trim 120 ms at each end. Count frame starts at or after the trimmed start and before the trimmed end. Fixed FPS equals this count divided by the trimmed duration in seconds. For at least two starts, interval FPS equals `(count − 1) / seconds between first and last starts`.
4. Compute frame-time percentiles by nearest rank over all frames overlapping the window. For GPU busy means and the share displayed longer than 20 ms, use rows starting in the window. At 75 Hz, 20 ms is about 1.5 refresh periods. Use total counts and individual event durations to inspect stalls, since short-window percentiles can hide them.
5. Match rows on station and view after checking identical camera transforms. Compute percentage gain and frame-time savings within each pair before taking the median. Report separate medians for each build. The difference between build medians can differ from the median paired change.
6. For the geometric check, project active foliage origins into the camera's horizontal field of view at 16:9 with zero roll. Keep points in front of the camera whose lateral offset is below the forward distance times the tangent of half the horizontal field of view. The vertical limit is 9/16 of that lateral limit. Apply the radius to 3D distance, then count qualifying origins and distinct groups. Repeat with the MAX category end distances.

The tables support rechecking the calculations from per-view measurements. Exact reconstruction of the original scenes or raw frame streams requires separate local capture data. Repeated timing in motion and a comparable stock baseline remain open.
