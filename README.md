<img src="app/Contour.png" alt="Contour Track Painter icon" width="96" height="96">

# Contour Track Painter

**Hafren Ridge – Greece Soft Fill 115%.** Try the widened stage with the 360° dune fill, Wales start and finish gantries, and rally control signs. Open the shared draft in Contour, save it and use **Build & Install** with ACR closed. [Download the Hafren project](https://github.com/generaljudas/contour-track-painter/releases/download/v0.2.0-preview.35/Hafren-Ridge-Greece-Soft-Fill-115.zip)

**Paint a gravel rally stage on a real surveyed road.** Start with one of four prepared Welsh LiDAR routes or the short Gold Hill Practice Area, then drive your stage in Assetto Corsa Rally (ACR). This preview builds gravel stages only. Paved surfaces are currently unsupported.

**In a future release, you'll be able to paint ANY LiDAR track.** Bring your own survey, choose a road and paint it in the desktop editor. [LiDAR roadmap](docs/roadmap.md#future-goal-full-lidar-file-support)

**Public Windows preview 0.2.0-preview.35.** Download the portable app, extract the entire ZIP and open **Contour.exe**. You need your own Steam copy of ACR. [Download the Windows ZIP](https://github.com/generaljudas/contour-track-painter/releases/download/v0.2.0-preview.35/Contour-0.2.0-preview.35-windows.zip) � [Release notes and SHA-256](https://github.com/generaljudas/contour-track-painter/releases/tag/v0.2.0-preview.35)

First-run setup finds your Steam installation and asks where to keep projects and builds. Contour offers Microsoft's download if the required WebView2 Runtime is missing. [Setup and first track](docs/getting-started.md)

Already using Contour? Save and close it, extract the new ZIP into a separate folder, and open it with your existing workspace to keep your projects and drafts. [Update instructions](docs/getting-started.md#update-from-a-previous-preview)

Preview 29 fixes dark rendering for seven tested grass assets, aligns three wide grass variants with the local ground slope, and adds tested/untested and fine-detail asset filters. Existing drafts are preserved; rebuild and install a stage to apply these changes. [Preview validation and limits](docs/preview-0.2.md)

Preview 31 builds the Greece-style ground, pebble materials and distant terrain used for the Hafren research stage directly from the shared painting. The latest distant-terrain treatment still needs an in-game assessment. Large projects can require substantial memory and time; no universal capacity is guaranteed. [Greece fill research](docs/research-greece-fill.md)

## Your first track

1. Open **New Track** and choose a starter under **Ready-to-paint rally tracks**. The road is already marked. Choose **Testing Area** to open the short Practice Area.
2. Pick an asset in the library and paint scenery or terrain materials in **Plan**. Use WASD, pan and zoom to move along the road. **Driver view** gives a road-level schematic.
3. **Save** or Ctrl+S updates the named **Current draft**. **Save As.** or Ctrl+Shift+S creates another. **Drafts** lists saved paintings across your routes; choose one to open it directly.
4. Open **Build & Install**, build your saved draft, review the files and install with ACR closed. Install again after building another revision to update that route's stage.
5. Drive in local Free Practice through ACR's Wales menu, or select the installed stage and a car in the separate Quick Drive app. [ACR Quick Drive](https://github.com/generaljudas/acr-quick-drive)

Quick Drive is optional. Its **Installed stages...** manager can uninstall and restore eligible LiDAR stages when a compatible Contour stage-management service is registered. [Setup, controls and troubleshooting](docs/getting-started.md)

## Paint together

Contributors start from one shared LiDAR track and export separate `.contour.json` drafts. In **Share & Combine**, choose the draft whose scenery and track settings you want to keep as the **target**. The **source** adds placements missing from the target. If both contain the same shrub with different edits, the target's shrub wins automatically. Review the counts once and click **Blend into target & save**. [Team workflow](docs/collaboration.md)

This is file-based collaboration. Live editing, multiplayer and online leaderboards are future work.

## Autofill

On a full LiDAR route, choose **Greece Style Fill** under **Autofill** and click **Apply fill**. The fill uses the Hafren research recipe to paint foliage across the surveyed ground and select **Desert Dunes Fill**. You can adjust the result with the normal painting tools. Save your draft before building. [Hafren survey, placement and softening method](docs/research-greece-fill.md)

## 360� backgrounds

The inspector's **360° background** offers **Desert Dunes Fill** and **No added background**. Contour joins the landscape to the surveyed terrain. Existing 360° selections use the upgraded fill on the next build.

Use **Save**, then **Build & Install** to view it in ACR. The background and Greece ground use resources from your own game installation. The distant scenery is visual-only and has no collision. The latest smoothing and performance on other routes still need driving checks.

## Current limits

- **Windows x64**, .NET Framework 4.8, WebView2 Runtime and **Steam ACR build 26756580**. Downloads are unsigned tester builds.
- Custom LiDAR import is unavailable in the tester UI while road marking is being improved. Existing LiDAR projects can still be opened and painted. [Roadmap](docs/roadmap.md)
- New routes start with **Road texture width** set to **5.5 m of extra visible gravel per side**. You can change or turn off the extension in the inspector. The survey sets the physical driving width.
- The four Welsh starter roads range from 5.36 km to 12.77 km and include their prepared routes. Full driving assessment remains open. [Starter survey and road credits](app/sample-data/starter-roads/README.md)
- The included Gold Hill Road sample uses approximately 110 m of paintable road. A tester said it looked good and loaded quickly. The short sample still builds a roughly 273 MB donor world. [Sample data and credits](app/sample-data/README.md)
- Imported tracks use Wales gameplay and an Elatia gravel road. Selecting **Desert Dunes Fill** also applies Greece-style ground and pebble materials. With no background, the standard Wales ground remains. The asset library offers **This ecosystem** and **All installed** for the wider catalog. Additional meshes and materials require in-game checks. Snow and other environment presets remain future work.
- Independent Windows setup and full-route driving checks are still open. [Preview validation](docs/preview-0.2.md)

## How it works

A C# desktop host embeds the painting UI and communicates privately with a Python worker. Builds freeze a draft, cache compatible terrain and group repeated plants into native shared-mesh components. Installation applies only the reviewed plan and tracks file ownership.

Contour reads assets from the owner's game installation. Shared files carry derived survey terrain, road and placement edits. Check the survey terms and retain the credits before sharing. [Licensing and distribution status](docs/licensing.md)

## Learn more or contribute

- [Setup and first track](docs/getting-started.md) � [Team painting](docs/collaboration.md)
- [Preview validation](docs/preview-0.2.md) � [Input limits](app/LIDAR-ALPHA.md)
- [Architecture and code map](docs/architecture.md) � [Developer build and tests](docs/development.md) � [Automation API](app/AUTOMATION.md)
- [Performance design](app/FOLIAGE-PACKAGING.md) � [Roadmap](docs/roadmap.md)
- [Contributing](CONTRIBUTING.md) � [Coding agent guide](AGENTS.md) � [Licensing](docs/licensing.md) � [Source provenance](docs/source-provenance.md)

Contour's original code and documentation are open source under the MIT License. The native engine, decoder, survey data and bundled dependencies retain their own terms. [MIT License](LICENSE) � [Component licenses and credits](docs/licensing.md)

Contour is an independent, unofficial project. Each creator needs their own copy of Assetto Corsa Rally to build and drive stages.
