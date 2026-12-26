# Welsh Forest iteration log

Local experiment on the public Contour source. See the [engineering index](engineering.md), [performance study](stage-performance/README.md) and [review procedure](../build/StageInspection/README.md).

## Method

Use the bundled Hafren Ridge survey for repeatable runs on bends, crests and cut banks. The 5.36 km Welsh Government LiDAR and OpenStreetMap starter includes approach and runout. This is an original route, with no claim to the exact competitive itinerary. Preserve the original road geometry, physical surface, timing and replay logic. Reuse the user's installed game meshes through normal package references.

The survey ends around 16 m from the centreline. Generate an editable foreground and a non-colliding visual continuation. Use the same world-space stand and age fields on both sides of the join, thinner stands with distance and a broken transition to open hilltops. Ground checks use the actual triangle grade. Leave exposed soil where steep cuts would make plants float. Preserve hand painting. Keep the fresh-stage sun and sky isolation and stage-local soil controls. The final forest gravel treatment varies shoulder width and lateral wear on the Hafren South layered gravel material. It uses the matching Welsh roadside and terrain shader families with three original stage-local control maps. Surface rendering is separate from the cached collision mesh.

Keep the stock woody draw ranges. The previous bush pop-in failure rules out judging these changes from stationary frame times alone. Use the dense native encoder with its corrected hierarchy and a maximum of 224 slots per component. Preserve the legacy presets and individual edits. Keep the active scratch build on SSD, logs and review gallery separate, and all other installs intact.

## Trials

1. Baseline generated 199,250 editable placements in 16.4 seconds. The first build rejected an obstructed finish gate at 5,238 m. Small branches were treated as obstacles. Reserve clear space at both gates, the advance board and the stop control.
2. Revised fill generated 198,229 placements in 16.3 seconds. The offline planner fitted 20 course fixtures. Synthetic tests covered the hill boundary, deterministic/manual spacing, slopes, legacy presets, soil and fade logic. The first live launch found a stale third-party menu. Refresh through Quick Drive after a new installation when MenuStatus reports Needed. All 19 dry-noon replay samples then reported nearby instances. First-pass Elatia gravel and the pale banks looked too dry.
3. The second build seated 93,394 patches from 1,498,496 root samples, including 2,518 resized at creases. It grouped 33,442 background trees into 989 cells instead of 2,787. The measured route retained its 198,229 placements. The package shrank from 1,039,978,892 to 804,043,028 bytes. Swapping texture families on the Greek parent darkened the banks but left the wrong road. Four elevated views at 3,070 m showed open hilltops beyond the plantations.
4. Switch the complete shader family to Hafren South. Supply new local masks in place of native tile inputs and keep fresh sun/sky settings. Limit the draw distance of small stones, debris and low vegetation only. The writer verifies the serialized detail ranges on game build 26756580. Older forest overlays require a fresh build before incremental reuse.

The review targets visual continuity, correct materials and evidence of streaming. A road at rest does not test driving hitches or motion-dependent pop-in. For future iterations, stage dressing and camera planning consumed 115–136 seconds of the first two successful cooks. During composition studies on disposable test drafts leave optional crowd dressing out, then restore it and inspect before delivery.

## First preview on Hafren Ridge

The branch preview regenerated exactly 198,229 saved placements through the paged editor API. The final build took 231 seconds during another review, including 146 seconds on dressing and cameras. The cooked stage had 33,442 additional trees, 5,388 joined survey edges, zero open edges and 803,811,546 bytes in the build audit. Reading the installed Forward section confirmed the Hafren South lane material, two local shoulder bindings and shared local soil. The local shoulder and soil exports match their Welsh material templates and each binds three local control maps. The fresh build isolated the sky and disabled precomputed sun lighting. Only clear noon was checked live.

The installed 5.198 km timed stage produced 26 replay images with a nearby instance signal, including 19 matching first-pass cameras, three around the left-side drop near timed kilometre 2.1 and four elevated directions. Some banks and distant hilltops remain bare. The measured lane width stays at 4.2 m. The survey includes a steep left edge near survey station 2,141 m. Inspect this section when driving. The visual recipe does not flatten the driving surface.

