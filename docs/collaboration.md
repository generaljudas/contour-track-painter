# Safe collaborative track authoring

Small groups should be able to paint different parts of a surveyed route and combine their work deliberately. Start with local projects and reviewable change bundles. Shared editing must preserve both people's progress whenever their changes cannot be combined safely.

This is the design for the small-group authoring milestone in the roadmap. The current editor has local revision checks and file locks; it has no demonstrated cross-PC merge workflow. Placing a working project in OneDrive, Dropbox or a network folder is not the collaboration protocol.

## Project identity

A portable project needs a format version, project ID, baseline revision and immutable source references. Record survey source/terms, coordinate system, vertical datum, metre units, local origin, route identity, supported game build, required asset IDs and deterministic seeds. Give layers, sections and placements stable IDs that survive save, export and import.

Keep local install paths, app preferences, caches, locks and session-specific state out of the shareable project. Separate the authoring revision from the generated native package hash. A different cook or game build can require fresh verification even when the painting is unchanged.

Specify migrations between project versions. Never silently rewrite the only copy of an older project. A baseline road, survey, catalog or coordinate change needs an explicit migration/rebase step; it cannot be treated as an ordinary scenery merge.

## First group workflow

1. A project owner creates a baseline snapshot and shares the permitted authoring inputs and references.
2. Creators work in their own local copies. Assign route sections or layers as coordination aids; assignments do not replace conflict detection.
3. Each creator exports a change bundle against the shared base revision. Include a unique bundle ID, author, base revision, affected IDs and typed add/update/delete operations with prior-value preconditions.
4. The receiver compares the common base, their current version and the incoming edits. They review a summary and map preview before accepting changes.
5. Save a recovery checkpoint, commit the accepted merge atomically, and record its parent revisions and accepted bundle IDs. Keep unresolved edits available for later review.
6. Build an immutable accepted snapshot. Installation and launch remain per-player local operations with their own review and verification.

Git can support contributor source changes and project history, but creators should be able to exchange project changes through the app without learning Git. Do not share an active application data directory or rely on binary ZIP replacement as a merge.

## Merge rules

| Situation | Expected result |
| --- | --- |
| Two creators add different stable IDs in separate sections | Combine, retaining author and seed information. Preview any spatial overlap. |
| Same bundle imported twice | Recognize its identity and make no duplicate changes. |
| One creator edits an object unchanged by the receiver | Apply if its base/precondition still matches. |
| Both change the same object or material assignment | Preserve both proposals and ask the user to choose or edit the result. |
| One deletes an object the other edits | Present an explicit delete-versus-edit conflict. |
| Two independent additions occupy the same space | Show an overlap warning even when IDs do not collide. |
| Brush/erase stroke arrives | Merge its frozen operations against the declared base, rather than replaying it over unrelated newer placements. |
| Two route sections meet | Review shared borders, fences, material seams and driving geometry before accepting the combined result. |
| Baseline, source hash, coordinate system or format is incompatible | Stop the merge before modifying the working project. Retain the incoming bundle and offer a compatible baseline or migration path. |
| Import is interrupted or malformed | Keep the original working project and recoverable pending bundle; no partial committed merge. |

Never resolve a revision conflict by retrying a full-document save against a newer revision without a merge. Retain a local recovery copy when a save is rejected, and explain how to reload or export the unsaved work.

## Sharing and review boundaries

Share recipes, permitted survey inputs and placement edits. Resolve installed game meshes/materials locally. Export must inspect the bundle manifest and exclude stock game data, cooked containers, user credentials, save files and runtime binaries.

Opening a shared project must not execute scripts, download arbitrary dependencies or install game content. Validate schema, paths, identifiers and resource limits. Show missing inputs and any proposed retrieval separately. A project submission and a verified playable track are different review stages.

The owner of a release approves the merged snapshot and records contributor credit. A creator can propose a change without gaining permission to overwrite the release or another player's installation.

## Acceptance scenarios

- [ ] Two PCs combine independent sections and reproduce placement IDs, counts, transforms and seeds.
- [ ] Two PCs edit the same placement; both versions survive conflict review and cancel leaves the working project untouched.
- [ ] Delete/edit, overlapping strokes, material conflicts and section-border seams are visible in the review.
- [ ] Repeated import is idempotent; incompatible baseline/CRS/format and corrupted input are rejected safely.
- [ ] A rejected stale save preserves the unsaved painting for export/recovery.
- [ ] A crash during import returns to the previous committed project with the pending bundle recoverable.
- [ ] Updating the app or project format preserves old checkpoints and produces an inspectable migration.
- [ ] A small group completes a track and credits accepted edits without manual replacement of each other's project files.

Only after this pilot should live presence and hosted editing be considered. A live service needs an authoritative revision/operation log, authorization, offline reconnection rules, backups, export, hosting ownership and a sustainable cost model. CRDTs or operational transforms are implementation choices to evaluate against the actual project operations; they do not remove the need for conflict review on driving data and baseline changes.
