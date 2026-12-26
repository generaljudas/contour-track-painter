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

## Final local check

The branch preview regenerated exactly 198,229 saved placements through the paged editor API. The final build took 231 seconds during another review, including 146 seconds on dressing and cameras. The cooked stage had 33,442 additional trees, 5,388 joined survey edges, zero open edges and 803,811,546 bytes in the build audit. Reading the installed Forward section confirmed the Hafren South lane material, two local shoulder bindings and shared local soil. The local shoulder and soil exports match their Welsh material templates and each binds three local control maps. The fresh build isolated the sky and disabled precomputed sun lighting. Only clear noon was checked live.

The installed 5.198 km timed stage produced 26 replay images with a nearby instance signal, including 19 matching first-pass cameras, three around the left-side drop near timed kilometre 2.1 and four elevated directions. Some banks and distant hilltops remain bare. The measured lane width stays at 4.2 m. The survey includes a steep left edge near survey station 2,141 m. Inspect this section when driving. The visual recipe does not flatten the driving surface.

| Offline starting grid | Mean presentation rate | 95th percentile interval |
| --- | ---: | ---: |
| Stock Hafren South, Afon Bidno to Severn | 25.76 FPS | 62.79 ms |
| Hafren Ridge, Welsh Forest | 25.73 FPS | 65.36 ms |

These are separate stationary cockpit samples lasting approximately 11.74 seconds each, with the same Škoda, dry noon, 1920 × 1080 and VSync. PresentMon recorded the primary swap chain with GPU and display tracking off after the desktop dropped to 1024 × 768 during earlier trials. Two clipped stock attempts were discarded. Both accepted samples have irregular pacing. The first replay run recorded 43.31 FPS across stationary views before this display change. Do not treat the earlier run as a comparable benchmark. There has been no timed driving comparison or moving pop-in sign-off.

For engineering verification, run the [forest tests](../app/test_forest_fill.py), [autofill UI tests](../app/test_greece_fill_ui.mjs) and [Stage Review tests](../build/StageInspection/test_inspection.py) together with the existing cook, contact, horizon and incremental tests. The public build remains separate.
