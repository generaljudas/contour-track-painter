# Contour roadmap

[Release status](status.md) · [Engineering index](engineering.md) · [Personal Wizard roadmap](wizard-roadmap.md) · [Stage performance research](#stage-performance-research)

## Current scope

- [x] **Describe the drive and come back to it.** The [Wizard](getting-started.md#contour-wizard) remembers a separate brief for each saved road or draft and previews changes to a section or bend.
- [x] **Find a line in a large survey.** [Browse terrain](survey-review.md#explore-a-large-survey), search a valley, pick two endpoints or draw a guide. Check GPX gaps and review the road before creating a stage.

- [x] **Automatic terrain smoothing for Desert Gravel.** Full builds now [round isolated wall creases](desert-autofill.md#automatic-cliff-repair) on the visible soil beneath the rock overlay. Keep the correction local and protect the road, switchbacks and distant relief. Available in 0.3.29.

- [ ] Drive both walls on El Habal Half and check another steep survey for natural ridges, especially in low sunlight. Compare with the [matched camera method](desert-autofill.md#worked-example-from-el-habal-half).

- [ ] Drive the [automatic camera revision](stage-performance/camera-coverage.md) in offline Free Practice. Review the start gantry, both sides of changed cuts, roadside foliage, nearby passes, focus and shake. Check the same recording against each predicted obstruction.

The [camera planning benchmark](stage-performance/camera-planning.md) covers two offline rebuilds with identical output. Keep this timing comparison separate from experiments that change cut positions and lens settings.

The [editor workflow review](editor-workflows.md) compares the original layout with the adjustable panels, including small windows and saved personal layouts. Check real Windows display scaling, keyboard-only assistive workflows and a long editing session before release.

Use the [download and source comparison](status.md) for version-specific instructions. This roadmap tracks work and evidence. A checked item records the milestone described on that line. Release, setup on an independent PC, recovery, driver acceptance and measured performance each require their own evidence.

The editor supports three showcase choices, independent editable copies, a short practice area, Free Draw and [guided LiDAR import](survey-review.md). The [source preview](getting-started.md#choose-your-ecosystem) offers Forest Gravel, Forest Pavement and Desert Gravel for full routes. A tester accepted Castle Creek, Arizona, in an earlier packaged preview. [Driving checklist](beta.md#driving-acceptance) · [Contribution workflow](../CONTRIBUTING.md)

## Stage performance research

- [x] Apply the existing wall repair to Forest Gravel. Distinguish uphill cuts and descending verges when fitting plants and loose stones.
- [x] Build [Welsh hills and distant treelines](stage-performance/forest-hills.md) for Forest Gravel in source and compare the same saved painting against 0.3.29.
- [ ] Drive a long forest survey with open ridges. Check the transition from spruce to distant treelines in both directions, at rally speed and different foliage settings. Keep the replay measurements separate from driver acceptance.

The [29 December scenery study](stage-performance/landscape/README.md) measures open-field transitions, concentrations of structures, utilities, timber and Monte Carlo tree extent. Its constant-population grouping trials suggest testing both 80 and 128 m on a return bend. These are offline models. Use matched drive traces before changing defaults.

The [original ACR and Contour study](stage-performance/README.md) compares ten original worlds and six Contour builds. El Habal already matches Elatia’s near-road foliage density closely. Start with these [independent experiments](stage-performance/README.md#5-what-to-change-in-contour) before reducing planting.

- [x] Correct [56-slot instance ordering](stage-performance/hism/writer-check.md) with the same transforms. Check all node levels, deletion, camber and a temporary container offline.
- [x] Check [per-mesh cached bounds](stage-performance/hism/mesh-cache.md) against original PCG groups and paired archive readbacks, separately from instance order.
- [ ] Compare both corrections in motion using the same planting and camera, including fast direction changes, stationary holds and cold streaming.
- [ ] Measure ground-cover settings, hierarchy size, package grouping, distant proxies and terrain detail one at a time. Preserve the [rejected 4× result](stage-performance/timing/README.md) as a warning about nearby shrubs appearing abruptly.
- [ ] Check the [extended Forest Gravel visibility trial](welsh-forest.md#extended-forest-visibility) in motion. Compare the approach to exposed verges and distant tree lines, loading time, memory use and frame times.
- [ ] Capture matched stock and Contour drives with the [benchmark protocol](stage-performance/README.md#6-the-test-that-can-decide-the-performance-question). Record frame times, stalls and driver feedback separately.

## Earlier milestones and outstanding work

### First community preview

- [x] Prepare four 5–15 km LiDAR roads, with two over 10 km. Earlier versions offered them in **New Track**. Beta.7 retains the prepared catalog for automation and reopens existing paintings through **Drafts**. [Earlier prepared roads](starter-road-workflow.md)
- [x] Apply the Wales off-road ground treatment automatically when cooking new and existing LiDAR projects. The cook fits the surface treatment to the surveyed terrain and keeps the Elatia gravel driving surface.
- [ ] Drive all four starter routes end to end. Check contact, pace notes, timing, finish, reset, streaming and scenery. Pay particular attention to the short steep section in North Wales Forest Run. Use driving feedback to decide which routes graduate from candidates.
- [ ] Time the included Gold Hill Road sample on a fresh installation and reduce its donor-world cost. A local tester reported it looked good and loaded quickly; no timing was recorded.
- [ ] Complete imported-track driving validation: both blended asset types, timing/finish/reset, lighting, streaming and FPS. An unpainted Dyfi West route built through preview 14 now has positive driver feedback for quality and fun; the earlier blended example loaded but its marked ground was too steep to drive along. Detailed behavior and measured performance remain open.
- [ ] Reduce the fixed donor-world cost so a 20-yard painting test can be built and loaded as a genuinely small stage.
- [x] Vendor and pin the native reader/writer; read catalogs from the owner's game without development caches or a private reflection map.
- [x] Assemble a portable worker/runtime ZIP and guided setup, tested with isolated profiles and a relocated package.
- [x] Keep user workspaces separate from the app; add folder selection and minimum free-space checks.
- [ ] Validate prerequisites on an independent Windows PC; expand build-space estimates and update/recovery testing.
- [ ] Add visible progress and an unmistakable verified-install completion message naming the installed draft.
- [ ] Retain the simpler install screen, with technical file details expandable and exact-plan approval intact.
- [ ] Resolve the reported Ajo lighting/hue transition and verify visual road texture width in ACR.
- [ ] Measure editor/build/storage costs and repeatable in-game frame times; define release budgets from observations.
- [ ] Complete license/provenance review, contributor bootstrap, CI and release checksums/compatibility notes.
- [ ] Watch a fresh-machine tester import a scan, mark a route, paint, save, build, install, drive, restore and update using app controls alone.

## Small-group authoring

- [x] Add a versioned shared-project file with stable IDs and track/terrain/road/baseline hashes.
- [x] Export the common base and proposed painting without game assets or local paths.
- [x] Add source placements missing from the target and summarize matching or differing versions. Preserve target settings and keep the mismatch, stale-revision and duplicate-import checks.
- [x] Save pre-combine recovery drafts, recover interrupted transactions and record accepted contributors.
- [ ] Add section/layer assignments, richer contributor history and baseline migrations.
- [x] Test target/source blending of two distinct draft files in the packaged app with recovery checkpoints.
- [ ] Pilot repeated blends and the bulk review with community creators before considering live hosted editing. [Collaboration design](collaboration.md)

## Broader creation and community events

Expand environment presets, supported assets and performance controls through measured tests. Check the [Welsh Forest replay results](welsh-forest.md) against full drives, changing weather, low light, streaming and frame times on more roads. Test the [Forest Pavement](forest-pavement.md) surface and guardrails in dry and wet driving. The editor and [Quick Drive](https://github.com/generaljudas/acr-quick-drive) already exchange verified track registrations through versioned catalog and stage-management contracts.

The supported driving workflow uses offline Free Practice. Multiplayer events, reproducible event manifests and result validation are later work. The [stage download page](https://generaljudas.github.io/contour-track-painter/) covers El Habal, Pánuco and Switchback School. Use the [standalone installer guide](../driver/README.md) for earlier managed installations. Signing, independent PC testing, driving acceptance and the [remaining distribution questions](../driver/AUDIT.md) are open. [Playable-stage research](https://github.com/generaljudas/contour-track-painter/pull/11)

## Nature painting chapter

The source preview now includes [survey-based fields and landmarks](landmarks.md). Drive the same route with and without them. Check the field edge from both directions, rooflines, timber contact, entrances, tape and camera coverage. Before adding wire spans, establish the complete support, cable and clearance requirements of the original actor.

1. **Address grass on slopes.** A local test of Wild Grass 01 Wide followed the ground on both sides of the road; three identical-geometry wide variants now use the same alignment on rebuild. Check the other variants, rougher terrain, transitions and performance in ACR, and investigate other patch shapes individually. A rigid tilt cannot independently conform every part of a wide mesh, so assess whether a more detailed approach is necessary.
2. **Continue testing nature assets in game.** Resume small, identifiable batches with the existing marker layout after the slope issue is addressed. Record which assets look correct or need material work, and preserve untested assets rather than hiding categories. Seven grass material alternatives have positive feedback on the test stage; validate remaining assets and other environments separately.
3. **Explore mixed-asset brushes.** Once the asset and slope checks are established, design a brush that paints a deliberate mix of larger grass and tiny detail assets. Consider clear detail-asset labels, editable mix and density, reproducible placements, manual saves, collaboration and native-instance performance. Treat these as design goals, not implemented features.

## Future goal: full LiDAR file support

The guided editor can build a timed stage from aligned, projected ground GeoTIFF tiles or an eligible classified LAS/LAZ cloud. Give it a traced line or a continuous GPX guide, then review the fit, trim, scale and any dip repairs. It can show a terrain preview for some clouds that do not have suitable ground for a stage. The automation API also accepts a marked line on a supported GeoTIFF. [Current input requirements](survey-review.md#what-opens)

- [ ] Extend point cloud previews to editable ground classification and reprojection. Test different point densities, returns, units and missing metadata.
- [ ] Prepare paintable terrain from larger surveys and multiple tiles. Crop around the chosen route, preserve source credits and scale, report gaps or inadequate resolution, and keep the operation within memory and disk limits.
- [ ] Check guide fitting and the new grade, camber and dip review against unfamiliar roads. Add crossing disambiguation and independent timing gate adjustment.
- [ ] Explore discovering candidate roads directly from suitable survey data. Validate suggestions against known routes and allow authors to review or adjust the result before opening it for painting.

Extend the survey types, coverage and automatic recovery as each path works through import, review, painting, installation and a drive on an independent machine.

## 360-degree background preview

- [x] Offer **Desert Dunes Fill** as the standard 360° landscape for LiDAR tracks, with manual saving and an opt-out. Previously saved Wales/Loutraki IDs remain readable and build the current surround.
- [x] Reuse installed ACR Greece relief and textures locally; close the surround and join its inner rim to the survey without changing existing road, terrain, collision or gameplay.
- [x] Check three stock materials, 360-degree boundary topology, native archive readback, sharing conflicts and geometry on the short sample plus three longer saved routes.
- [x] Obtain in-game visual acceptance for Wales hills on the short Gold Hill sample: the tester reported that the 360-degree background looked good and was a success.
- [x] Make continuous dirt automatic for new and existing Desert Dunes projects. Keep foliage independent. Record positive feedback on the combined [Hafren Ridge 115% – Crowd and Dirt Lab](continuous-ground.md#hafren-ridge-crowd-and-dirt-lab) showcase.
- [ ] Compare earlier and current dune builds at the same gravel width on bare terrain, then vary the width separately. Check open verges in low light and wet weather.
- [ ] Assess the latest Greece distant smoothing, longer-route transitions, streaming and measured frame times in ACR.

## Hafren showcase release checklist

- [x] Obtain driver acceptance of the combined native spectators and road blend on the 115% Forward route. Keep measured performance and individual reaction checks separate.
- [x] Build continuous dirt automatically for Desert Dunes, preserve existing draft settings and exercise the saved experimental ID and default preset in ordinary and linked-mod fixtures.
- [x] Explain the automatic ground treatment, width behavior and compatibility in the [user guide](getting-started.md#ground-road-width-and-distant-scenery).
- [ ] Verify a clean packaged build and an upgrade with a copy of an existing workspace before publishing.
- [x] Generate native spectators, crowd audio, reactions, tape, marshals and signs in the portable worker from local ACR templates. Save one [stage dressing](getting-started.md#stage-dressing) choice independently of foliage and ground. Check automatic placement, legacy drafts, direction and clearance.
- [ ] Exercise repeated updates and rollback on long dressed stages after collaboration and verify both driving directions in game.
- [ ] Compare the packaged result with the [driven reference](continuous-ground.md#hafren-ridge-crowd-and-dirt-lab). Check body and clothing colors, idle motion, reactions, foot contact, clipping, tape, sound, streaming and frame times in cockpit and replay.
