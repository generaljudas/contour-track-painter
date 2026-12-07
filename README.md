# Contour Track Painter

**Bring a LiDAR ground scan, mark a road, and paint a rally track around it.** Contour helps ACR owners shape a track's surroundings and test their changes in Assetto Corsa Rally.

**Status: Windows tester preview (0.2.0-preview.14).** The portable package includes the authoring engine, Python, Node and image/scientific dependencies. First-run setup finds your Steam ACR installation and keeps projects in a separate workspace. No ChatGPT, Python installation, Git or development checkout is needed to use the package. An independent clean-PC test remains pending; this is not yet a public stable release.

**To start:** extract the complete preview ZIP, open **Contour.exe**, confirm the game and workspace folders, then choose **New Track → Try the included sample**. You can also import your own ground scan or choose **Share & Combine**. Microsoft Edge WebView2 Runtime is required; Contour offers Microsoft's official download if it is missing. [Setup and first track](docs/getting-started.md)

## The intended loop

1. **New Track:** open a supported LiDAR-derived ground GeoTIFF and mark the road.
2. **Paint:** adjust brush size, density and randomness; move around with WASD.
3. **Save Draft:** use the button or Ctrl+S, name your draft and save. Existing drafts can be renamed. Saving is manual.
4. **Build & Install:** build a frozen draft, review the file changes, then install with ACR closed.
5. **Drive, edit, repeat.** Quick test mode provides roughly 20 yards to paint, with measured approach and runoff.

[ACR Quick Drive](https://github.com/generaljudas/acr-quick-drive) is the separate launcher for installed tracks.

## Paint together

Contributors start from one shared LiDAR track and export separate `.contour.json` drafts. In **Share & Combine**, choose a target file and a source file, review the changes, then blend. The combined painting is saved locally; export it to share or blend another file. Contour checks the track and starting painting, asks you to resolve conflicting edits, and keeps recovery drafts. [Team workflow](docs/collaboration.md)

This is file-based collaboration. Live editing, multiplayer and online leaderboards are future work.

## Current limits

- **Windows x64**, .NET Framework 4.8, WebView2 Runtime and **Steam ACR build 26756580**. Downloads are unsigned tester builds.
- **North-up, single-band, projected-metre LiDAR ground GeoTIFFs.** LAS/LAZ need conversion first; you mark the road.
- The included Gold Hill Road sample uses approximately 110 m of real road; the whole section is available for painting. A tester said it looked good and loaded quickly; it still builds a roughly 273 MB donor world and load time has not been measured. [Sample data and credits](app/sample-data/README.md)
- Imported tracks use Wales gameplay with Elatia gravel/ground. The asset library offers **This ecosystem**, drawn from assets referenced by the Wales stage plus the two tested plants, and **All installed** for the wider catalog. Newly enabled meshes and materials require in-game verification; meshes are visual instances and do not automatically add collision or animated behavior. Snow and other environmental systems remain unfinished.
- A diagnostic collision fix reached the service park with the blended test track; grass appeared, but the chosen ground was too steep to drive along. A fresh source cook matched the tested collision payload. A suitable route and the packaged build still need a complete driving test.
- Multi-file collaboration passed an isolated packaged-app test; an independent community pilot and clean Windows setup test remain.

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
