# Paint together with Share & Combine

Exchange work as **`.contour.json` files**. Each person works in a separate local workspace. No account, server or Git knowledge is required. This is a tester-preview feature; a real two-PC pilot is still required.

## Group workflow

1. One person creates the track and chooses **Share & Combine → Export project / my work**. Add a contributor name if desired. Share this original file with everyone before splitting the painting work.
2. Teammates choose **Choose shared file → Open shared track**. This opens the same surveyed terrain and road with the original project identity. Do not import the scan again or draw another route.
3. Agree on responsibilities, such as grass versus shrubs, or route sections. Each creator paints their own copy and uses **Save Draft / Ctrl+S** manually. Assignments are a group agreement, not enforced layer permissions.
4. Each person exports their work and sends the file to the coordinator.
5. The coordinator opens the file in **Share & Combine**, reviews counts and conflicts, chooses which version to keep for each conflicting edit, then selects **Save & Combine**.
6. The combined painting is saved. **Drafts** contains its pre-combine recovery checkpoint. Build the accepted painting and review installation separately.

Keep the original sharing checkpoint throughout this round of work. Newly exported files retain that common base; you can send a combined file back to the group. Unrelated sharing checkpoints for the same local track are rejected. Automatic rebasing, layer assignment controls and project-format migrations are future work.

## Checks and merge rules

| Situation | Behavior |
| --- | --- |
| Different people add different placements | Both additions retain position, rotation, scale and stable ID. |
| One edits a placement the other leaves unchanged | That edit is accepted. |
| Both edit the same placement, or one deletes while another edits | Choose **Keep my version** or **Use shared version**. |
| Both change a track-wide painting setting | The setting is shown as a conflict. |
| An accepted contribution arrives again | Its bundle ID prevents duplicate application, including after local edits. |
| Same-asset placements nearly coincide | Review shows a coarse overlap count; inspect positions after combining. |
| Different scan, route, terrain, source metadata, test window or original revision | Combining is refused before the local painting changes. |
| The saved painting changes after review | Combining stops with a revision conflict; review again. |
| Application stops during save | A pending transaction completes consistently on reopening; a recovery draft is retained. |

Matching a filename or title is insufficient. Bundles use a versioned format, original track ID and hashes of the baseline road, derived terrain, metadata and revision. The sharing checkpoint must also match.

## Contents and limits

A shared file includes the common-base painting, proposed painting, contributor name and derived survey road/terrain needed to open an imported track. It excludes the original GeoTIFF path, installation settings, game meshes, cooked packages, saves and executable tools. Opening a file never runs scripts, downloads dependencies or installs a track. Schema, identifiers, finite coordinates and a 64 MiB limit are checked.

Derived terrain can reveal the surveyed location. Obtain permission to share it and retain source terms and credits. Recipients need their own supported ACR installation to resolve stock assets and build.

Prepared legacy Ajo/Elatia projects can combine only when the matching prepared track already exists locally. Portable new tracks need no development scene. The imported-track palette remains **Low boxthorn and High Grass 01**. Trees, fences and spectators need further asset support and validation before teams can split those categories.

Saving remains manual. Export includes the current editor painting and does not automatically save it. **Save & Combine** explicitly saves before applying. Canceling review leaves the painting unchanged. Keep workspaces local; syncing a live workspace through OneDrive or replacing someone else's project folder is not the collaboration protocol.

## Validation and next steps

Automated checks cover independent work, conflicting edits, deletion conflicts, incompatible baselines, stale revisions, repeat imports and interrupted transaction recovery. A portable-package test exchanged and combined two creators' work in separate workspaces without development checkouts. A real cross-PC pilot, visual conflict preview, enforceable layers/sections, richer contributor history and baseline migration remain on the [roadmap](roadmap.md).
