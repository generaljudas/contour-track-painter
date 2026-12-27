# What is available in Contour?

[Engineering index](engineering.md) · [User guide](getting-started.md) · [Changelog](../CHANGELOG.md) · [Roadmap](roadmap.md)

Choose the row that matches what you installed. The editor and prebuilt stages have independent release histories. A version string on a local build can stay the same after new code merges.

## Published downloads

| Product | Where to get it | What to expect |
|---|---|---|
| Windows editor | [Contour 0.3.26](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.26) | Extract the complete editor ZIP. New Free Draw and LiDAR gravel roads use Elatia Blend 1.0. Review the build ID, gravel profile and camber count before installing. [Guide at the release tag](https://github.com/generaljudas/contour-track-painter/blob/v0.3.26/docs/getting-started.md) |
| Windows beta | [Contour 0.3.27-beta.1](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.3.27-beta.1) | Download manually for Forest Gravel and Desert Gravel. Stable installations stay on their current channel. |
| Prebuilt Forward stages | [Christmas Rally R2](https://github.com/generaljudas/contour-track-painter/releases/tag/christmas-rally-r2) | GitHub marks this stage collection as a prerelease. Use the [download page](https://generaljudas.github.io/contour-track-painter/) for El Habal, Pánuco and Free Draw Hairpin Test. The GitHub release also retains the two Kuri Bush files for stage recovery. |

For a stage you already installed, use its original management tool. Close ACR for installation and use offline Free Practice. For the editor, keep named drafts and your existing workspace. A prebuilt stage download cannot recreate an editable draft.

## Forest Gravel beta and source preview

[Choose your ecosystem](getting-started.md#choose-your-ecosystem) pairs planting and a 360° landscape on full LiDAR and Free Draw routes. The Windows beta includes **Forest Gravel** and **Desert Gravel**. [Forest Pavement](forest-pavement.md) is available in developer builds only. The stable 0.3.26 ZIP offers **Autofill** and **360° background** separately and cannot open a Welsh Forest painting. Back up your workspace before trying the beta. The [forest study](welsh-forest.md) records offline replay comparisons.

## Changes since 0.3.26

The beta includes editor build retention and published stage recovery. The research tools remain available in source.

| Change | How to recognize it | Evidence |
|---|---|---|
| Editor build retention | Once installation and registration succeed, the editor removes verified superseded builds and temporary rollback packages. It preserves required protected plans, pending work and independent Stage Manager recovery copies. Keep named drafts for unpublished edits. | [Initial cleanup](https://github.com/generaljudas/contour-track-painter/pull/149) and [active build policy](https://github.com/generaljudas/contour-track-painter/pull/151) |
| Published stage recovery | **Project → Recover published stage** downloads a verified R2 ZIP to Downloads. Kuri Bush joins automatically. Installation is a separate action. If the menu is absent, use the download page or the GitHub release above. | [Recovery implementation](../app/stage_releases.py) and [automation API](../app/AUTOMATION.md) |
| Developer tools and research | The [replay inspection tool](../build/StageInspection/README.md) is experimental. The [stage performance study](stage-performance/README.md) supplies an offline comparison and measurements. Neither changes the editor’s foliage defaults. | [Inspection](https://github.com/generaljudas/contour-track-painter/pull/144) and [performance baseline](https://github.com/generaljudas/contour-track-painter/pull/150) |

## Experiments and open questions

- [El Habal 2×](https://github.com/generaljudas/contour-track-painter/pull/145) improved all 16 matched stationary views with several changes combined. The [4× MAX trial](https://github.com/generaljudas/contour-track-painter/pull/146) was rejected for nearby shrubs popping into view. Both are research references. [Timing evidence](stage-performance/timing/README.md)
- The [hierarchy audit](stage-performance/hism/README.md) identifies a reproducible ordering issue. The effect of correcting it on frame times is unknown. Use [the driving protocol](stage-performance/README.md#6-the-test-that-can-decide-the-performance-question) before claiming an improvement.
- The [roadmap](roadmap.md) records open work and earlier milestones. A checked item can refer to an implementation, test or drive. Only a published release with the appropriate artifact establishes download availability.

## Keeping this page current

Use the published tag links in the first table as the download baseline. When a feature merges, record its behavior, evidence and any fallback here. When it ships, update the relevant tag, move the feature into the release notes and remove obsolete source-only instructions. Keep the editor and stage tags independent. [Documentation workflow](development.md#maintain-the-documentation)
