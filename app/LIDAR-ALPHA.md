# New LiDAR tracks: alpha workflow and handoff

## User workflow

1. Open **New Track** in the desktop app and choose a LiDAR-derived bare-earth ground GeoTIFF. LiDAR is required. Confirm its source and metre elevation units.
2. Mark the road with points on the elevation preview. Choose its width and either **Quick test patch** or **Full marked route**. Contour samples the actual elevations and creates a new independent project. It does not identify roads automatically.
3. Paint with the supported assets. **Save Draft** keeps a manual checkpoint. **Build & Install** freezes a saved snapshot, cooks the world and groups vegetation into native instances. You can keep painting during the build.
4. With ACR closed, review the install and click **Install this draft**. This approves its exact plan. First installation adds a Forward track to the Wales menu while preserving existing entries. Subsequent iterations reuse unchanged terrain and menu files. Test in offline Free Practice.

**Contour Quick Test - LiDAR** is a local starter project following a real short section of Route de Turini in a 0.5 m IGN LiDAR HD terrain tile. Its paint area is approximately 20 yards, with about 40 m of measured approach and runoff on each side. Dashed lines mark the editable test area. A timed ACR stage still needs the surrounding start/finish setup; this is not a literal 20-yard total world. The original road is paved; the alpha applies its supported gravel appearance. This new adaptation still needs a drive.

Starter provenance: IGN LiDAR HD MNT, Licence Ouverte/Open Licence Etalab 2.0; route alignment © OpenStreetMap contributors, ODbL, way 355771193. The copied local example raster is `local/example-lidar/Contour-Quick-Test-IGN.tif` (262,657 bytes, SHA-256 `3a4fdcabda35e726cab4609b3c93db94a596b2b3ab1e99dc88f3cca5a8fef05e`). The original source metadata identifies Lambert-93/IGN69 metre coordinates. The road totals 98.52 m in 3D; sampled maximum longitudinal grade is about 8.3%. Original source links and credits are retained in the project registry.

## Supported input and content

The first importer accepts north-up, single-band, projected-metre ground-elevation GeoTIFFs, at most 64 million pixels and 10 m pixel spacing. Raw LAS/LAZ must first be converted to a ground DTM. Geographic degree grids, rotated grids, feet and missing ground samples across the chosen corridor are rejected. A file extension cannot establish LiDAR provenance; the source declaration is required, and the original file hash is recorded. Derived road/sample data are saved independently of the original file. Keep the original GeoTIFF for future wider re-imports.

Full marked routes require at least 80 measured metres. Quick tests require 98.288 horizontal metres: 40 m approach, 18.288 m paint area and 40 m runoff. Station limits are mapped to actual 3D road distance on slopes. The current terrain corridor extends approximately 16 m to either side of the centreline. It does not import an entire regional terrain tile as a surrounding world.

The asset library includes the installed mesh and ground-material catalog. **This ecosystem** filters it to assets referenced by the Wales world and cells plus the two previously tested plants. Additional assets and terrain strokes can be built, but require in-game validation; static instances do not automatically provide collision or animation. Far-away scenery remains unavailable for imported tracks. Road texture extension remains supported.

## Why Wales, and why one ground style?

Wales/Hafren is the gameplay and menu host used by the current ACR adapter. Its streaming, collision integration, start/finish sequences and menu schema are the supported donor. That does not dictate the scenery's country or colour: this alpha explicitly uses Elatia gravel, roadside and ground materials, as used in the working Ajo experiments. Visual road width and physical road width are separate controls. Snow, mud and desert are not implemented as complete, tested environment presets. They would also need compatible physical surfaces, material dependencies and lighting validation; changing a UI colour would not implement them.

## Performance and file policy

Repeated plants reference original static meshes through native HISM components. They are spatially grouped, retain serialized bounds and streaming links, and are never silently expanded into repeated full-detail procedural geometry. Unsupported paths stop before an expensive build. Imported stages begin without the authored Ajo baseline. Donor stock scenery is disabled; only the required gameplay sequence cells are restored.

The first road/collision/gameplay world is cached using its road fingerprint, game build, writer version, private level and palette. Painting iterations reuse that checked cache and create a separate overlay. Installation retains byte-identical terrain and unchanged menu providers. New worlds have unique private identifiers, so one user's new track does not overwrite Ajo or another imported project.

On this PC, a real cached 0.5 m terrain tile produced a 307,414,277-byte world/painting/menu build with two native asset probes. Initial world+painting cooking took 24.65 s. A cached width-adjusted build plus install-plan validation took 5.22 s and totaled 346,842,906 bytes. These are local pipeline measurements, not ACR load times or FPS. The stock-derived world has a fixed package cost even when the painting section is tiny.

## Evidence and remaining gates

Package checks cover generated road, physics, native gameplay, exact painted IDs/transforms, HISM bounds, streaming paths, hard imports and archive readback. Width changes preserve the driving section and terrain area. Menu readback preserves existing row order and payloads; identical registration creates no duplicates. Isolated installer tests exercise first installation, terrain/menu reuse, replacement, rollback and stale-menu rejection without writing the real game folders.

The desktop walkthrough imported the example file through the native picker, displayed its terrain preview, opened the prepared short project, painted 10 Low boxthorns and 14 High Grass placements, saved a draft and built through the normal workflow. The cached native cook took 1.85 s, before menu and install-plan work. Workflow `78d6de9e96384b88ae56366f0f113ea8` then recorded exact-plan approval `bf8cbf9d85786ede` and successful installation of the 307,420,433-byte example. Its installation receipt is verified. The test is registered in Wales as Contour Quick Test - LiDAR (Forward). The assistant stopped at the ready-to-install screen; the subsequent installation was observed through the app's workflow/receipt.

The imported-world path still requires an actual offline drive for loading, spawn/timing behavior, road quality, grass interaction, lighting, streaming and FPS. Ajo's good performance and fixed grass stretching are evidence for that driven stage and representation, not a guarantee for every terrain, density or machine. No ACR launch or drive was performed by the assistant in this implementation turn.

This is integrated into the existing local authoring setup. It is not yet a self-contained distributable for another PC: the ACR writer/toolchain and Python dependencies still come from the configured Stage Lab/Workshop environment. Release packaging must bundle/pin permitted code dependencies, discover installed game content, retain geographic attribution, and pass a clean-machine install/drive/rollback test. Do not distribute proprietary game assets or pre-cooked game packages.

## Automation contracts

- `source.inspect {path}` returns projection/resolution/hash metadata and an elevation-preview data URL.
- `stage.create {path,name,route_pixels,width_m,mode,lidar_confirmed:true}` creates the registry and derived road, returning `{stage,info}`. Route points are full-raster pixel centres. `mode` is `test` or `full`.
- `stage.list`, `stage.geometry`, `project.get`, `project.paint`, `draft.create`, `workflow.start`, `workflow.status` and `workflow.install` operate on the new `lidar-…` identifier through the same API as existing stages.
- `asset.ecosystem` lists catalog assets referenced by Wales and the tested imported plants; `test_window` constrains painting only for explicitly cropped imported tracks. Source input is read-only, and creation/building never installs.
- `workflow.install` still requires the exact returned plan ID and ACR closed. New registration explicitly reports changed menu tables; repeated unchanged registration skips menu installation.

Implementation: `lidar_import.py`, `imported_track.py`, `new_stage_cook.py`, `new_stage_menu.py`, `new_stage_install.py`; integration through project/build/workflow APIs and the native file picker. Existing Ajo and Switzerland build paths are retained.
