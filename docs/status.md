# What is available in Contour?

[Engineering index](engineering.md) · [User guide](getting-started.md) · [Changelog](../CHANGELOG.md) · [Roadmap](roadmap.md)

Choose the row that matches what you installed. The editor and prebuilt stages have independent release histories. A version string on a local build can stay the same after new code merges.

**Local source only.** The [Free Draw Wizard](getting-started.md#contour-wizard) can keep a preview through confirmation, combine up to three driving styles, remember separate briefs for saved sketches, stages and painting drafts across restarts, exclude hairpins and fit selected bends against measured radii. The [survey Wizard](survey-review.md#get-help-with-gpx-and-terrain) can check GPX coverage, show gaps, preview guide corrections, compare point-cloud grids and prepare supported LiDAR files on this PC. The [survey browser](survey-review.md#explore-a-large-survey) can explore large compatible surveys, suggest roads, trace between marks and let the author trim, sketch or adjust the guide. These changes are outside the published Windows download.

## Published downloads

| Product | Where to get it | What to expect |
|---|---|---|
| Windows editor | [Contour 0.3.29](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.29) | Choose **Update available** in Contour or extract the full Windows ZIP into a new folder. Full Free Draw and LiDAR routes offer Desert Gravel v2, Forest Gravel and Imperial Dunes. [Guide at the release tag](https://github.com/generaljudas/contour-track-painter/blob/v0.3.29/docs/getting-started.md) |
| Prebuilt Forward stages | [Christmas Rally R2](https://github.com/generaljudas/contour-track-painter/releases/tag/christmas-rally-r2) and [Switchback School R3](https://github.com/generaljudas/contour-track-painter/releases/tag/switchback-school-r3) | Both stage releases are marked as prereleases. Use the [download page](https://generaljudas.github.io/contour-track-painter/) for El Habal, Pánuco and Switchback School. |

For a stage you already installed, use its original management tool. Close ACR for installation and use offline Free Practice. For the editor, keep named drafts and your existing workspace. A prebuilt stage download cannot recreate an editable draft.

## Editor changes in 0.3.29

- [Automatic cliff repair](desert-autofill.md#automatic-cliff-repair) runs during full Desert Gravel builds. Rebuild existing stages to apply it. Camber-only edits keep the existing surface.

## Editor changes in 0.3.28

- [Desert Gravel v2](desert-autofill.md) pairs the whole landscape with its foreground. The guide records the reference study, parameters, verification method and remaining limitations. Forest Gravel and Imperial Dunes are independent complete presets.
- [Simple and Advanced](getting-started.md#workspace-controls) share one Autofill chooser. The [workspace guide](editor-workflows.md) covers map controls, draft search and automatic editable copies.
- [Automatic cameras](stage-performance/camera-coverage.md) check the finished painting. The [planning benchmark](stage-performance/camera-planning.md) records the timing comparison.
- [ACR Daily coexistence](getting-started.md#build-install-and-drive) keeps Contour’s stage registration separate from Daily’s combined list.
- [Forest Pavement](forest-pavement.md) remains a developer preview. The [forest study](welsh-forest.md) records offline replay comparisons.

## Changes since 0.3.26

Contour 0.3.27 includes editor build retention and published stage recovery. The research tools remain available in source.

| Change | How to recognize it | Evidence |
|---|---|---|
| Editor build retention | Once installation and registration succeed, the editor removes verified superseded builds and temporary rollback packages. It preserves required protected plans, pending work and independent Stage Manager recovery copies. Keep named drafts for unpublished edits. | [Initial cleanup](https://github.com/generaljudas/contour-track-painter/pull/149) and [active build policy](https://github.com/generaljudas/contour-track-painter/pull/151) |
| Published stage recovery | **Project → Recover published stage** saves a verified ZIP in Downloads. 0.3.28 fetches Switchback School R3. The 0.3.27 editor still fetches R2. Installation is a separate action. If the menu is absent, use the download page or the GitHub release above. | [Recovery implementation](../app/stage_releases.py) and [automation API](../app/AUTOMATION.md) |
| Developer tools and research | The [replay inspection tool](../build/StageInspection/README.md) is experimental. The [stage performance study](stage-performance/README.md) supplies an offline comparison and measurements. Neither changes the editor’s foliage defaults. | [Inspection](https://github.com/generaljudas/contour-track-painter/pull/144) and [performance baseline](https://github.com/generaljudas/contour-track-painter/pull/150) |

## Authoring in 0.3.28

[New Track](getting-started.md#start-a-road) groups the four starting choices and opens Free Draw inside Contour. Workspace sketches, map shortcuts, automatic editable copies and optional scenery transfer are included. The editor also supports [camber in a saved Forward gravel draft](getting-started.md#save-camber-with-a-draft) before installation. The [Wizard](getting-started.md#contour-wizard) can open the drawing and installed camber editors and propose reversible road changes inside them. [GPX review](survey-review.md) can diagnose imports and preview a single cleaned section. Free Draw can generate and shuffle a whole stage and start a 3D preview with the map hidden. Quick edits run locally. Free-form road planning needs the updated Wizard host. The sketch preview keeps visible roads around sharp bends and anchors the sky disk to the landscape. The 0.3.27 download still uses a browser and JSON import for new drawings.

[Driver view](driver-view.md) uses soft, fixed terrain lighting without cast shadows. **Stage assets** hides scenery in Plan and Driver while the road and ground paint stay visible. Reopening a Free Draw project fits steep banks in memory, preserving the lane and existing placements. Fresh builds use the fitted heights.

New Free Draw projects fit the ground between switchbacks and let brown gravel meet across tight inner edges with a 360° background. The painting Wizard can compare an older sketch, report scenery transfer counts and offer a separate copy with the same lane. Sketch edits can now share one preview and undo step. In-game driving checks remain open.

The editor also offers [optional Autofill landmarks](getting-started.md#landmarks) with site filtering, shuffling, pinning and group review. [Geometry and archive checks](landmarks.md) cover the authoring path. In-game appearance, performance and collisions remain open.

## Experiments and open questions

- [El Habal 2×](https://github.com/generaljudas/contour-track-painter/pull/145) improved all 16 matched stationary views with several changes combined. The [4× MAX trial](https://github.com/generaljudas/contour-track-painter/pull/146) was rejected for nearby shrubs popping into view. Both are research references. [Timing evidence](stage-performance/timing/README.md)
- The [hierarchy audit](stage-performance/hism/README.md) found an ordering issue in earlier builds. New groups in source pass the [mapped-corner checks](stage-performance/hism/writer-check.md). The effect on frame times is unknown. Use [the driving protocol](stage-performance/README.md#6-the-test-that-can-decide-the-performance-question) before claiming an improvement.
- The [roadmap](roadmap.md) records open work and earlier milestones. A checked item can refer to an implementation, test or drive. Only a published release with the appropriate artifact establishes download availability.

## Keeping this page current

Use the published tag links in the first table as the download baseline. When a feature merges, record its behavior, evidence and any fallback here. When it ships, update the relevant tag, move the feature into the release notes and remove obsolete source-only instructions. Keep the editor and stage tags independent. [Documentation workflow](development.md#maintain-the-documentation)