| Offline starting grid | Mean presentation rate | 95th percentile interval |
| --- | ---: | ---: |
| Stock Hafren South, Afon Bidno to Severn | 25.76 FPS | 62.79 ms |
| Hafren Ridge, Welsh Forest | 25.73 FPS | 65.36 ms |

These are separate stationary cockpit samples lasting approximately 11.74 seconds each, with the same Škoda, dry noon, 1920 × 1080 and VSync. PresentMon recorded the primary swap chain with GPU and display tracking off after the desktop dropped to 1024 × 768 during earlier trials. Two clipped stock attempts were discarded. Both accepted samples have irregular pacing. The first replay run recorded 43.31 FPS across stationary views before this display change. Do not treat the earlier run as a comparable benchmark. There has been no timed driving comparison or moving pop-in sign-off.

For engineering verification, run the [forest tests](../app/test_forest_fill.py), [autofill UI tests](../app/test_greece_fill_ui.mjs) and [Stage Review tests](../build/StageInspection/test_inspection.py) together with the existing cook, contact, horizon and incremental tests. The public build remains separate.

## Second series — official stage comparisons

Reference captures cover 21 views of the original Hafren South and 26 of Hafren North on build 26756580. Use the full forward spline, offline practice and the Stage Review road, gravel and wide lenses. Compare dry noon scenes at the same camera height and field of view. The stock spline includes the run-up. Contour reports distances after the start line. Camera numbers alone do not identify the same part of a road. Keep sunlight direction and terrain differences in mind.

**C to D.** The first survey showed grey banks, disconnected tufts, weak tyre wear and less depth under mature trees. An inspection of Welsh stock material bindings, mask fallback colours and vertex ranges showed why a change of material alone left a gap. The previous recipe still supplied Greek mask channels and a constant dry road colour. Switch to a paired first-mask alpha and second-mask red with independent procedural variation. Keep both shader families on one set of local control maps and retain the isolated sky. Try a narrower lateral trajectory and a range of wear values along the route. Reuse all 198,229 editable placements and omit optional dressing on comparison drafts. The official material produced grooves, but high values gave excessive black ruts and longitudinal streaks reached the banks. Reject that calibration. Across 15 stationary matched poses, median window FPS measured 26.13 on C and 26.12 on D. The near-identical cadence limits performance conclusions.

**E.** Drive wear from heading change along the road and smooth patches of more or less wear. Fade the tyre mask before the edge of the driving lane. Shorten the shoulder, add an understory on the whole measured bank and graduate from short cropped grass to taller stems away from the wheel line. Test a denser mature canopy and a longer transition into distant stands. Generate the 288,598 editable placements in 20.7 seconds on the reference machine. The build added 54,221 outer trees. Across 15 matched views, median FPS was 26.15. Median per-window p95 was 65.03 ms, compared with 63.85 ms on C. Grey banks gave way to covered slopes, but the tyre tracks were too prominent at several stations. Grass and the pale patches of ribwort stood out against the darker forest floor.

**F.** Limit the strength of the wheel marks and let the worn stretches run longer. Test native Welsh grass colours without the brighter grass substitutions used on other stages. Extend young spruce stands past the survey edge. This trial generated 288,727 editable placements and 59,575 outer trees. Reject this one. The mesh default turned nearly black across large sections in the game. File checks alone would have missed it.

**G.** Reuse the placement list and change the grass material by road section on the disposable comparison build. Inspect a sunny curve and a shaded curve for each candidate where possible. WildGrass03 looked grey, Elatia01 was nearly black, and ServicePark02 looked cold in the shade. The earlier WildGrass02 looked rusty. Choose ServicePark01 for the olive and straw tones at 1,280 m and 3,710 m. Keep the existing ribwort substitution. Use the same material selection in the Driver view and stage writer. No distance-based material switching belongs in the preset. Median FPS across the same 15 stationary views was 26.09 and median per-window p95 was 64.65 ms.

**Full comparison build.** Narrow the dark grooves, reduce the maximum wear alpha and give the loose shoulder more space. Move the near grass back about 15 cm. Let the stand field open up in patches, with the same breaks continuing into the distant tree band. Preserve isolated lighting instead of sampling shade baked for a different road. Use one undo step for the generated foreground, the background and the default shoulder width. Keep custom widths. Restore stage dressing and replay cameras for the finished build. The 5.198 km timed test route generated 289,398 editable placements in 21 seconds. The foreground includes 33,857 stone clusters and 8,648 pieces of deadwood. The slope check reported 988 steep candidates.

