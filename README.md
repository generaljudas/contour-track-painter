# Contour Track Painter

**Bring a LiDAR ground scan, mark a road, and paint a rally track around it.** Contour is a Windows desktop app for ACR owners who want to spend their time shaping a track's surroundings and driving their changes. Brushes place vegetation directly over surveyed terrain; the app builds and installs a saved version for testing in Assetto Corsa Rally.

**Status: local development alpha.** LiDAR import, painting, manual drafts, native vegetation builds and reviewed installation are implemented. Standalone dependency packaging and a clean-PC test are still unfinished. There is **no ready-to-use community download yet**.

## The intended loop

1. **New Track:** open a supported LiDAR-derived ground GeoTIFF and mark the road.
2. **Paint:** adjust brush size, density and randomness; move around with WASD.
3. **Save Draft:** keep your work with the button or Ctrl+S. Saving is manual.
4. **Build & Install:** build a frozen draft, review the file changes, then install with ACR closed.
5. **Drive, edit, repeat.** A short test mode provides roughly 20 yards to paint, with measured approach and runoff around it.

Quick Drive is the separate launcher for installed tracks. [ACR Quick Drive](https://github.com/generaljudas/acr-quick-drive)

## What works today

- Required ground-GeoTIFF import, route marking and independent track projects.
- Painting, erasing, undo/redo, manual checkpoints and revision-conflict checks.
- Background builds using shared native vegetation meshes and cached terrain.
- Reviewed install plans, tracked file ownership and recovery paths.
- A CLI/JSON-RPC API for automation through the same underlying workflow.

The Ajo development stage received positive driving feedback after its complete scenery conversion. The new imported quick-test world has passed package/installation checks but **still needs an actual drive**. These are different validation results.

## Current limits

The alpha accepts **north-up, single-band, projected-metre LiDAR ground GeoTIFFs**. Raw LAS/LAZ files need conversion to a ground terrain model first. You choose the road; Contour does not identify it automatically.

New imported tracks use a deliberately small palette: **Low boxthorn and High Grass 01**, with Elatia gravel/ground materials. Wales supplies the tested gameplay template. Complete snow, mud and desert presets are future work. Broader legacy asset tools do not imply support for every asset on imported tracks.

The app still needs the external authoring toolchain and configured development inputs. Group project merging, live collaboration, multiplayer and online leaderboards are planned work.

## How it works

A C# desktop host embeds the painting UI and communicates privately with a Python worker. A project stores authoring edits and source references. Builds freeze a draft, reuse compatible terrain, and group repeated plants into native shared-mesh components instead of duplicating full geometry. The installer applies only the reviewed plan.

Game assets are read from the owner's installation. They, cooked tracks, user paintings and runtime binaries are not included in this source repository. Source licensing/provenance is being finalized before a public open-source release.

## Learn more or contribute

- [Alpha setup and first track](docs/getting-started.md)
- [Supported inputs and validation evidence](app/LIDAR-ALPHA.md)
- [Developer build and tests](docs/development.md)
- [Performance design](app/FOLIAGE-PACKAGING.md) · [Automation API](app/AUTOMATION.md)
- [Roadmap](docs/roadmap.md) · [Collaboration plan](docs/collaboration.md)
- [Contributing](CONTRIBUTING.md) · [Licensing status](docs/licensing.md) · [Source provenance](docs/source-provenance.md)

Contour is an independent, unofficial project. A separate copy of Assetto Corsa Rally is required to build and drive its stages.
