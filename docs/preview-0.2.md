# Contour 0.2 tester preview

Evidence recorded on 6 December 2026. This is a private Windows tester build, not a stable public release.

## Implemented

- Portable Python 3.12, NumPy 2.3.5, SciPy 1.16.3, Pillow 13.0.0, Node 24.22.3, pinned native reader/writer and checksum-verified WASM decoder.
- Native first-run Steam/game-build and workspace validation; preferences and projects outside replaceable app files.
- Manual saving and target/source draft blending.
- Shared project/terrain identity checks, three-way conflict review, idempotent acceptance, stale-save rejection and recovery checkpoints/transaction journal.
- No runtime Git, external source checkout, developer catalog cache or private USMAP requirement.

## Validation scope

The 39 regression tests pass on the development PC. Tests cover setup, bundled startup, import/build/install guards, draft conflicts, numeric JSON roundtrips, independent contributions, baseline rejection, repeated imports and interrupted combine recovery.

The portable smoke workflow uses the real IGN ground-raster example as user input, with development environment variables removed and only bundled Python/Node on the tool path. It imports a route, exchanges painting between two isolated workspaces and combines shrubs plus grass. The native cook produces nine files totaling about 307 MB and verifies managed installation/restore **in a generated Steam fixture**. Installed stock resources are read only. This does not authorize or perform a new installation in the real game.

Desktop testing on the development PC covered first-run setup, a short LiDAR route, separate boxthorn and grass draft files, target/source selection and a saved 139-placement blend (94 + 45). A recovery checkpoint preserved the prior target, and the original active painting was untouched. The packaged worker then built the 20-yard patch and prepared a 9-file, 307 MB installation plan while preserving an older Contour menu trio as a hashed external input. That build/preparation step changed no game files. Package assembly runs bundled dependency/version and API-startup checks. Each ZIP includes payload hashes and a SHA-256 sidecar.

With explicit approval, the nine files were installed and their hashes checked. Quick Drive recognized the track, accepted the Xsara/Hot Lap selection and requested native Free Practice. ACR stayed on **Loading**; the tester closed it, and Quick Drive expired without service-park confirmation. A comparison launch of the previously installed LiDAR quick test also stayed on Loading for more than 60 seconds until the tester closed it. This points to the shared imported-world path rather than the new draft blend. The installed worlds remain available for diagnosis. The short painting window still brings a roughly 273 MB donor world, so a true small-world test path is also unfinished. The imported path is not yet drive-ready.

## Release gates still open

- An independent clean Windows PC: .NET/WebView2 prerequisite handling, spaces/non-ASCII paths, import, sharing, build, install, update and restore through normal app controls.
- A real multi-file team pilot, including conflicts and recovery.
- Actual driving of the imported native world: contact, timing/reset/finish, grass interaction, lighting, streaming and FPS.
- Complete public-release licensing/corresponding-source review and signing/distribution decisions.
- Broader scenery assets, enforced assignments and visual conflict previews.

Ajo 91_P's earlier accepted driving result remains separate evidence. It does not replace the imported-world drive or establish a frame-time budget.
