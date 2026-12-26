# Legacy Ajo and Switzerland performance experiments

For current Contour stage performance work, use the [original ACR comparison and benchmark plan](https://github.com/generaljudas/contour-track-painter/blob/main/docs/stage-performance/README.md). It covers the instancing hierarchy, package density, terrain and measured replay results.

This is a record of driving observations and native packaging experiments on the prepared legacy routes. For current starter-track and imported LiDAR evidence, see the tester preview notes under `docs/preview-0.2.md` in the repository or package.

## Accepted Ajo baseline, driver feedback on 91_P

The driver reports amazing performance and considers the performance problem solved after installing 91_P under plan 412da81fe2edc2ed. This is positive qualitative driving evidence for the complete scenery conversion, without an instrumented frame-time capture. Preserve 91_P as the accepted baseline for subsequent changes.

Obsolete local Ajo build and rollback directories have been removed at the driver's request. The installed 91_P trio, its full local build/audit/receipt, current saved painting and named drafts are retained. Older numbered underlying game packages remain dependencies of the current stage and authoring pipeline, so they are not obsolete standalone versions to delete individually.

## Ajo 90_P feedback and active baseline investigation

The subsequent full baseline conversion was installed as 91_P, plan 412da81fe2edc2ed, after the driver clicked Install in Contour. The receipt and installed filenames were verified. It contains 90,102 unique native instances (74,298 painted and all 15,804 originals), with zero matched baseline geometry remaining across 59 checked sections. The default legacy Ajo build policy performs this conversion and rejects unsupported foliage fallback. The full spatial registry and retained host exceptions are recorded in `scenery_coverage`. The driver later reported the performance improvement recorded above. [Foliage packaging](FOLIAGE-PACKAGING.md)

After installing survey-boundary grouping plan 9f5ed08e401ee2a9, the driver still reports performance below stock ACR stages. No matched frame-time capture is available, so the grouping test has no demonstrated runtime gain.

The active 90_P world has a 640 m spatial loading range. The authoring baseline contains 15,804 objects: 8,879 Boxthorn02, 4,462 Boxthorn01, 1,556 Boxthorn03, 895 Starwort and 12 fence pieces. These are separate from the 74,298 painted additions optimized in 90_P.

Readback of three installed baseline scenery cells resolved all three to CreatorAjoGreenWall_58_P. Section 5 contains 856,778 triangles in 7 procedural sections (183,706,272 package bytes); section 20 contains 663,145 triangles in 9 sections (143,257,454 bytes); section 40 contains 666,454 triangles in 7 sections (143,529,416 bytes). The baseline exporter selects LOD0 when expanding source meshes into procedural geometry. These are serialized content counts, not visible triangles, actual GPU work or proof of the frame bottleneck. A spatial loading radius is not a draw distance.

Next investigate baseline scenery cost independently from the painting, preserving road/gameplay data and artistic placements. Native conversion requires compatible mesh/component settings and removal of the corresponding baked geometry to avoid duplicate rendering. Prioritize a representative matched test before a route-wide rewrite. Measure the same car, camera, weather, graphics settings and road segment. Also inspect per-asset shadow and distance settings, especially grass transplanted into a bush component. Do not interpret the small overlay size or group count as stage-wide optimization or promise stock-stage FPS.

## Ajo drive feedback — native field grass

The driver reports that Field grass placed around the edge renders black in installed Ajo plan `5b1d797140ad9a58` (`pakchunk99-ContourPaintAjo_84_P`). The same drive reports that Low boxthorn does not have the full, fluffy Greece appearance intended. The installed draft contains 56,864 Low boxthorns and 41,023 Field grass placements. This build uses the previously unvalidated native HISM mesh substitution for the grass; a successful package readback did not validate its material or appearance in ACR. Do not treat this grass path as visually approved. A FPS result was not reported.

Stock asset inspection shows `SM_FieldGrass_01` references `MI_FieldGrass01`, which imports the shared `MI_Grass` material and grass textures. A Greece Loutraki-specific generated instance also references a runtime virtual texture. Whether that or any other material, lighting, instancing, or environment dependency causes the black rendering is unknown; compare a matched baked/native sample in-game before asserting a cause. ACR was running at the time of this feedback; do not interrupt it or make game-folder changes without a reviewed exact plan.

Elatia reference data records imports of both `SM_Boxthorn02` (Green) and `SM_Boxthorn03` (Low) in sampled Greece Elatia cells. The imports do not prove which visible bush the driver means. The original pre-swap draft is retained as named draft `a303145a936f421c9db9eaef81807d0a`; compare source asset appearances before changing the current work. CTP's All installed catalog is heuristic, not a verified list of placeable in-game actors, and includes material/helper assets that may not paint or render correctly.

The driver reported 10 FPS or less with the old 80_P painting overlay. After installing 81_P, the driver reports tremendously better performance, roughly double or triple the frames despite doubling the painted vegetation. This is qualitative driving evidence for the native representation; no instrumented frame-time capture has been obtained. More performance is wanted. Preserve the full artistic layout.

## Measured local content

| Revision | Painted Low boxthorn | Overlay bytes | Representation |
| --- | ---: | ---: | --- |
| Previous 80_P | 4,101 | 8,166,753,839 | Repeated LOD0 procedural geometry |
| Installed 81_P | 8,748 | 75,058,614 | Original mesh references in native HISM cells |

The original 19m23s interaction included a one-time 51,890,211,140-byte migration of all existing mods to C:, source/destination checks, two compatibility fixes, installation and launch. It was not solely a cook. The new candidate's build and binary validation took 6.93 seconds, excluding process startup, install-plan checks and game loading. These are different workflows and are not a controlled speed benchmark.

The previous bush additions alone represent 19,840,638 source triangles. This content count is not a measurement of visible triangles, VRAM, GPU work or a diagnosed frame bottleneck. The old exporter copies each mesh into procedural sections; its plants do not retain individual native foliage culling or asset LOD selection. The inspected stock Elatia components use clustered native instances. Native rendering may reduce memory, batching and culling costs, but alpha overdraw, shadows, full-detail mesh cost and the remaining baked baseline still need measurement.

## Current candidate

Build folder: local/builds/elatia-98b676d737e4. Project content hash: 469b96b1c5f6a8616df6c4f5829bd8b4eaeabd378cfc7ad0d051aef775ab2288. Installed plan: b5fce5a051a1d896. Offline launch and the driver's improved-performance run are confirmed.

User approved the latest open painting, which matched this hash and count. The user-launched installer completed the managed swap and reached the correct offline service park. The 80_P trio is retained in its prior build folder for rollback. Current Contour includes the same managed installation path within its draft/build/install workflow; installation approval happens on the exact displayed plan inside the standalone app.

All 8,748 saved placements are retained exactly, grouped into 313 compact cells in 50 m world tiles. Source native components retain capacity 56 with unused slots scaled to zero. Cell and component bounds include transformed mesh corners. Every cluster node was checked against its instance range, matrices read back exactly, streaming references and grid membership were checked, and all packaged chunks and hard package dependencies were validated. Existing world export payloads remain identical except the spatial streaming grid. Road/gameplay cells are not written.

The template's live PCG owner was changed to a plain Actor with an explicit root and owned HISM. Its two source PCG components were detached from that live owner. Remaining inactive template exports exist. The driver confirms improved vegetation and frame rate on this Switzerland scene. This does not verify every individual placement, every streaming transition, or a controlled frame-time gain. A prior 15-bush Ajo test remains separately inconclusive.

Automatic builds now retain SM_Boxthorn03 as native instances. Other asset types, baseline removals and terrain-material edits use the established baked writer, then merge with the native layer. A mixed two-asset binary test passed; mixed-scene appearance still needs a drive. No silent whole-scene fallback occurs. The next optimization target is the remaining baked baseline vegetation, followed by measured shadow, pixel-overdraw and distant-detail costs. The explicit draft workflow is the current user priority before further rendering changes.

## Runtime acceptance

1. Close ACR normally. Apply the exact approved plan. The C: mod junction is already configured; no D: copy is required. The previous 80_P build remains available for rollback.
2. Load Switzerland Trail - Elatia Study offline, use the same car, camera, graphics, weather and resolution as the failed run. Check dense known locations and both newly painted sides. Verify plants at close range, then drive through cell boundaries in both directions. A higher FPS with missing foliage is a failed visibility test.
3. Record median and high-percentile frame times with a compatible existing capture tool if available. Record camera, route segment, cold/warm loading and observed stutter. The candidate has more painted bushes than the prior installed scene, so this initial comparison is not content-matched.
4. If visibility passes, profile remaining cost: baseline baked vegetation, actual streamed visibility, masked pixels, shadows and mesh detail. Preserve near-field silhouettes and cover; distant simplification and shadow distance need visual comparison before adoption. Investigate native templates for other asset types after this first path passes.
5. If loading, visibility, performance or collisions regress, restore the prior approved overlay and record failure separately. Never interpret package size alone as a runtime improvement.
