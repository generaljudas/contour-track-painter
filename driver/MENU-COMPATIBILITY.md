# Stage menu compatibility

Castle Creek Edition 8 · Setup 1.0.10.8 | El Habal and Pánuco Edition 7 · Setup 1.0.9.7 · ACR Steam build 26756580 · offline Free Practice

New installs appear under **Free Practice → Change Rally Stage → Contour Stages**. Choose **Update stage** for each older download listed under Wales. With ACR Launcher, choose **Launch** after Setup finishes to update the combined list.

## For stage makers

Keep your own installer, files and ownership records. Contour does not take ownership of a third-party package or relocate it. A maker who ships only content outside the five menu assets can use their own folder. Setup checks enabled packages for collisions with the three private stage worlds and their assets. Legacy standalone PAK menu overrides, incomplete sets and redirected paths stop review.

| Layout | Who produces the list | What Setup checks |
| --- | --- | --- |
| Stock and unrelated indexed mods | Contour builds its menu from stock and owned rows. | Existing links survive. Removing the last managed stage retires the Contour menu and leaves unrelated packages in place. |
| Supported ACR Launcher layout | Contour contributes its own entries. ACR Launcher produces the combined output. | Each shared table is resolved independently. Reopen Setup after an ordinary launch to compare the new output with its inputs. |
| Independent menu without a supported merger | The existing stage maker or manager controls the list. | Setup stops before writing a competitor. An importer needs an agreed input and refresh process. |
| Unidentified output, ambiguous winner or unsupported layout | Ownership or the resulting list cannot be established. | Setup leaves the files in place. Use the [support guide](STAGE-DOCTOR.md). |

A driver should never need to rename another creator’s files, raise a patch number, copy a menu from someone else’s installation or remove unrelated mods to pass a check.

## What the checks establish

The read-only decoder checks each 30-byte levels record against the supported build's layout. It verifies the header, name indices, world path, object and empty subpath. A name index in the next record can otherwise look like a header inside the current record. The writer is unchanged. A synthetic regression covers that boundary and malformed fields.

With ACR Launcher 0.1.0, six Worldlaps stages, both Sando Chile directions and seven Contour stages, the merged menu contained 26 tracks and 75 variants. The reader found no missing stock references or broken track links. This check covers menu contents only.

The [audit](menu_audit.py) reads the full virtual path and compares the chunk identity with the supported game. It reads bounded raw, zlib and gzip table blocks. Pánuco Setup 1.0.12.7 also uses the bundled WebAssembly decoder for supported Oodle blocks and stops if the decoder fails. It compares decoded references so a different order of names in the package does not by itself imply different content. It checks both sides of the track and variant links, level object names, location membership, and loading image references. For the three managed stages it also looks up the world and texture in the owned indexes. It checks applicable file hashes during preparation. Opening a download does not hash several gigabytes of stage content.

The report uses fixed table labels, provider types, numeric priorities and counts. Foreign row names, paths and mod filenames stay local. The model predicts the highest patch per table. A tie at the top stops the operation. The worker compares the proposed local menu and predicted combined result to the prior links, rechecks the inventory and links before applying, and reads back the installed links before reporting success. Existing install and removal recovery handles failed readback. Repair only restores missing files.

When a launcher controls the final result, the worker cannot predict a future merge. It reports waiting after a change. On reopen it compares the then-present sources with the predicted combined menu, including non-stock references from other inputs. This can flag a stale menu even if all three Contour stages are present. An entry that disappeared from both an external input and its output between sessions is outside this comparison. A picker entry, a matching row or a photo reference cannot prove actual rendering or drivability.

## Regression checks for a new release

1. Run the offline suite. Keep the tests that distinguish two five-table menus, equal priorities, a single stale location table, missing textures, broken Forward links, dropped external references and same-count substitutions. Include a malformed provider and a changed review.
2. In disposable profiles, exercise each installer in standalone and launcher layouts. Install all three, repair a missing owned file, then remove them one at a time. Verify external hashes before and after each change. Check that removing the last one retires only owned content.
3. Include a second creator’s independent contribution. Check its links after each external refresh and confirm that a stale combined list is diagnosed. Exercise the other creator adding, updating, disabling, enabling and removing content in their own manager.
4. Check both provider locations in Quick Drive. Each descriptor needs its exact index digest and a sibling payload. A duplicate basename is ambiguous.
5. Before claiming compatibility with a specific manager release, record the version, output ownership, actual enabled inputs, refresh behavior, menu results and game acceptance. Check all existing stages in Free Practice, their photos and pace notes, including after removal. Preserve the driver’s original profile.

## Published launcher test

In an isolated copy of build 26756580 the Windows release of ACR Launcher 0.1.0 combined Contour’s three menu inputs and the [Worldlaps five-stage menu](https://worldlaps.com/en/assetto-corsa-rally/). The released merge engine chose patch 1000 above 999 and reported eleven tables without errors. Stage Doctor found 19 tracks, 68 variants, all 20 custom Worldlaps references and all three Contour registrations. This is a menu test. Driving, rendering and pace notes need separate confirmation.

## Remaining integrations

The current launcher integration uses the existing file layout. Setup does not call a manager API or trigger a forced merge. Standalone menu import, changing ownership of old cumulative Contour menus, and specific integrations for PAK Manager, Rally Studio Maker and ACR Daily require separate fixtures. For each integration identify a stable source contribution, a supported refresh and removal operation, and how to distinguish generated output from creator input. An importer that simply copies the current winning menu can preserve obsolete entries after their stage has been removed.
