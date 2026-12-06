# Contour Track Painter

**Bring a LiDAR ground scan, mark a road, and paint a rally track around it.** Contour helps ACR owners shape a track's surroundings and test their changes in Assetto Corsa Rally.

**Status: Windows tester preview (0.2.0-preview.1).** The portable package includes the authoring engine, Python, Node and image/scientific dependencies. First-run setup finds your Steam ACR installation and keeps projects in a separate workspace. No ChatGPT, Python installation, Git or development checkout is needed to use the package. A second-PC test and driving validation of the imported world are still pending; this is not yet a public stable release.

**To start:** extract the complete preview ZIP, open **Contour.exe**, confirm the game and workspace folders, then choose **New Track** or **Share & Combine**. Microsoft Edge WebView2 Runtime is required; Contour offers Microsoft's official download if it is missing. [Setup and first track](docs/getting-started.md)

## The intended loop

1. **New Track:** open a supported LiDAR-derived ground GeoTIFF and mark the road.
2. **Paint:** adjust brush size, density and randomness; move around with WASD.
3. **Save Draft:** use the button or Ctrl+S. Saving is manual.
4. **Build & Install:** build a frozen draft, review the file changes, then install with ACR closed.
5. **Drive, edit, repeat.** Quick test mode provides roughly 20 yards to paint, with measured approach and runoff.

[ACR Quick Drive](https://github.com/generaljudas/acr-quick-drive) is the separate launcher for installed tracks.

## Paint together

One creator shares a track through **Share & Combine**. Teammates open that same file, paint their own local copies, then export their contributions. The coordinator reviews and combines the files. Contour checks track/baseline hashes, combines independent placements, requires a choice for conflicting edits and saves a recovery checkpoint. [Team workflow](docs/collaboration.md)

This is file-based collaboration. Live editing, multiplayer and online leaderboards are future work.

## Current limits

- **Windows x64**, .NET Framework 4.8, WebView2 Runtime and **Steam ACR build 26756580**. Downloads are unsigned tester builds.
- **North-up, single-band, projected-metre LiDAR ground GeoTIFFs.** LAS/LAZ need conversion first; you mark the road.
- Imported tracks support **Low boxthorn and High Grass 01**, with Elatia gravel/ground materials and a Wales gameplay template. Trees, fences, spectators and broader environments need further support and validation.
- The imported quick-test world has passed package and isolated installation checks but **still needs an actual drive**. Ajo's previously accepted driving result validates its own configuration.
- Cross-PC collaboration and clean Windows setup need an independent tester pilot.

## How it works

A C# desktop host embeds the painting UI and communicates privately with a Python worker. Builds freeze a draft, cache compatible terrain and group repeated plants into native shared-mesh components. Installation applies only the reviewed plan and tracks file ownership.

Game assets are read from the owner's installation. They, cooked tracks, user paintings and runtime binaries are excluded from this source repository. Shared files carry derived survey terrain, road and placement edits; share them only when the survey's terms permit it. Source licensing/provenance is being finalized before a public open-source release.

## Learn more or contribute

- [Setup and first track](docs/getting-started.md) · [Team painting](docs/collaboration.md)
- [Preview validation](docs/preview-0.2.md) · [Input limits](app/LIDAR-ALPHA.md)
- [Developer build and tests](docs/development.md) · [Automation API](app/AUTOMATION.md)
- [Performance design](app/FOLIAGE-PACKAGING.md) · [Roadmap](docs/roadmap.md)
- [Contributing](CONTRIBUTING.md) · [Licensing](docs/licensing.md) · [Source provenance](docs/source-provenance.md)

Contour is an independent, unofficial project. Each creator needs their own copy of Assetto Corsa Rally to build and drive stages.
