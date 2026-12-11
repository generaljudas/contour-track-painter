# Source provenance and migration

This repository starts from the 6 December 2026 Contour checkpoint identified in `SOURCE-PROVENANCE.json`. Original Stage Workshop/Stage Lab history, release tags and content hashes remain intact in their existing repositories. No old repository was renamed or overwritten.

The extracted app keeps its runtime files together under `app/`. `app/SOURCE-MANIFEST.json` records the original checkpoint hashes before this repository's documentation/configuration cleanup; it is historical provenance, not an assertion that every current file still matches. The new Git commits identify the maintained source.

Repository setup replaces original drive defaults with explicit development configuration or a bundled worker. Version 0.2 adds the portable assembly recipe, per-user setup and file-based collaboration. It does not migrate or restart the active development editor or its user data.

`app/DEPENDENCY-INVENTORY.json` records the original conservative Stage Lab import inventory. The maintained closure now lives in `app/engine/tools`; `app/engine/SOURCES.json` records the original engine snapshot and its adaptations at import. Later changes to `lidar_host.py`, `lidar_native.py` and the additional `lidar_collision_clear.py` are tracked in Git. Use the release tag and the ZIP’s `PACKAGE-MANIFEST.json` for the source and payloads that shipped. It includes historical paths and does not imply every legacy experiment is supported. Runtime entry points use the bundled engine. `host.py` uses the bundled reader/decoder; `lidar_host.py` uses the reproducible Workshop cooker's build-specific field layouts instead of a private USMAP. Catalogs are read from the owner's game.

`app/engine/remixer` retains pinned ACR Remixer Python source and REUSE/license files. Packaging verifies the clean matching upstream commit before copying its empty-Pak code stub. The runtime package adds checksum-verified ooz WASM, Python, NumPy, SciPy, Pillow, Node and WebView2 SDK binaries/notices; those binary inputs are not committed. `PACKAGE-MANIFEST.json` identifies assembled files and versions. [Component licensing](licensing.md) records source, notices and remaining distribution questions.

The existing development app, paintings and installed track files were left in place. Reconcile later changes deliberately before copying source to or from that app. Keep user projects, drafts, receipts and rollback data separate from application updates. Once source work continues here, avoid independently maintaining another app-source copy.

Preview 31 adapts the vendored Remixer `zen_append.py` and `wp_dup.py` with indexed name and source-cell lookup, and adapts `goldhill_full_baked_package.py` with indexed spatial-cell bookkeeping. These optimizations were developed for the dense Hafren study; retain the vendored GPL notices. The upstream checkout and its empty Pak stub remain pinned separately by the package builder.
