# What is available in Contour?

[Engineering index](engineering.md) · [User guide](getting-started.md) · [Changelog](../CHANGELOG.md) · [Roadmap](roadmap.md)

Choose the row that matches what you installed. The editor and prebuilt stages have independent release histories. A version string on a local build can stay the same after new code merges.

## Published downloads

| Product | Where to get it | What to expect |
|---|---|---|
| Windows editor | [Contour 0.3.27](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.27) | Choose **Update available** in Contour or extract the full Windows ZIP into a new folder. Full Free Draw and LiDAR routes offer Forest Gravel and Desert Gravel. [Guide at the release tag](https://github.com/generaljudas/contour-track-painter/blob/v0.3.27/docs/getting-started.md) |
| Prebuilt Forward stages | [Christmas Rally R2](https://github.com/generaljudas/contour-track-painter/releases/tag/christmas-rally-r2) and [Switchback School R3](https://github.com/generaljudas/contour-track-painter/releases/tag/switchback-school-r3) | Both stage releases are marked as prereleases. Use the [download page](https://generaljudas.github.io/contour-track-painter/) for El Habal, Pánuco and Switchback School. |

For a stage you already installed, use its original management tool. Close ACR for installation and use offline Free Practice. For the editor, keep named drafts and your existing workspace. A prebuilt stage download cannot recreate an editable draft.

## Editor changes in source

[Build and install with ACR Daily](getting-started.md#build-install-and-drive) keeps Contour’s stage registration separate from Daily’s combined list. A supported Daily installation can refresh its lists after installation. The public 0.3.27 editor still blocks that combined override.

The [new workspace controls](getting-started.md#source-preview-controls) start with **Simple** on full routes. Select a gravel style during route setup and use **Autofill & preview** to inspect matching scenery in Driver view. **Advanced** opens the asset library and Brush and Stage panels. [Layout checks and coverage](editor-workflows.md) describe the source preview. The published 0.3.27 package still uses the previous layout.

[Drafts](getting-started.md#save-and-manage-drafts) in source can search names and routes and filter to the current route. In Windows 0.3.27, browse the list to choose a saved draft.

The [camera and spectator planner](stage-performance/camera-planning.md) in source fits the same layouts faster on two verified builds. Version 0.3.27 keeps the earlier planner.

## Automatic cameras in source

New full builds in source can [fit automatic cameras to the finished painting](stage-performance/camera-coverage.md). The published editor and existing stage downloads keep their earlier camera layouts.

## Ecosystems in the stable editor

[Choose your ecosystem](getting-started.md#choose-your-ecosystem) pairs planting and a 360° landscape on full LiDAR and Free Draw routes. The Windows editor includes **Forest Gravel** and **Desert Gravel**. [Forest Pavement](forest-pavement.md) is available in developer builds only. Back up your workspace before updating. Use **Save As** to keep a separate draft if you also run 0.3.26, which cannot open a Welsh Forest painting. The [forest study](welsh-forest.md) records offline replay comparisons.

## Changes since 0.3.26

Contour 0.3.27 includes editor build retention and published stage recovery. The research tools remain available in source.

| Change | How to recognize it | Evidence |
|---|---|---|
| Editor build retention | Once installation and registration succeed, the editor removes verified superseded builds and temporary rollback packages. It preserves required protected plans, pending work and independent Stage Manager recovery copies. Keep named drafts for unpublished edits. | [Initial cleanup](https://github.com/generaljudas/contour-track-painter/pull/149) and [active build policy](https://github.com/generaljudas/contour-track-painter/pull/151) |
| Published stage recovery | **Project → Recover published stage** saves a verified ZIP in Downloads. Source builds fetch Switchback School R3. The 0.3.27 editor still fetches R2. Installation is a separate action. If the menu is absent, use the download page or the GitHub release above. | [Recovery implementation](../app/stage_releases.py) and [automation API](../app/AUTOMATION.md) |
| Developer tools and research | The [replay inspection tool](../build/StageInspection/README.md) is experimental. The [stage performance study](stage-performance/README.md) supplies an offline comparison and measurements. Neither changes the editor’s foliage defaults. | [Inspection](https://github.com/generaljudas/contour-track-painter/pull/144) and [performance baseline](https://github.com/generaljudas/contour-track-painter/pull/150) |

## Source preview after 0.3.27

[New Track](getting-started.md#start-a-road-in-the-source-preview) groups the four starting choices and opens Free Draw inside Contour. Workspace sketches, map shortcuts, automatic editable copies and optional scenery transfer are source-preview features. The source preview also supports [camber in a saved Forward gravel draft](getting-started.md#save-camber-with-a-draft) before installation. The [Wizard](getting-started.md#contour-wizard) can open the drawing and installed camber editors and propose reversible road changes inside them. [GPX review](survey-review.md) can diagnose imports and preview a single cleaned section. Free Draw can generate and shuffle a whole stage and start a 3D preview with the map hidden. Quick edits run locally. Free-form road planning needs the updated Wizard host. The sketch preview keeps visible roads around sharp bends and anchors the sky disk to the landscape. The 0.3.27 download still uses a browser and JSON import for new drawings.

[Driver view](driver-view.md) uses soft, fixed terrain lighting without cast shadows. **Stage assets** hides scenery in Plan and Driver while the road and ground paint stay visible. Reopening a Free Draw project fits steep banks in memory, preserving the lane and existing placements. Fresh builds use the fitted heights.

New Free Draw projects fit the ground between switchbacks and let brown gravel meet across tight inner edges with a 360° background. The painting Wizard can compare an older sketch, report scenery transfer counts and offer a separate copy with the same lane. Sketch edits can now share one preview and undo step. In-game driving checks remain open.

The source preview also offers [optional Autofill landmarks](getting-started.md#landmarks-in-the-source-preview) with site filtering, shuffling, pinning and group review. [Geometry and archive checks](landmarks.md) cover the authoring path. In-game appearance, performance and collisions remain open.

## Experiments and open questions

- [El Habal 2×](https://github.com/generaljudas/contour-track-painter/pull/145) improved all 16 matched stationary views with several changes combined. The [4× MAX trial](https://github.com/generaljudas/contour-track-painter/pull/146) was rejected for nearby shrubs popping into view. Both are research references. [Timing evidence](stage-performance/timing/README.md)
- The [hierarchy audit](stage-performance/hism/README.md) found an ordering issue in earlier builds. New groups in source pass the [mapped-corner checks](stage-performance/hism/writer-check.md). The effect on frame times is unknown. Use [the driving protocol](stage-performance/README.md#6-the-test-that-can-decide-the-performance-question) before claiming an improvement.
- The [roadmap](roadmap.md) records open work and earlier milestones. A checked item can refer to an implementation, test or drive. Only a published release with the appropriate artifact establishes download availability.

## Keeping this page current

Use the published tag links in the first table as the download baseline. When a feature merges, record its behavior, evidence and any fallback here. When it ships, update the relevant tag, move the feature into the release notes and remove obsolete source-only instructions. Keep the editor and stage tags independent. [Documentation workflow](development.md#maintain-the-documentation)
