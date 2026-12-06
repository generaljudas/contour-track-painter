# Contour Track Painter

This is the authoritative Contour source repository. Read README.md, docs/development.md and docs/roadmap.md before changing behavior. Quick Drive has its own repository. Keep integrations versioned through project/catalog contracts, not imports from a sibling app checkout.

The current local runtime/user data have not been migrated by creating this repository. Before replacing or restarting a development app, resolve unsaved work and inspect source drift. Never overwrite paintings, drafts, build snapshots, caches or receipts while copying source.

Save Draft/Ctrl+S is manual; Build freezes a saved snapshot. Preserve discard warnings, revision-conflict rejection and recovery versions. Do not restore save-on-every-edit behavior. Prefer the automation API for scripted inspection.

LiDAR-derived projected-metre ground GeoTIFF plus route marking is the alpha input. Preserve independent IDs, the short paint window with approach/runoff, the restricted imported-track palette, native shared meshes, complete original-scenery coverage checks and terrain/menu reuse. Do not silently bake unsupported repeated foliage or change the artistic layout as incidental optimization.

Use isolated fixtures for installer tests. Real game writes require an exact reviewed plan and explicit approval with ACR closed; keep stock resources read-only and preserve unrelated mods. Use offline modes. Preserve accepted Ajo 91_P and its required underlying packages. Distinguish package checks, driver feedback and measured frame times; the imported quick test still needs a drive.

The portable new-track engine is vendored in app/engine; build/Package.py assembles prepared runtimes into ignored dist. Keep bundled startup independent of external Stage Lab, developer caches and private reflection maps. Share & Combine uses a common baseline and stable placement IDs; preserve conflict review, duplicate-import guards and recovery transactions. Independent clean-PC/driving tests and public-release license review remain open. Never commit game assets, native packages, runtime binaries, survey downloads, secrets, user data or workstation paths. Retain dependency notices and data credits.
