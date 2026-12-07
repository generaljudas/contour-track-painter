# Setup and first track

Use the complete **Contour 0.2.0-preview.14 Windows ZIP** supplied for testing. A GitHub source ZIP is not the application package.

## First run

1. Extract the entire ZIP to a normal local folder. Open **Contour.exe** inside it.
2. Confirm the Steam Assetto Corsa Rally folder. This preview supports build **26756580**; another build is refused because its native asset layout is unverified.
3. Choose a separate, writable workspace for projects, drafts and builds. Keep it outside the app and game folders. Setup requires at least 2 GiB and 10% of the drive free; full-route builds need more.
4. Choose **Check setup & open Contour**. Setup checks paths and stores preferences under `%LOCALAPPDATA%\ContourTrackPainter`; it does not modify game files.

Python, NumPy, SciPy, Pillow, Node, the reader/writer and decoder are bundled. ChatGPT, Git, an SDK and the development drives are unnecessary. Windows x64 with .NET Framework 4.8 and **Microsoft Edge WebView2 Runtime** is required. If WebView2 is absent, Contour offers Microsoft's official download page; install it and reopen the app. This prerequisite still needs verification on an independent clean Windows machine.

Open **Open setup.cmd** beside Contour.exe to change folders. To update, extract the new app into a different folder and select the same workspace. Keep that workspace; never replace newer projects with an old package's data. Existing development paintings are not automatically migrated.

## Create and test a track

**What the track selector shows:** the selector above the painting canvas lists paintable Contour projects in your chosen workspace. It does not scan ACR or Quick Drive for installed stages. An installed stage can only be edited when its matching Contour source project is also present. A portable `.contour.json` file carries the surveyed ground, road and painting baseline needed to open a shared project; use **Share & Combine → Export or open one draft → Open a draft file** to add one to your workspace. Opening a project does not install or change the game stage.

1. Choose **New Track → Try the included sample** to begin with Gold Hill Road, or open a teammate's file through [Share & Combine](collaboration.md).
2. To make your own track instead, select a north-up, single-band LiDAR-derived ground GeoTIFF in projected metre coordinates and elevation units. Preserve its source terms and credits. LAS/LAZ need conversion first.
3. For your own track, mark the road on the elevation preview and choose physical width. Select **Quick test patch** or **Full marked route**. The app samples the ground; you identify the road.
4. Use **This ecosystem** for assets referenced by the Wales stage, or **All installed** to browse the larger catalog. Paint with your chosen asset; adjust radius, density, randomness and scale. Navigate with WASD. Additional meshes and materials require in-game checks; painted meshes do not automatically gain collision or animation.
5. Choose **Save Draft / Ctrl+S**, enter a name, and select **Save named draft**. In **Drafts** you can also rename an existing draft without changing its painting. Saving is manual. Closing or switching with unsaved changes warns before discard. A build freezes a checkpoint and lets you name it.
6. Open **Build & Install**. The current draft and any earlier built or installed draft are identified separately. Choose **Build current draft** to build the saved version you are viewing, or save and build if you have unsaved changes. Review the resulting draft, destination and proposed files. Close ACR and approve the exact plan through **Install this draft**. Approval does not carry over to a changed plan.
7. Test under offline Free Practice. Inspect contact, timing/finish/reset, materials, vegetation interaction, lighting, streaming and FPS. Restore through the managed installer when needed.

The included sample uses a short measured section of Gold Hill Road, Colorado. Its entire length is available for painting. [Data sources and attribution](../sample-data/README.md). The first build still uses a roughly 273 MB donor world. One local tester reported it looked good and loaded quickly; an independent PC test and measured load time remain open.

Finding a good route and preparing its LiDAR ground is a separate, unfinished part of the product. The current process and the proposed starter-road library are described in [Starting from a rally road](starter-road-workflow.md).

## Limits and troubleshooting

- **Different game build:** wait for a compatible release; do not bypass the check.
- **Worker missing / cannot open:** extract the complete folder, including `runtime`, `engine`, `ui` and DLLs. Do not run the executable inside the ZIP or copy it alone.
- **Build/install errors:** retain the workspace's `native-errors.log`, build report and reviewed plan. Do not delete unknown mods to force installation. Directory-linked game mods require explicit ownership/safety setup; they are not silently adopted.
- **Physical versus visual width:** physical width is chosen at route creation. **Road texture width** extends appearance by up to 12 m per side; it does not widen driving geometry.
- **Themes and assets:** Wales supplies the gameplay template and Elatia the gravel/ground appearance. The ecosystem filter identifies direct references, not a guarantee that every asset behaves correctly when painted. Snow and other environmental systems remain unfinished.

The package has been tested using isolated profiles and installation fixtures on the development PC. The imported world still needs a drive and an independent fresh-machine test. [Validation evidence](preview-0.2.md) · [Input limits](../app/LIDAR-ALPHA.md)

Drafts can be renamed or moved to **Deleted drafts** from the Drafts window. Restore a deleted draft there at any time; deleting it does not change the painting on screen or an installed track.

For precise placement, set **Radius** to 1 m and **Density** (or the selected asset’s density/coverage) to 1, then click once on surveyed ground to place one asset at the cursor. Each click makes one placement; Shift-click also stamps one item at other brush settings.

The placement sliders are shared across assets. Switching assets keeps the radius, density, randomness and scale you selected.

Use the **Dropper** tool (I) in Plan view and click an existing or painted object to select its asset. Contour returns to your previous Paint or Erase tool. In **Drafts**, choose **Update current draft** or **Overwrite** on another saved draft; its earlier contents remain recoverable under Deleted drafts.
