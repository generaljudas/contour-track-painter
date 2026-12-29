# Fields, farmyards and forest landmarks

Source preview · 29 December 2026

[Use it in the editor](getting-started.md#landmarks-in-the-source-preview) · [Automate a review](../app/AUTOMATION.md#optional-survey-landmarks-in-the-source-preview) · [Stock comparisons and measurements](stage-performance/landscape/README.md)

## What the planner knows

A clearing with a soft edge can work on a narrow bend. A residential compound needs a much deeper shelf. Contour can measure road width, bank shape, grade, the outer edge of known ground, the size of native meshes and the position of painted objects. A ground survey alone cannot identify the former use of the land. The planner proposes plausible scenery and leaves the decision with the author.

The default keeps the ordinary fill. Switching on landmarks adds one pass over a fresh fill on a full route. This pass never grades the terrain, changes the road or copies a stock layout. It uses available meshes from the local game. Empty sites and missing families are valid outcomes.

| Feature | Where it fits | How it meets the surrounding plants |
| --- | --- | --- |
| Field or glade | A connected open shelf or smaller opening on either bank | Wide grass on sufficiently deep ground, narrow grass on thinner shelves and a broken edge of mixed growth |
| Hay field | More room and less slope than a small glade | Scattered bales, at least 20 m apart, with low cover around their footprints |
| Farm or cabin | A stable foundation with a gentle line towards the road | A gap in the brush, sometimes a second store or a freestanding pole |
| Solar row | A level desert shelf supporting at least three aligned modules | A 5.025–5.08 m pitch, an open foreground and room around the full row |
| Timber landing | Woodland with a locally smooth support plane | Parallel logs with their actual end pivots, variable spacing and occasional stumps |
| House | A broad, gentle shelf | A rare building with clear ground and a break in the undergrowth |
| Power line (opt in) | Two to five poles following the bank or crossing to the other side | A narrow clearance through tree crowns with low cover retained under the wires |

A freestanding lamp remains a static prop. The **Power lines (preview)** option adds actual spans between compatible poles. These are scenery. They have no lighting, electrical behaviour or intended collision. The [stock wire study](stage-performance/landscape/networks.md) explains how the sockets and connections were identified. [Compare the generated lines](stage-performance/landscape/networks.md#testing-generated-lines) for the measured limits.

## How to inspect a result

1. Generate the vegetation once. Choose an ecosystem, seed and optional families. Each shuffle evaluates the original planting so failed trials leave no accumulating holes. Pin a promising site to preserve its pieces, angles and IDs through later shuffles.
2. In Plan, use the arrows to compare sites. In Driver view, check the road-facing edge, whether the object reads against the skyline and how the opening ends as you pass it. Use **Select group** to adjust the surviving pieces together. Check that manual changes still leave the road clear.
3. Check the same section in ACR before accepting a stage. Review the approach and departure, ground contact under every corner, spectator and tape clearance, material appearance, shadows, collision, replay cuts and any pop-in. Compare frame times on the same route with matching camera, weather and settings. Archive readback cannot verify these.

## Follow a power line

1. In **Ecosystem**, choose **Occasional landmarks** or **Varied landmarks**, expand **Choose features** and turn on **Power lines (preview)**. Leave other options enabled for a mixture. For a line study, clear all five other boxes. The default, including previous seed-only requests, still excludes power lines.
2. The proposal shows the number of poles and the wires per span. **Road** gives the lowest vertical gap over the driving surface. **Verge** appears when only the wider road margin is involved. A blank gap means the line stays farther from the road. A successful proposal can have zero lines.
3. Choose **Apply and visit**. Purple lines on the map link consecutive poles. In **Driver view**, look up at the attachments, then check both approaches. **Select group** moves the surviving poles. Deleting a middle pole cuts both adjacent spans. A lone survivor stands alone. A duplicate with a new placement ID does not acquire connections. Undo restores the group.
4. A move can take a support outside the original opening, over a return bend or too close to the road. Inspect **Check power line** in the preview status and adjust the support or remove the site. Moving a group does not replant or clear the new area. **Save** manually. Use a matching editor and builder. Older versions may display only the poles.

The planner limits the number of runs to one per 3 km rounded up in a mix, or one per 1.45 km rounded up with only this family selected. These are ceilings. For new placements, each post must fit the measured bank outside the road, verge, timing and hand-paint reserves. Only compatible sockets connect. The planner rejects sharp bends, unsuitable heights and steep or unsupported ground. It protects hand placements while planning and keeps low ground cover. Recheck the scenery after hand edits.

The [clearance checker](../app/power_clearance.py) clips each straight wire section to the underlying terrain triangles **and** the driving mesh. It tests both endpoints of every clipped interval, covers seams and rejects holes. The smallest vertical difference minus tube radius must reach 5 m above surveyed ground and 6.35 m over the wider road corridor. These are planning choices for the visual preview. They are not engineering standards, a vehicle envelope or a guarantee about an installed stage. The check cannot see later decoration or an altered road surface.

## Placement and editing rules

- [Candidate survey](../app/landmark_sites.py) derives a repeatable key from the relative centreline, width and seed. Across both banks it samples eight offset bands out to 72 m. It excludes the timing areas and checks the entire road, including nearby returns. The road index uses segments at most 1 m long, buffered by half a metre and the maximum half-width. Rim clearance includes a margin for the spacing of edge samples.
- [Layout](../app/landmark_layout.py) uses connected components, depth within the opening and perturbed boundaries. A field needs at least 64 m², 3.3 m of width and 13 m of length. Hay needs at least 180 m². Wide patches get an additional 4 × 4 support check. Slope and clearance can shrink the usable area. The area estimate describes the opening, not the surface area of grass blades.
- [Rigid footprints](../app/landmark_assets.py) use measured local corners and the actual pivot and angle. A support grid samples the interior and edges at intervals up to 1.2 m. Building types have different tolerances. Generated timber and bales follow the local support plane in preview and export. Ordinary manual placements retain their normal pose.
- [Site selection](../app/landmarks.py) uses a weighted mix and independent per-site variation. Occasional, Varied and Fields aim for one group per 1,180, 545 and 790 m respectively, with minimum station gaps of 410, 205 and 310 m. Capacity is capped at 48 sites. Reusing a building mesh requires at least 1,800 m along the route and 400 m straight-line separation. Houses and solar rows have additional caps.
- Hand-placed items reserve space including their scale and off-centre pivots. Only fresh Autofill vegetation is thinned. Camera and spectator planners see discs covering rigid props. Background vegetation is filtered at the survey edge and a changed rigid group forces a full scenery repaint. Moving a group later does not grow new plants in its old clearing.
- [The worker](../app/greece_fill_jobs.py) keeps the original planting and current proposals only for the job lifetime. [The editor](../app/ui/landmarks_ui.js) can pin proposed groups, page the accepted result once and rebuild visits from saved placement IDs after reopening a draft. The painting schema stays the same. A new fill replaces the previous generated groups. Use a matching editor to preserve preview and export behaviour.

## Compare layouts before planting

The [survey tool](../build/LandmarkStudy.py) lets creators and scripts compare seeds on an empty full route without repeating Autofill. Use a local checkout and a prepared game catalog for the first command. The second command works offline with Contour's Python dependencies and the files supplied.

```powershell
python -I -B build/LandmarkStudy.py measure footprints.json
python -I -B build/LandmarkStudy.py compare road.json footprints.json layouts.json --style forest --mode varied --seed 1 2 3 4
```

- Use the road JSON from a full authoring survey. Choose `forest`, `desert`, `imperial` or preview `pavement`. Pass `--verge` to match a custom road extension and `--families` to limit the mix. Each comparison accepts 1–256 distinct seeds and writes a new file. Existing output is protected.
- For connected lines, add `--power` to `measure` and include `power` in `--families` on `compare`. Previously measured profiles still work with their original features.
- The footprint file records the local build, mesh names and minimum and maximum corners in metres. With `--power` it also records named pole attachment points. It holds no geometry buffers or donor positions. Keep it local and remeasure after changing builds. The road and proposal files contain locations. Treat them as private work in progress.
- Each proposal includes the supplied settings, survey and profile fingerprints, available sites, estimated area, slope, side, models and a digest of the ordered site placements. That digest includes IDs, meshes, coordinates, yaw, scale and radius. The probe does not run the underlying vegetation pass or predict how many plants will be cleared.
- To use a proposal, match the survey, ecosystem, road extension and installed build. Pass its `settings` as `landmarks` to [the normal worker](../app/AUTOMATION.md#optional-survey-landmarks-in-the-source-preview). On an empty route, compare `summary.landmarks.placement_digest` with the proposal before accepting any pages. A different profile, code change, manual items or pinned sites may change the result. Stop for review on mismatch. Saving remains explicit.

Python tools can reuse `landmark_probe.Study(road, profile, style, verge=...)` with the app and embedded engine tools on their import path. Call `proposal(settings)` for each variation. The [numeric planner](../app/landmark_probe.py) shares immutable survey indices and never falls back to game reads for missing assets. [Tests](../app/test_landmark_probe.py) cover profile isolation across threads, broken inputs and parity with a clean fill in all four styles.

In a 29 December check, one profile covered 26 available meshes. With the game path disabled, four North Wales Ridge layouts took 8.95 seconds for forest and 9.84 for desert on the test workstation, including interpreter startup. The seed 1 placement digests matched the 431 and 432 landmark placements in the complete forest and desert builds below. These are offline planning times.

## Evidence and reproduction

The checks below used build 26756580 with a prepared decoder and a separate temporary authoring profile. Set `CONTOUR_GAME_ROOT` as in [developer setup](development.md). These checks read the local game and do not install or launch anything. Each output line is an aggregate JSON result. The geometry fingerprint excludes generated IDs.

```powershell
python -B build/VerifyLandmarks.py --starter north-wales-run north-wales-ridge hafren-ridge hafren-long --mode varied quiet fields --seed 1 --encode
python -B build/VerifyLandmarks.py --starter shelf --by-family --mode quiet --seed 6 --encode
python -B build/VerifyLandmarks.py --starter hafren-ridge shelf --seed 0 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 1
```

**Four narrow surveys.** With seed 1 the 24 style and density combinations produced 302 sites. All 9,442 proposed placements fitted and encoded in 628 native groups. A broad building was never forced onto a narrow bank.

| Setting | Desert | Forest |
| --- | --- | --- |
| Occasional | 24 fields, 8 yards, 1 solar row | 19 glades, 11 timber, 2 cabins, 1 hay field |
| Varied | 60 fields, 9 yards, 1 solar row | 44 glades, 22 timber, 3 cabins, 1 hay field |
| Fields only | 48 fields | 48 glades |

**More room.** A synthetic 1.7 km shelf with 85 m on each side and a 0.6% crossfall supported all ten style and family combinations when tested separately. The 17 proposals fitted 5,088 placements in 102 native groups. This establishes a controlled case for houses and large fields. It does not predict their frequency on real surveys.

**Variation.** Sixteen seeds on Hafren Ridge and on the broad shelf in each style produced 64 different geometry fingerprints. A repeat of seed 1 reproduced the exact result in all four cases. This checks deterministic variation on a small sample. Assess visual repetition separately, especially when the same small set of meshes fits most banks.

**Full offline builds.** With Varied and seed 1, North Wales Ridge yielded the following. Each package passed binary checks, archive readback and an independent six-file inventory audit. Both retained the frozen painting unchanged with zero omissions.

| Ecosystem | Painted placements | Painted groups | Cameras | Package bytes |
| --- | ---: | ---: | ---: | ---: |
| Desert | 406,063 | 9,713 | 57 | 1,706,226,144 |
| Forest | 440,914 | 2,601 | 67 | 1,062,460,917 |

The forest build used the same verified road cache. The two styles use different packing, background and lighting rules. The counts are unsuitable for drawing an FPS conclusion. See the [performance protocol](stage-performance/README.md#6-the-test-that-can-decide-the-performance-question) for a controlled comparison.
