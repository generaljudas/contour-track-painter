# Keeping the car in view

29 December 2026 · [Source preview](../status.md#recording-tools-in-source) · [Reproduce the comparison](#reproduce-the-comparison)

**The automatic camera planner can now move a tripod when the finished scenery would hide the car.** On the timed section of two 8.42 km paintings, the forest went from 236 likely centre obstructions to two and the desert went from 549 to zero. These are sampled lines of sight in local builds. Check the actual replay in offline Free Practice before relying on a shot for a film.

## Review a shot

Open the build folder for the exact painting you plan to film. The [automation guide](../../app/AUTOMATION.md#automatic-replay-review-in-the-source-preview) describes how to find it. In `audit.json` look under `replay_cameras.coverage`.

1. Start with `after.timed`. The `centre` count estimates how often scenery crosses the target at 80 cm above the road. `majority` means at least three of five points were blocked. `all` counts five of five. `probes` counts individual obstructed rays. `longest_centre` is a run of consecutive centre samples in one camera. One large obstruction can generate many samples.
2. For the full start and finish, check `approach` and `runoff` separately. `route` includes both. Each view includes 30 cm of overlap on either side of its cut, so adjacent cameras can both report a problem in the same section. These are positions on the spline and do not represent video frames.
3. Count shots from one in the order shown. Look for `review_m`. These ranges flag the centre or a majority hit. A single point has the same start and end. The report keeps the eight longest ranges per shot in travel order and counts all of them in `events`. Distances start at the beginning of the physical course. The two `timing_m` values mark the competitive section on that same spline.
4. Inspect both sides of each flagged cut, then the inside and outside of the bend. `keys_m` and `lens_mm` give the five recorded zoom keys. An old build may have no report. A report marked `retained` has the earlier cameras and no new measurements. A changed event or camber can require a new full build.

The top-level `possible_scenery_obstructions` uses a conservative horizontal footprint. It can count a clear view under a tree. The new measurements test the actual branches and leaves available to the local preview. Terrain crossings are tracked separately in `terrain_obstructions`. A zero in one check does not clear the other two.

## How fitting works

[Plan the shots](../../app/replay_cameras.py) and fit the spectators, tape and officials first. Recheck the cooked centre spline, terrain, rails, people, runners and their escape paths. Wait until roots have settled onto the final surface before [reading the scenery](../../app/replay_scenery.py). Include generated course fixtures, outer planting, buildings, line supports and conductor triangles. Keep every placement.

The [mesh test](../../app/replay_mesh.py) follows the precomputed bounds of each placed instance. A copy uses its own translation, rotation and scale. Each mesh shares a tree of smaller boxes down to individual triangles. Check both sides and use the local preview’s opacity threshold of 90/255 where a texture supplies alpha. A missing model uses a solid local box and a missing section texture uses solid triangles. The report counts these fallbacks among the models and sections tested.

The [fitting pass](../../app/replay_coverage.py) follows the cooked track, sampling the camera target, two sides 70 cm away, a roof point 48 cm higher and a lower point 38 cm below. Try height, position, the other bank and small adjustments close to the best tripod. Sparse tests can reject candidates. Acceptance always uses the full sample set and guards against increases in centre hits, total rays, majority hits, complete losses and longest centre loss. At a troublesome cut, try moving the boundary by up to 20 m. Check both views again. Keep changes out of the 80 m either side of the timing gates and retain existing limits on shot length and clearance.

The writer [reads the camera components back](../../app/replay_native.py) and checks positions, focus, cuts and the five lens values per shot. This change applies to full automatic layouts, including roads without spectators. Short painting windows, authored showcase layouts and their adaptations, pinned trials and banked refreshes keep their dedicated paths.

## What changed on North Wales Ridge

The two [frozen paintings from the planning benchmark](camera-planning.md) use ACR build 26756580 and the same survey. Each pair has identical world files and unchanged artwork and event dressing. The painting’s Forward cell is the only changed package. Its replay components account for the changed exports. The original 125 cameras and 502 dressing cells remain.

| Timed section | Forest before | Forest after | Desert before | Desert after |
|---|---:|---:|---:|---:|
| Centre samples including cut overlaps | 33,020 | 33,020 | 32,995 | 32,993 |
| Blocked centres | 236 | 2 | 549 | 0 |
| At least three points hidden | 172 | 0 | 500 | 0 |
| All five hidden | 36 | 0 | 133 | 0 |
| Longest centre loss in samples | 25 | 1 | 49 | 0 |

The 67-camera forest plan moved 12 tripods and lifted eight others. Shot 40 retains two isolated centre warnings at 5,042.64 m and 5,043.64 m. The start structure still covers a sample at 0 m, before the car starts rolling. The 58-camera desert plan moved 17 tripods and lifted 15 others. Two cuts moved later, by 16 m and 13 m. Both paintings kept the timing lines. Final camera checks found no terrain crossings. Horizontal footprint warnings fell from 185 to 168 in the forest and from 41 to 15 in the desert.

The coverage step took 17.44 s in the forest and 13.94 s in the desert on this workstation with other offline checks running. These figures measure extra work during authoring. Rendering speed needs a separate playback test. A separate build with 1,704 painted objects and no spectators checked 56 views, all 19 course fixtures and the six archive files.

## A second test away from the centre line

The [comparison tool](visibility_probe.py) reads both sets of camera positions and lens keys directly from the packaged components. At the midpoints **between** the fitted samples it looks at the road centre and two lines 55 cm either side. It tests four points at 58 cm high, four at 1 m and a roof point at 1.32 m. The corners are 1.5 m forward and back and 60 cm to either side of each line. A single camera owns each position here, with no double count at cuts.

| Timed run across three lines | Forest before | Forest after | Desert before | Desert after |
|---|---:|---:|---:|---:|
| Car positions | 98,583 | 98,583 | 98,583 | 98,583 |
| Rays obstructed out of 887,247 | 6,613 | 1,181 | 16,954 | 992 |
| Five or more of nine blocked | 361 | 10 | 1,446 | 5 |
| All nine blocked | 43 | 0 | 215 | 0 |

The last small adjustments helped the centre of the frame more than its edges. In the desert they raised the second test’s obstructed ray count from 967 to 992 and kept the five majority hits. In the forest they reduced those counts from 1,331 to 1,181 and 19 to 10. The comparison changes target points and driving lines but shares the mesh intersection code. It tests two paintings on one road. A separate [synthetic test](../../app/test_replay_visibility.py) compares the accelerated intersections with fully expanded triangles.

The scene check included 561,188 forest instances and five line sections, and 408,934 desert instances and six line sections. Neither comparison needed fallback boxes or opaque material substitutions. Engine materials, wind, distance-dependent geometry, tracking delays, exposure, car dimensions and the actual driving line can all change the result. People and tape use separate clearance checks. Verify the real replay, including views with no warnings.

## Find a landmark shot

The [source viewer](../getting-started.md#review-replay-cameras-in-the-source-preview) checks the build against its saved workflow, reads the Forward camera components and samples its centre spline every half metre. It retrieves scenery around each tripod from the archived cells. It never needs to import current unsaved strokes. The reference car uses a constant preview speed, with a choice of centre or 55 cm to either side. Its wheel positions use the matching survey. Compare the five zoom keys, sight lines and transitions with the actual driving replay.

The [landmark finder](../../app/replay_sites.py) associates placements with generated sites by ID. A support, cabin or patch compares against many camera directions as the lens follows the car. A point directly behind the camera, a single blade of grass or a fleeting view at the frame edge is a poor cue. The quick projection favours a cluster to one side of the car and away from the cut. **Check sight lines** also tests the current survey and archived scenery along rays from the tripod. It can move a cue, drop it entirely or keep another view of the same site.

| North Wales Ridge test | Shots | Shots with a projected landmark | Shots after sight lines |
| --- | ---: | ---: | ---: |
| Forest, power lines | 67 | 8 | 3 |
| Desert, power lines | 58 | 7 | 2 |
| Desert, fields and farm sites | 57 | 20 | 7 |

The desert mix had 22 suggestions across its 20 shots. The second pass removed both solar-panel suggestions and kept a view of a farm shed at 409.61 m. The first forest result showed the car cresting beside a power line at 1,533.96 m. Both were inspected in the editor monitor. These are examples of shortlisting, with no claim about accuracy across other roads. Single-point checks can miss part of a building. Other site props, the crowd and the car can hide the target. The pass excludes the target site meshes to avoid rejecting a building behind its own wall.

Offline checks read 372 cameras across six local archives, including earlier cameras and a build without spectators. The tests followed every cut, checked the five stored focal lengths, decoded the shot packets and validated instance transforms and wire indices. On this machine the first camera-list query on the two power builds took about 1.2–1.7 s. The median subsequent scenery packet took 10–16 ms to prepare after scene loading. This excludes transfer, decoding of textures and drawing. It does not measure frame rate in the editor or the game.

## Reproduce the comparison

Use the [development environment](../development.md) with read access to the matching game installation. Start with the same full dressed painting and matching event settings. Compare [the earlier camera writer](https://github.com/generaljudas/contour-track-painter/commit/1548af731a7712ad9dcd6c852e8d398e7038d3c5) with this revision. Supply the two local build folders, each with `audit.json` and the six generated files, before menu registration.

```powershell
python -B docs/stage-performance/visibility_probe.py '<earlier build>' '<updated build>'
```

The probe checks the file and package inventories, compares the scenery and all exports outside the replay components, checks the second report against the stored track, and prints aggregate results. It requires the same camera count in both builds. It never opens the game or installs the stage.
