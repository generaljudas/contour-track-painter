# Contour 0.2 tester preview

Evidence recorded on 6 December 2026. This is a private Windows tester build, not a stable public release.

## Implemented

- Portable Python 3.12, NumPy 2.3.5, SciPy 1.16.3, Pillow 13.0.0, Node 24.22.3, pinned native reader/writer and checksum-verified WASM decoder.
- Native first-run Steam/game-build and workspace validation; preferences and projects outside replaceable app files.
- Manual saving and target/source draft blending.
- An included Gold Hill Road survey excerpt, ready to open as an independent painting project without importing a file. [Source credits](../sample-data/README.md)
- Shared project/terrain identity checks, three-way conflict review, idempotent acceptance, stale-save rejection and recovery checkpoints/transaction journal.
- No runtime Git, external source checkout, developer catalog cache or private USMAP requirement.

## Validation scope

The 42 regression tests pass on the development PC. Tests cover setup, bundled startup, import/build/install guards, steep cross-slope reporting, draft conflicts and renaming, numeric JSON roundtrips, independent contributions, baseline rejection, repeated imports and interrupted combine recovery.

The portable smoke workflow uses the real IGN ground-raster example as user input, with development environment variables removed and only bundled Python/Node on the tool path. It imports a route, exchanges painting between two isolated workspaces and combines shrubs plus grass. The native cook produces nine files totaling about 307 MB and verifies managed installation/restore **in a generated Steam fixture**. Installed stock resources are read only. This does not authorize or perform a new installation in the real game.

Desktop testing on the development PC covered first-run setup, a short LiDAR route, separate boxthorn and grass draft files, target/source selection and a saved 139-placement blend (94 + 45). A recovery checkpoint preserved the prior target, and the original active painting was untouched. The packaged worker then built the 20-yard patch and prepared a 9-file, 307 MB installation plan while preserving an older Contour menu trio as a hashed external input. That build/preparation step changed no game files. Package assembly runs bundled dependency/version and API-startup checks. Each ZIP includes payload hashes and a SHA-256 sidecar.

Two initially installed LiDAR worlds stalled on Loading. A controlled version retaining the original donor collision reached the service park; a subsequent version cleared the one overlapping donor mesh and also loaded. The tester reported the car was on the road and grass appeared, but the severe camber prevented driving down it. The road data reaches about 49 degrees of cross slope between wheel positions. Shrub visibility, a complete drive and other runtime behavior remain unconfirmed. A fresh isolated source cook reproduced the successful collision payload byte for byte; it has not itself been driven. The short painting window still brings a roughly 273 MB donor world.

The included Gold Hill Road sample was built from the packaged worker with two test plants and installed after review. Quick Drive confirmed the correct service park. The tester reported that the sample looked good and loaded quickly on this PC; no instrumented load-time measurement or independent PC test was performed. The included sample opens blank for new projects.

An experimental fresh-ground build for the same short road removed all painted objects and baked a visual-only atlas from four textures in the owner's installed WalesShared assets: gravel on soil, low grass, mossy ground and coarse rocks. The native cook verified identical road geometry and retained collision and timing; nine focused cook/install tests passed. After approval of exact plan `eaac363bac235023`, Quick Drive confirmed the new stage and Xsara at the service park. The tester described it as **“Better starting ground.”** This is one visual pilot, not an app-wide default, a complete drive or a performance result. The prior game-file version has a verified rollback copy, and the saved painting drafts were not edited.

## Release gates still open

- An independent clean Windows PC: .NET/WebView2 prerequisite handling, spaces/non-ASCII paths, import, sharing, build, install, update and restore through normal app controls.
- A real multi-file team pilot, including conflicts and recovery.
- Drive a suitable marked route and check contact, both blended asset types, timing/reset/finish, lighting, streaming and FPS.
- Complete public-release licensing/corresponding-source review and signing/distribution decisions.
- Broader scenery assets, enforced assignments and visual conflict previews.

Ajo 91_P's earlier accepted driving result remains separate evidence. It does not replace the imported-world drive or establish a frame-time budget.
