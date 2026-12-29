# Contour engineering index

## Start here

Pick the first step where the result diverges from what the author expected. For example, a tree can be absent from the saved painting, dropped during export, hidden by streaming or missing only in the preview. Each leads to a different check.

| Area | Choose the task |
|---|---|
| Editor | [Start the desktop or use the API](#start-the-desktop-or-script-a-workflow) · [Create a road](#create-or-open-a-road) · [Paint, save or combine](#paint-save-or-combine-drafts) · [Wizard tools](#change-wizard-or-a-personal-tool) |
| Stage generation | [Surface and camber](#change-the-road-surface-or-camber) · [Scenery and performance](#diagnose-missing-or-expensive-scenery) · [Build and reuse](#trace-a-build-or-a-stale-result) · [Dressing and replay](#check-dressing-replays-and-stage-review) |
| Delivery | [Installation and recovery](#install-replace-or-remove-a-stage) · [Packaging and distribution](#package-the-editor-or-distribute-a-stage) |

Before editing, read the [repository rules](../AGENTS.md), [current status](status.md) and [application guide](../app/README.md). Use [development setup](development.md) for prerequisites and [architecture](architecture.md) for workspace locations and identities.

Run `python -B build/OfflineChecks.py` from the repository root. [The runner](../build/OfflineChecks.py) isolates the profile, runs editor tests and selects Python suites. Use `--ui-only` for the editor and Free Draw loop. Follow the linked checks below for coverage beyond that selection.

## Start the desktop or script a workflow

- **Window fails to open.** Trace [NativeHost.cs](../app/NativeHost.cs) → [bootstrap.py](../app/bootstrap.py) for Steam discovery and workspace validation, then [application.py](../app/application.py) for runtime selection. Check [redirected folders](../app/test_bootstrap.py) and [portable startup](../app/test_application.py) without developer configuration.
- **A command fails.** Start with the [editor controls](../app/ui/index.html). Follow the request from [app.js](../app/ui/app.js) through [bridge.py](../app/bridge.py). Reproduce supported operations via [Automation API v1](../app/AUTOMATION.md) and [automation.dispatch](../app/automation.py). Run `python -B app/automation.py api.describe` to inspect the contract. Set an isolated workspace and profile before scripting writes.

## Create or open a road

- **Survey.** Follow the [import dialog](../app/ui/survey.js) → [source reader](../app/survey_source.py) → [review](../app/survey_review.py) → [route creation](../app/imported_track.py). Check [ground and projection rules](survey-review.md) before adjusting limits. Run [survey review](../app/test_survey_review.py) and [LiDAR import](../app/test_lidar_import.py) tests.
- **Free Draw.** [New Track](../app/ui/index.html) and the Wizard open the [embedded editor](../app/ui/road_editor.js). The [sketch experiment](../experiments/free-draw/README.md) supplies its [3D preview](../experiments/free-draw/drive-view.js). Run the [desktop fixture](../build/TestPersonalTools.ps1) for source selection, local commands and dialog transitions. Keep [geometry.js](../experiments/free-draw/geometry.js) and [free_draw.py](../app/free_draw.py) compatible. Test [sketch geometry](../experiments/free-draw/test.mjs) and [import](../app/test_free_draw_import.py) together.
- **Showcase or earlier starter.** [showcases.py](../app/showcases.py) checks [catalog inputs](../app/sample-data/showcases/README.md). Keep official definitions immutable and assign editable copies independent IDs. Check [existing drafts](starter-road-workflow.md) and [showcase tests](../app/test_showcases.py).

## Paint, save or combine drafts

- **Plan and Driver disagree.** Compare [map.js](../app/ui/map.js) with [driver.js](../app/ui/driver.js) and [preview geometry](../app/driver_preview.py). Both views share edits and undo. Trace an unavailable mesh through [assets.py](../app/assets.py). Check the [Driver view guide](driver-view.md) and [preview tests](../app/test_driver_preview.py).
- **A save is missing.** Follow `checkpoint` in [app.js](../app/ui/app.js) → `draft.create` or `draft.replace` → [named drafts](../app/drafts.py) and [project locks](../app/project_store.py). Save As creates another ID. Replacement checks both revisions and archives the prior draft. Preserve manual save and discard warnings. Check [draft listing](../app/test_draft_listing.py) and [workflow UI](../app/test_workflow_ui.mjs).
- **A merge duplicates objects.** [Share & Combine](collaboration.md) uses a common baseline. [collaboration.py](../app/collaboration.py) must append only new placement IDs and preserve the target's removals and settings. Check [merge tests](../app/test_collaboration.py).

## Change Wizard or a personal tool

- Follow the [editor helper](../app/ui/helper.js) → [desktop request adapter](../app/contour_helper.py) → [workspace planner](../helper/workspace.mjs). Keep [allowed actions](../app/ui/workspace_actions.js) aligned at both ends. The [painting adapter](../app/ui/wizard_paint.js) checks the current snapshot before Apply. A stale proposal must leave edits untouched.
- The [stage generator](../experiments/free-draw/stage.js) makes ordinary Free Draw points and profiles locally. Its validated inputs are shared with the host. Run [geometry tests](../experiments/free-draw/test.mjs), [native import tests](../app/test_free_draw_import.py) and [host discovery tests](../app/test_contour_helper.py). Keep the asset lists in the bridge, desktop build and editor experiment in sync.
- The [road Wizard](../app/ui/road_wizard.js) mounts inside each editor dialog. The sketch, camber and survey adapters own validation, undo and stale-state checks. Check [road commands](../app/test_road_wizard.mjs), [camber](../app/test_camber_editor.mjs), [survey UI](../app/test_survey_ui.mjs), [GPX coverage](../app/test_survey_review.py) and [desktop integration](../build/TestPersonalTools.ps1).
- For [personal tools](../helper/README.md), validate the [shared contract](../app/ui/feature_contract.js) and run [runtime tests](../helper/runtime/test.mjs) plus [workspace tests](../app/test_wizard_workspace.mjs). For the separate [practice editor](../app/ui/editor_lab.js), use [TestEditorExperiment.ps1](../build/TestEditorExperiment.ps1). Check the [Wizard roadmap](wizard-roadmap.md) for planned capabilities.

## Change the road surface or camber

- **Visible edge.** Start with [road appearance](../app/road_appearance.py), [continuous ground](../app/continuous_ground.py) and [Wales ground](../app/wales_ground.py). Preserve the driven lane and collision when changing gravel width or the [outer terrain](../app/horizon.py). Compare the [soil decision](continuous-ground.md), [sand study](surveyed-sand-study.md) and [ground tests](../app/test_continuous_ground.py).
- **Physical bank.** Trace [camber controls](../app/ui/camber.js) → [installed build](../app/camber.py) → [geometry](../app/camber_geometry.py) and [scenery fit](../app/camber_scenery.py). Recheck the frozen source, ground contact and restoration with [camber tests](../app/test_camber.py). Keep [protected drafts](../app/stage_protection.py) and recovery data intact.

## Diagnose missing or expensive scenery

- **Plan a landscape.** Compare [grass, buildings, timber, utilities and sightline distances](stage-performance/landscape/README.md). Use the [interactive comparison](stage-performance/landscape/explore.py), [in-memory footprint checks](stage-performance/landscape/footprints.py) and [aggregate verifier](stage-performance/landscape/verify.py) before adjusting scale, grouping or thresholds.
- **Ecosystem selection.** Trace import completion in [app.js](../app/ui/app.js), the [fill controller](../app/ui/greece_fill_ui.js) and [build review](../app/ui/workflow_ui.js). Check [replacement and cancellation](../app/test_greece_fill_ui.mjs), [survey import](../app/test_survey_ui.mjs) and [draft and build actions](../app/test_workflow_ui.mjs). [User workflow](getting-started.md#choose-your-ecosystem)
- **Welsh Forest, source preview.** The [generator](../app/forest_fill.py) uses installed assets and the surveyed ground. [Forest tests](../app/test_forest_fill.py) cover cliffs, spacing, gate exclusions, repeatability, the [surround mesh](../app/dune_surround.py), measured hill coordinates and build compatibility. The [surface mapper](../app/gravel_surface.py) fits tyre wear to bends. The [ground controls](../app/ground_masks.py) separate Welsh soil from Elatia. Local [material parameters](../app/forest_material.py) adjust diffuse lighting response on the forest lane and solid shoulder. [Join tests](../build/test_gold_hill_gravel.py) check both profiles. The [material overrides](../app/native_foliage.py) bind [stage-local grass colours](../app/forest_grass.py) and [tree and willow colours](../app/forest_canopy.py) in the forest build. Check all material slots, including the transition and distant representations. Bark slots keep the original materials. Driver view approximates the colour change on the original albedo. The [forest lighting adjustment](../app/forest_light.py) runs only in the generated Welsh Forest world after checking that borrowed sunlight and sky shadows remain isolated. Recheck these balances using the optional `--lighting` mode of [Stage Review](../build/StageInspection/README.md). See the [iteration log](welsh-forest.md) for build and review evidence.
- **Wrong planting.** Check [catalog access](../app/project.py) and [Wales asset discovery](../app/ecosystem.py) before changing placement logic. Compare [Greece fill](../app/greece_soft_fill.py), [habitat sampling](../app/habitat.py), the [statistical profile](../app/sample-data/greece-soft-fill/README.md) and [ground contact](../app/ground_contact.py). Check [fill tests](../app/test_greece_soft_fill.py) against the [Greece study](research-greece-fill.md) and [failed forest trial](forest-autofill-drive-review.md).
- **Correct planting, poor runtime result.** Start with the [stage performance study](stage-performance/README.md). Follow [batching](../app/native_cook.py) → [native cells](../app/native_foliage.py) → [indices and bounds](../app/instance_bounds.py) → `stream_cells` in [new_stage_cook.py](../app/new_stage_cook.py) → [grid registration](../app/engine/tools/goldhill_full_baked_package.py). Run the [hierarchy check](stage-performance/hism/verify.py), [synthetic cases](../app/test_instance_bounds.py) and [stock-dependent probe](stage-performance/hism/writer-check.md). Test index order independently of shadows, distances and grouping. Measure moving frame times separately.

## Trace a build or a stale result

- [workflow.py](../app/workflow.py) freezes a saved revision. [build_modes.py](../app/build_modes.py) selects [incremental painting](../app/incremental_paint.py) or a [full cook](../app/new_stage_cook.py). For a [banked repaint](../app/banked_paint.py), verify the installed parent before reusing its geometry. Check writer signatures and exercise both [incremental](../app/test_incremental_paint.py) and [full builds](../app/test_new_stage_cook.py).
- The [native road writer](../app/engine/tools/lidar_native.py) and [container reader](../app/engine/remixer/stagegen/extract/iostore.py) ship in the vendored engine. Preserve [source provenance](source-provenance.md), [engine pins](../app/engine/SOURCES.json) and notices. Verify [portable execution](../build/PortableSmoke.py) without external developer caches.

## Check dressing, replays and Stage Review

- **Record or compare footage.** [Replay Studio](../build/ReplayStudio/README.md) connects the [Windows desk](../build/ReplayStudio/Desk.cs) and [CLI](../build/ReplayStudio/studio.py) to the same [capture path](../build/ReplayStudio/capture.py). Check [session ownership](../build/ReplayStudio/session.py), [replay guards](../build/ReplayStudio/replay.lua), [clock fitting](../build/ReplayStudio/media.py) and [scenery moves](../build/ReplayStudio/location.py). Run the [offline fixtures](../build/ReplayStudio/test_studio.py) and [optional encoder tests](../build/ReplayStudio/test_media_pipeline.py).
- **Bad replay cut.** [Dressing planning](../app/dressing_layout.py) and [camera planning](../app/replay_cameras.py) interact. Respect [timing-line markings](../app/course_markings.py) and [tape layouts](../app/tape_planner.py). Check [clearance](../app/replay_clearance.py) against the finished scene before [writing cameras](../app/replay_native.py). Run [dressing](../app/test_stage_dressing.py) and [camera](../app/test_replay_cameras.py) tests. For call timing, check [pace-note edits](../app/pace_note_edits.py) and the road cache key.
- **Inspect an installed road.** [Stage Review](../build/StageInspection/README.md) is a separate Windows developer tool. [Plan views](../build/StageInspection/inspect_stage.py) first. Live capture launches offline ACR through Quick Drive and uses a temporary helper. Treat incomplete streaming as inconclusive. [Inspection tests](../build/StageInspection/test_inspection.py) exercise the tool without a drive.

## Install, replace or remove a stage

- **Identify the installed build** with the read-only [StageStatus.py](../build/StageStatus.py). Compare [version checks](../app/stage_version.py), [menu generation](../app/new_stage_menu.py) and the [review screen](../app/ui/workflow_ui.js) before tracing [installation](../app/new_stage_install.py).
- Use isolated fixtures. For a requested real installation, check the destination and file list, then apply the exact reviewed plan ID with ACR closed. Keep stock and unrelated mods untouched.
- Quick Drive consumes the [stage-management service](../app/stage_management.py). Follow [menu consolidation](../app/stage_management_menu.py) when stage ownership changes. Test [removal and recovery](../app/test_stage_management.py) separately from [post-install retention](../app/build_retention.py). The [installer tests](../app/test_new_stage_install.py) cover interrupted registration, unknown files and protected history. Read the [recovery guide](beta.md) before changing ownership.

## Package the editor or distribute a stage

- **Desktop.** [Package.py](../build/Package.py) assembles the editor. [DesktopUpdate.cs](../app/DesktopUpdate.cs) handles upgrades. Build the optional [Stage Manager service](../build/PackageStageManager.py) separately. Use a fresh output folder and [the Windows update fixture](../build/TestDesktopUpdate.ps1). A merged PR and a downloadable release are separate steps.
- **Stages.** [Verified downloads](../app/stage_releases.py) save ZIPs. Check [download failures](../app/test_stage_releases.py). The [standalone installer](../driver/README.md) owns its setup and maintenance. [Launcher ZIP export](../driver/launcher_zip.py) leaves installation to ACR Launcher. Consult the [recipe audit](../driver/AUDIT.md), [menu compatibility notes](../driver/MENU-COMPATIBILITY.md) and [Stage Doctor](../driver/STAGE-DOCTOR.md). Run [driver tests](../driver/test_driver.py).

## Review a change

Compare the [integration decisions](integration.md), [changelog](../CHANGELOG.md) and [roadmap](roadmap.md) before treating an experiment as shipped behavior. Check the [CI jobs](../.github/workflows/offline.yml) and [contribution workflow](../CONTRIBUTING.md). Report offline checks, package readback, live behavior and driver acceptance separately. Update [the affected guides](development.md#maintain-the-documentation) and retain [licensing and credits](licensing.md).