The full comparison took 223 seconds, including 119 seconds on course dressing and replay planning. Readback found 53,685 outer trees in 1,455 cells and all 5,388 survey edges joined. The build contained 938,789,369 bytes. The grade fitting step reseated 176,022 patches and resized 4,343. All 26 cameras found nearby instances. The 15 common short windows gave 26.10 FPS and a 63.68 ms p95, using medians across windows.

**Understory revision.** The 615 m, 3,070 m and finish views showed a smooth green strip at the edge of open stands. Sparse saplings alone left a visible break. Keep the same foreground, but carry the wet patches and scrub clusters across the surveyed boundary. Use willows within 62 m and low grass within 35 m of the road centre. Fade both with distance. Reject points inside the original survey and on steep slopes. Preserve the open canopy. The outer placement count now includes ground cover as well as trees. The first full comparison left too little evidence of use on bends. Retain the lateral texture mapping and increase wear selectively on tight corners. Keep the dense woodland, grass and soil changes specific to the forest preset.

## Installed understory revision

The reference run used the same saved foreground as the preceding full comparison. The build reused the ground cache and took 245.48 seconds, with 114.47 seconds spent on dressing and cameras. It generated 80,654 visual placements in 1,667 outer cells, including 53,685 trees, 13,347 grass patches and 13,622 willows. The terrain fitter omitted 115 exterior candidates on steep slopes. The finished surface check examined 2,907,056 roots on 248,020 patches. It reseated 179,677 and resized 4,449. The audit recorded 971,873,457 bytes. Readback verified the saved road geometry, all 5,388 survey edges, the Hafren South gravel, local shoulder and soil maps, isolated sky and disabled precomputed sunlight. The saved foreground exactly matched all pages of the packaged editor's autofill response. Both the hand-painted layer and the original driving surface remain independent of the outer fill.

All 26 dry-noon inspection views detected nearby instances. Compare the outside of the curve at 615 m, the open grass to the left at 3,070 m and the approach to the finish. The new cover breaks up the smooth band at the rim. In the matched 15 short stationary windows the median was 26.10 FPS and the median per-window 95th percentile interval was 63.94 ms. The comparison build C measured 26.13 FPS and 63.85 ms under the same display conditions.

Hafren Ridge still has lighter shade beneath the spruce stands, more pink and green in the grass, and less deeply cut grooves on some corners. The far hills can appear smooth from overhead. Leave the surveyed drop near 2.1 km intact. Automatic replay planning reported no terrain obstructions but flagged possible vegetation in sightlines. The inspection poses and scripted camera traversals are independent of those production replay cuts. No wet-weather, night or timed driving sign-off.

### Moving replay comparison

Three offline traversals per stage used the Stage Review road camera and a moving streaming source at 20 m/s over 320 m. Each followed the local centreline with the same field of view, clear noon, zero wetness, 1920 × 1080 and VSync. PresentMon measured the primary swap chain. The first stock run overlapped the end of a build verification. Exclude both first passes and trim 120 ms from the start and end of each timing window.

| Stage | Start marks in metres | Intervals | Seconds | FPS | 95th percentile | Longest interval |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Stock Hafren South | 2,450 and 3,020 | 810 | 31.448 | 25.76 | 65.36 ms | 66.99 ms |
| Hafren Ridge | 1,820 and 3,520 | 810 | 31.459 | 25.75 | 65.14 ms | 66.90 ms |

The routes and scenery differ. The averages are nearly identical under these conditions, and the uneven pacing in both samples limits conclusions about capacity. This measures moving replay presentation. It cannot establish full-stage driving performance, absence of visible pop-in or behavior on other hardware.

Offline checks passed for 37 editor suites, 89 driver tests, the setup screen checks and 272 build and application tests. All nine Stage Review tests passed with the optional Lua 5.4 fixture available. The documentation check verified 49 Markdown files offline. The separate preview contains 2,004 files covered by the package manifest and has no automatic updater.
