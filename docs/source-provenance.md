# Source provenance and migration

This repository starts from the 6 December 2026 Contour checkpoint identified in `SOURCE-PROVENANCE.json`. Original Stage Workshop/Stage Lab history, release tags and content hashes remain intact in their existing repositories. No old repository was renamed or overwritten.

The extracted app keeps its runtime files together under `app/`. `app/SOURCE-MANIFEST.json` records the original checkpoint hashes before this repository's documentation/configuration cleanup; it is historical provenance, not an assertion that every current file still matches. The new Git commits identify the maintained source.

Repository setup replaces original drive defaults in `project.py`, `NativeHost.cs` and `ContourAPI.cmd` with explicit environment configuration or a future bundled-worker location. It also removes the workstation-specific storage paragraph from the inherited app README. This does not add the missing runtime bundle or migrate the active editor's user data.

`app/DEPENDENCY-INVENTORY.json` records source hashes for a conservative Stage Lab import closure. The corresponding local dependency backup stays outside this repository. ACR writer extraction, license review and cache reconstruction remain required for a distributable.

The existing development app, paintings and installed track files were left in place. Reconcile later changes deliberately before copying source to or from that app. Keep user projects, drafts, receipts and rollback data separate from application updates. Once source work continues here, avoid independently maintaining another app-source copy.
