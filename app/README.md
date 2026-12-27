# Contour Track Painter

Contour makes gravel stages you can drive offline in Assetto Corsa Rally. Start with **New Track → Showcase stages**, or import a full LiDAR road or Free Draw sketch. Choose **Ecosystem → Forest Gravel** for Welsh woodland or **Desert Gravel** for a dune skyline. Save your draft before building. [Get started](../docs/getting-started.md)

## For developers

Find a workflow, its dependencies and its tests in the [engineering index](../docs/engineering.md). Check [release status](../docs/status.md) before comparing a local build with the published editor.

Start with the [developer guide](../docs/development.md) for setup, tests and Windows packaging. Use the [architecture map](../docs/architecture.md) to find the code and see how saved drafts, builds and installed stages relate.

`NativeHost.cs` hosts the editor in WebView2 and starts the Python worker. `ui/` contains the editor, New Track picker, draft workflow and sharing dialogs. `bridge.py` handles the host requests. `automation.py` exposes the same authoring and build operations for scripts. The portable runtime uses the vendored engine under `engine/`; the source repository holds the build recipes.

The editor opens official showcases, the Gold Hill practice area and existing or shared projects. Guided survey import creates independent routes. The starter catalog remains available through the API for development and test work. Each route owns its survey and geometry. Named drafts hold painted scenery and appearance settings. A build freezes the saved draft and resolves the assets from the owner's supported ACR installation. [Survey workflow](../docs/survey-review.md)

- [Automation API v1](AUTOMATION.md) covers route creation, assets, brush edits, named drafts, sharing, builds and installation.
- [LiDAR import and geometry](LIDAR-ALPHA.md) covers source requirements and the build contract.
- [Survey sample credits](sample-data/README.md) and [starter track credits](sample-data/starter-roads/README.md) identify the bundled source data.
- [Foliage packaging](FOLIAGE-PACKAGING.md) and [performance notes](PERFORMANCE.md) record earlier prepared-stage experiments and native build details. The [0.2 preview notes](../docs/preview-0.2.md) archive earlier results.
