# Contour Track Painter

The public [generaljudas/contour-track-painter](https://github.com/generaljudas/contour-track-painter) repository is the sole development home for Contour. Base changes on its `main`, push a new branch and merge through a verified pull request into that same `main`. Ignore historical references to other development repositories. Publishing a release requires separate approval.

## Find the relevant code

Start with the [engineering index](docs/engineering.md). Follow the task to its entry points, dependencies, tests and research. Check [release status](docs/status.md) before describing a feature to a user. A checkout, a local build and a downloaded ZIP can contain different behavior even when their version strings match.

Read [README.md](README.md), [developer setup](docs/development.md), [architecture](docs/architecture.md) and [roadmap](docs/roadmap.md) before changing behavior. Use [the automation API](app/AUTOMATION.md) to inspect or exercise workflows. Integrate with the separate Quick Drive repository through the versioned catalog and stage-management service contracts.

When a workflow changes, follow the [documentation checklist](docs/development.md#maintain-the-documentation). Update its guide, revise the index if ownership or checks changed and mark source-only behavior. Run `python -B build/CheckDocs.py` from the repository root.

## Preserve authoring and installation state

Before replacing or restarting a development app, identify its executable, workspace and unsaved work, then inspect source drift. Build into a fresh output folder. Never overwrite paintings, drafts, build snapshots, caches or receipts while copying source.

Save/Ctrl+S updates the active named draft with a recoverable previous version. Save As creates a separate named draft. Saving is manual. Build freezes the selected draft revision. Preserve discard warnings, revision-conflict rejection and recovery behavior, including when the authoring and installation workspaces differ.

The desktop editor offers three official showcase choices, the Gold Hill practice area and guided survey import. Existing saved starter projects open through Drafts. Keep the prepared catalog compatible with the automation API and tests. Guided import supports compatible projected ground tiles and eligible classified LAS/LAZ. Authors can trace a road or load a GPX guide and review geometry before creating a project. Preserve the documented import limits. New routes default to a 5.5 m visual gravel extension per side. Keep fresh route IDs independent, and preserve shared IDs when opening a compatible collaboration bundle. Preserve the short paint window with approach and runoff, native shared meshes, original scenery coverage checks and terrain and menu reuse. Keep the artistic layout and report unsupported native assets explicitly.

Use isolated fixtures for installer tests. A user's request to install or update one or more named ACR stages authorizes the managed file changes needed for those stages, including replacing earlier versions. Review the generated plan against the request and pass its exact ID to the installer with ACR closed. Proceed without a second chat confirmation. If the plan would change unrelated content, resolve the mismatch or ask about that additional scope. Keep stock resources read-only and preserve unrelated mods. Other real game writes require explicit approval of their scope. Use offline modes. Preserve accepted Ajo 91_P and its required underlying packages. Keep package checks, driver feedback and measured frame times separate.

## Build and verify a change

The portable new-track engine is vendored in `app/engine`. [Package.py](build/Package.py) assembles prepared runtimes into ignored `dist/`. Keep bundled startup independent of external Stage Lab, developer caches and private reflection maps. Share & Combine uses a common baseline and stable placement IDs. Append only source placements with new IDs. Keep the target's placements, removals and settings. Preserve the aggregate review, duplicate-import guards and recovery transactions. Keep version constants, package contents, user guides and validation evidence aligned. Retain dependency notices, data credits and the starter catalog's payload hashes. Keep game assets, cooked packages, runtime binaries, raw survey downloads, secrets, user data and workstation paths out of Git. Independent clean-PC testing, full driving checks and public release licensing review remain open.

For changes to foliage, instancing, streaming, terrain detail or stage performance, consult the [original ACR and Contour study](docs/stage-performance/README.md) and its [benchmark protocol](docs/stage-performance/README.md#6-the-test-that-can-decide-the-performance-question). Preserve the dated baseline and distinguish measured results from proposed experiments.

Follow [the contribution workflow](CONTRIBUTING.md) and [integration decisions](docs/integration.md). Use separate worktrees and an explicitly verified destination for each push. Keep integration review and release approval distinct. Read [the beta guide](docs/beta.md) before touching showcase identities, recovery or the driving workflow. Keep official definitions immutable and give edited copies new IDs. Use the current writer signatures, validate the finished camera layout and run the isolated tests for each affected path. Never infer driver acceptance from archive checks.
