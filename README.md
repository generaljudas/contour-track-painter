# Contour Track Painter

**Paint a rally track around a real surveyed road.** Choose one of five prepared LiDAR routes, try the short Gold Hill sample, or bring your own LiDAR ground scan. Contour builds your saved painting into a stage for Assetto Corsa Rally (ACR).

**Windows tester preview 0.2.0-preview.19.** The portable package includes the authoring engine and its runtimes. First-run setup finds your Steam ACR installation and keeps projects in a separate workspace. An independent clean PC test remains pending.

Extract the complete preview ZIP, open **Contour.exe**, then confirm the game and workspace folders. Contour offers Microsoft's official download if the required WebView2 Runtime is missing. [Setup and first track](docs/getting-started.md)

## Your first track

1. Open **New Track** and choose a starter under **Ready-to-paint rally tracks**. The road is already marked. For your own compatible GeoTIFF, mark the road and choose a **Full marked route** or a **Quick test patch** with 20 yards of painting area and surveyed approach and runoff.
2. Pick an asset in the library and paint scenery or terrain materials in **Plan**. Use WASD, pan and zoom to move along the road. **Driver view** gives a road-level schematic.
3. **Save** or Ctrl+S updates the named **Current draft**. **Save As…** or Ctrl+Shift+S creates another. The **LiDAR route** selector takes you back to the surveyed road, and **Drafts** opens or manages its individual paintings.
4. Open **Build & Install**, build your saved draft, review the files and install with ACR closed. Install again after building another revision to update that route's stage.
5. Drive in local Free Practice through ACR's Wales menu, or select the installed stage and a car in the separate Quick Drive app. [ACR Quick Drive](https://github.com/generaljudas/acr-quick-drive)

Quick Drive's **Installed stages...** manager can uninstall supported Contour LiDAR stages while keeping your projects and drafts. **Recovery copies...** can restore eligible tracks. [Setup, controls and troubleshooting](docs/getting-started.md)

## Paint together

Contributors start from one shared LiDAR track and export separate `.contour.json` drafts. In **Share & Combine**, choose a target file and a source file, review the changes, then blend. Contour checks the track and starting painting, asks you to resolve conflicting edits, and keeps recovery drafts. Export the combined painting to share it or use it in another blend. [Team workflow](docs/collaboration.md)

This is file-based collaboration. Live editing, multiplayer and online leaderboards are future work.

## 360° backgrounds

The inspector's **360° background** offers **Wales · rolling hills**, **Elatia · dry mountains** and **Loutraki · rugged mountains**. Contour fits distant land around the entire LiDAR track and joins it to the survey edge. New tracks start with Wales hills. Saved drafts keep the chosen setting. Select **No added background** to remove it on the next build.

Use **Save**, then **Build & Install** to view it in ACR. The background uses shapes and materials from your own game installation. It is visual scenery without collision and appears in the cooked stage. A tester visually accepted the Wales surround on Gold Hill. Elatia and Loutraki appearance, longer-route transitions and performance still need driving tests.

## Current limits

- **Windows x64**, .NET Framework 4.8, WebView2 Runtime and **Steam ACR build 26756580**. Downloads are unsigned tester builds.
- Custom imports currently use **north-up, single-band, projected-metre LiDAR ground GeoTIFFs**. A bare-earth scan gives Contour elevations and you mark the road. Convert LAS/LAZ to a compatible ground GeoTIFF first. Broader LiDAR file support and assisted road marking are future goals. [Roadmap](docs/roadmap.md)
- The five Welsh starter roads range from 5.36 km to 12.77 km and include their prepared routes. Full driving assessment remains open. [Starter survey and road credits](app/sample-data/starter-roads/README.md)
- The included Gold Hill Road sample uses approximately 110 m of paintable road. A tester said it looked good and loaded quickly. The short sample still builds a roughly 273 MB donor world. [Sample data and credits](app/sample-data/README.md)
- Imported tracks use Wales gameplay, an Elatia gravel road and automatically blended Wales ground outside the road. The asset library offers **This ecosystem** for assets referenced by the Wales stage plus two previously tested plants, and **All installed** for the wider catalog. Additional meshes and materials require in-game checks. Snow and other environment presets remain future work.
- Package checks, in-game results and pending tests are recorded separately. [Preview validation](docs/preview-0.2.md)

## How it works

A C# desktop host embeds the painting UI and communicates privately with a Python worker. Builds freeze a draft, cache compatible terrain and group repeated plants into native shared-mesh components. Installation applies only the reviewed plan and tracks file ownership.

Contour reads assets from the owner's game installation. Shared files carry derived survey terrain, road and placement edits. Check the survey terms and retain the credits before sharing. [Licensing and distribution status](docs/licensing.md)

## Learn more or contribute

- [Setup and first track](docs/getting-started.md) · [Team painting](docs/collaboration.md)
- [Preview validation](docs/preview-0.2.md) · [Input limits](app/LIDAR-ALPHA.md)
- [Architecture and code map](docs/architecture.md) · [Developer build and tests](docs/development.md) · [Automation API](app/AUTOMATION.md)
- [Performance design](app/FOLIAGE-PACKAGING.md) · [Roadmap](docs/roadmap.md)
- [Contributing](CONTRIBUTING.md) · [Coding agent guide](AGENTS.md) · [Licensing](docs/licensing.md) · [Source provenance](docs/source-provenance.md)

Contour is an independent, unofficial project. Each creator needs their own copy of Assetto Corsa Rally to build and drive stages.
