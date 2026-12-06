# Contour 0.2 tester preview

Evidence recorded on 6 December 2026. This is a private Windows tester build, not a stable public release.

## Implemented

- Portable Python 3.12, NumPy 2.3.5, SciPy 1.16.3, Pillow 13.0.0, Node 24.22.3, pinned native reader/writer and checksum-verified WASM decoder.
- Native first-run Steam/game-build and workspace validation; preferences and projects outside replaceable app files.
- Empty-library welcome, manual saving and Share & Combine.
- Shared project/terrain identity checks, three-way conflict review, idempotent acceptance, stale-save rejection and recovery checkpoints/transaction journal.
- No runtime Git, external source checkout, developer catalog cache or private USMAP requirement.

## Validation scope

The 39 regression tests pass on the development PC. Tests cover setup, bundled startup, import/build/install guards, draft conflicts, numeric JSON roundtrips, independent contributions, baseline rejection, repeated imports and interrupted combine recovery.

The portable smoke workflow uses the real IGN ground-raster example as user input, with development environment variables removed and only bundled Python/Node on the tool path. It imports a route, exchanges painting between two isolated workspaces and combines shrubs plus grass. The native cook produces nine files totaling about 307 MB and verifies managed installation/restore **in a generated Steam fixture**. Installed stock resources are read only. This does not authorize or perform a new installation in the real game.

Desktop inspection covers first-run setup, opening the packaged painter and the Share & Combine/file-picker controls. Package assembly runs bundled dependency/version and API-startup checks. Each ZIP includes payload hashes and a SHA-256 sidecar. The retained local smoke reports identify the tested assembly; developers should repeat the recipe after changes.

## Release gates still open

- An independent clean Windows PC: .NET/WebView2 prerequisite handling, spaces/non-ASCII paths, import, sharing, build, install, update and restore through normal app controls.
- A real two-PC team pilot, including conflicts and recovery.
- Actual driving of the imported native world: contact, timing/reset/finish, grass interaction, lighting, streaming and FPS.
- Complete public-release licensing/corresponding-source review and signing/distribution decisions.
- Broader scenery assets, enforced assignments and visual conflict previews.

Ajo 91_P's earlier accepted driving result remains separate evidence. It does not replace the imported-world drive or establish a frame-time budget.
