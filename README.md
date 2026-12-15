<img src="app/Contour.png" alt="Contour Track Painter icon" width="96" height="96">

# Contour Track Painter

![Contour Track Painter editor showing a painted rally stage](docs/images/contour-editor.png)

Build and drive gravel rally stages in **Assetto Corsa Rally** on Windows. Start with a finished showcase, paint a surveyed Welsh road or try the short Gold Hill practice area. Contour reads your own game installation and builds an offline stage locally.

**0.3.0-beta.6** · [Windows releases and checksums](https://github.com/generaljudas/contour-track-painter/releases) · [Setup and updates](docs/getting-started.md) · [Beta guide](docs/beta.md)

[Download the Windows ZIP](https://github.com/generaljudas/contour-track-painter/releases/download/v0.3.0-beta.6/Contour-0.3.0-beta.6-windows.zip). This beta requires **Steam ACR build 26756580**, Windows x64, .NET Framework 4.8 and WebView2. Extract the whole folder, open **Contour.exe**, confirm the game folder and choose a separate workspace on a drive with plenty of free space. When upgrading, save and close the earlier app first and keep that workspace.

**Experimental branch** · [Create a stage from your survey](docs/survey-review.md). Try **New Track → Import LiDAR** or select a starter and choose **Shape route**. These controls are separate from the beta.5 download.

## Drive a showcase

Go to **New Track → Showcase stages**. Start with **El Habal – La Noria** (6.00 km), choose **Pánuco – Copala** for a longer stage (13.35 km), or use **FENCING/CONES TEST** for a 69 m test run. Select **Build & Install**. Wait for the review, close ACR and approve the listed files. Choose the stage under **Local stages** in [Quick Drive](https://github.com/generaljudas/acr-quick-drive/releases) for an offline run.

[Showcase details, recovery and driving checklist](docs/beta.md) · [Project data and credits](app/sample-data/showcases/README.md)

## Make your own track

1. Choose **Open editable copy** for a showcase, **Open starter track** for a bare road, or **Testing Area** for a short practice project. An editable copy gets its own installation.
2. Paint in **Plan** and fly through your work in [Driver view](docs/driver-view.md). Both views edit the same painting and share undo history.
3. **Save** or Ctrl+S updates the current named draft. **Save As** creates another draft on the same route. Save manually before closing.
4. Use **Build & Install** to build the saved revision. Inspect the file list, close ACR and install. A later installation on that route updates its existing stage.

[Quick Drive](https://github.com/generaljudas/acr-quick-drive/releases) is optional. To manage installed stages, extract the [Stage Manager ZIP](https://github.com/generaljudas/contour-track-painter/releases/download/v0.3.0-beta.6/Contour-Stage-Manager-1.0.0-preview.7-windows.zip) and run **Register with Quick Drive.cmd**. Its **Installed stages...** manager can uninstall and restore eligible LiDAR stages when a compatible Contour stage-management service is registered. [Setup, controls and troubleshooting](docs/getting-started.md)

Use **Loading photo** in the inspector to choose a picture for a LiDAR draft. Save the draft, then build and install it to see the picture when the local stage loads in ACR. [Loading photo guide](docs/loading-screens.md)

## Paint together

Contributors start from one shared LiDAR track and export separate `.contour.json` drafts. In **Share & Combine**, choose the draft whose scenery and track settings you want to keep as the **target**. The **source** adds placements missing from the target. If both contain the same shrub with different edits, the target's shrub wins automatically. Review the counts once and click **Blend into target & save**. [Team workflow](docs/collaboration.md)

This is file-based collaboration. Live editing, multiplayer and online leaderboards are future work.

## Stage dressing

New full LiDAR routes start on **Automatic**. Use **Stage dressing → Show dressing** to inspect spectator positions, reactions, tape, marshals and signs in Plan or Driver view before building. After painting, click **Refresh** to check your edits. Compatible small changes can keep the installed layout and reuse untouched scenery. [Stage dressing options](docs/getting-started.md#stage-dressing)

## Autofill

On a full LiDAR route, choose **Greece Style Fill** under **Autofill** and click **Apply fill**. This paints editable foliage across the survey. Your background and road texture width stay as you set them. Save your draft before building. [Hafren survey, placement and softening method](docs/research-greece-fill.md)

## 360° backgrounds

In the inspector, **360° background** defaults to **Desert Dunes Fill** on new LiDAR routes. Choose **No added background** to leave the survey as it is.

**Build & Install** automatically blends the gravel into soil that continues onto the dunes, even on a bare route. New routes start at **5.5 m** per side, the setting used on [the Hafren ground study](docs/continuous-ground.md#hafren-ridge-crowd-and-dirt-lab). Older dune projects pick up the new surface on rebuild and keep their saved width. The driving width stays the same. Choose **Dense** for the crowd spacing used in that study. The layout adapts to your route.

Use **Save**, then **Build & Install** to view it in ACR. The background and Greece ground use resources from your own game installation. The distant scenery is visual-only and has no collision. The latest smoothing and performance on other routes still need driving checks.

## Current limits

- **Windows x64**, .NET Framework 4.8, WebView2 Runtime and **Steam ACR build 26756580**. Downloads are unsigned tester builds.
- Survey review accepts matching projected-metre ground GeoTIFFs and one LAS or LAZ cloud. Stage creation requires usable ground. [Supported inputs](docs/survey-review.md#what-opens). [Roadmap](docs/roadmap.md)
- New routes start with **Road texture width** set to **5.5 m of extra visible gravel per side**. You can change or turn off the extension in the inspector. The survey sets the physical driving width.
- The four Welsh starter roads range from 5.36 km to 12.77 km and include their prepared routes. Full driving assessment remains open. [Starter survey and road credits](app/sample-data/starter-roads/README.md)
- The included Gold Hill Road sample uses approximately 110 m of paintable road. A tester said it looked good and loaded quickly. The short sample still builds a roughly 273 MB donor world. [Sample data and credits](app/sample-data/README.md)
- Imported tracks use Wales gameplay and an Elatia gravel road. Selecting **Desert Dunes Fill** also applies Greece-style ground and pebble materials. With no background, the standard Wales ground remains. The asset library offers **This ecosystem** and **All installed** for the wider catalog. Additional meshes and materials require in-game checks. Snow and other environment presets remain future work.
- Independent Windows setup and full-route driving checks are still open. [Beta checks](docs/beta.md)

## How it works

A C# desktop host embeds the painting UI and communicates privately with a Python worker. Builds freeze a draft, cache compatible terrain and group repeated plants into native shared-mesh components. Installation applies only the reviewed plan and tracks file ownership.

Contour reads assets from the owner's game installation. Shared files carry derived survey terrain, road and placement edits. Check the survey terms and retain the credits before sharing. [Licensing and distribution status](docs/licensing.md)

## Learn more or contribute

- [Setup and first track](docs/getting-started.md) · [Team painting](docs/collaboration.md)
- [Beta checks](docs/beta.md) · [Input limits](app/LIDAR-ALPHA.md)
- [Architecture and code map](docs/architecture.md) · [Developer build and tests](docs/development.md) · [Automation API](app/AUTOMATION.md)
- [Performance design](app/FOLIAGE-PACKAGING.md) · [Roadmap](docs/roadmap.md)
- [Contributing](CONTRIBUTING.md) · [Coding agent guide](AGENTS.md) · [Licensing](docs/licensing.md) · [Source provenance](docs/source-provenance.md)

Contour's original code and documentation are open source under the MIT License. The native engine, decoder, survey data and bundled dependencies retain their own terms. [MIT License](LICENSE) · [Component licenses and credits](docs/licensing.md)

Contour is an independent, unofficial project. Each creator needs their own copy of Assetto Corsa Rally to build and drive stages.
