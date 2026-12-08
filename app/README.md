# Contour application source

For using the desktop app, start with [Get started](../docs/getting-started.md). For changes to this directory, read [development and packaging](../docs/development.md) and [the architecture map](../docs/architecture.md).

`NativeHost.cs` hosts the editor in WebView2 and starts the Python worker. `ui/` contains the editor, New Track picker, draft workflow and sharing dialogs. `bridge.py` handles the host requests. `automation.py` exposes the same authoring and build operations for scripts. The portable runtime uses the vendored engine under `engine/`; the source repository holds the build recipes.

The desktop editor opens the Gold Hill Practice Area, five prepared Welsh LiDAR roads and existing or shared projects. It builds gravel stages only. Custom GeoTIFF route creation is available through the automation API. The road and survey belong to a route. Named drafts hold manual painting and appearance changes. A saved draft can be cooked with the supported ACR assets and game build, then installed using an exact reviewed plan with ACR closed.

- [Automation API v1](AUTOMATION.md) covers route creation, assets, brush edits, named drafts, sharing, builds and installation.
- [LiDAR import and geometry](LIDAR-ALPHA.md) covers source requirements and the build contract.
- [Survey sample credits](sample-data/README.md) and [starter track credits](sample-data/starter-roads/README.md) identify the bundled source data.
- [Foliage packaging](FOLIAGE-PACKAGING.md) and [performance notes](PERFORMANCE.md) record the earlier prepared-stage experiments and native build details. See [preview verification](../docs/preview-0.2.md) for the scope of current results.
