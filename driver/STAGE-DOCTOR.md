# Stage Doctor support guide

Stage Doctor runs inside Stage Setup and its Windows maintenance copy starting with 1.0.2.7. Each download contains its own tools. Installing a new download elsewhere cannot change a saved older EXE or an existing Windows maintenance copy.

## First reply

Setup 1.0.18 shows **Already installed** when this stage has a recognized installation. The edition at the top identifies the download. The heading identifies the current copy. An editor copy can have different scenery from a published edition. **Keep copy** exits, **Review replacement** prepares a plan, and **Replace editor copy** applies it. The local painting priority advances independently of the public edition. Repair reuses that local priority and still verifies the edition’s hashes.

An existing editor workspace can contain additional registered stages and a separate ACR Launcher merge. Check the workspace and receipt together. Setup reads the merge as an external input, keeps the editor destination, and requires all five tables with a recognized priority. Other verified editor stages may lack loading photos. Their existing links must survive review. Leave conflicting, incomplete or unrecognized packages in place.

Gold Hill 1.0.15.1 can show both `REBUILD-REVIEW` and `TEMP-CLEANUP-REVIEW` at `new_stage_cook.py line 362` when Windows enforces its classic path limit. The cook verified the new ground files before renaming their containing directory. The longer name prevented reopening and cleanup in an isolated reproduction. Review made no game changes. Ask the driver to close the old download and retry with [1.0.16.1](https://github.com/generaljudas/contour-track-painter/releases/tag/gold-hill-v1.1). Keep existing files and system settings in place. For a repeat on the new version collect the report and last progress line.

For `UNKNOWN-6C645F1D-REVIEW` in Setup 1.0.14.7, check for `win32=145 source_recipe.py line 125` during reconstruction. Windows still saw a nonempty temporary directory during cleanup. The report cannot identify what kept it nonempty or whether the build itself succeeded. Setup had not applied any game changes. Ask the driver to close Setup, keep ACR closed, wait a moment and retry once. Leave all files and Windows protections in place.

Setup 1.0.15 retries temporary cleanup for about three seconds. If a build or verification failure also occurred, address the first code in the report before retrying. An ACRLauncher Edition export can have a verified ZIP already in place when cleanup fails. Reopening the exporter checks that ZIP before reuse.

For `MENU-READ` with an unreadable levels table on 1.0.8.7 or earlier, retry with Setup 1.0.9.7 or later. A valid combined entry could look like a second row in the previous reader. If the new download still reports this code, collect the report and keep the files in place.

> Please leave your files where they are. Click **Copy report** and paste it here. If you want to see what it contains first, click **Stage Doctor**.

If they see **Copy support code** or only **Close**, they have an older build. Accept a screenshot or that code. Check which version is available on the stage page before asking for another download. If Windows never opened a window, ask for the exact Windows message. Never ask drivers to search hidden folders, send installation files, edit the registry, disable security, remove mods or reinstall the editor as a diagnostic.

## Decide what to do before asking for another attempt

1. Read the tool version, stage, edition, action and phase. **OPEN** checks the environment. **REVIEW** can prepare data privately. Neither step applies the game change. **APPLY** may have changed files. For any failed apply, keep ACR closed, check the recovery marker and reopen the matching tool for **Recover**. A missing marker alone does not prove a safe rollback. Stop on repeated recovery failure. **LAUNCH** follows completion.
2. Read all findings. The first is the blocking error on a failed operation. Other **OPEN** findings describe the opening snapshot and may be advisory or related. Check recovery first. A missing check or an unreadable file is inconclusive. Only review performs the deeper integrity checks.
3. Give one safe next action. When another finding would still block the driver, explain it now. Do not keep them waiting for a build. Keep the sanitized report, reproduce the combination privately and follow up once the correction is verified. Do not promise a time or a fix that has not been tested.

### What the original report told us

The original ownership warning and 1.0.1.6 `WORKSPACE-OPEN` covered several reasons for declining a takeover. Removing the editor does not establish which records, packages or receipts survived. The text “AcrLauncher Merged Tables” identified a directory. It could not establish an installed application, the contents or an actual menu collision. A single error stopped inspection. These two messages cannot retrospectively identify a safe file to remove.

In 1.0.2.7, an intact editor installation can offer **Review update**. Ask the driver to check the proposed replacement of the playable copy before approving it. A verified inactive listing gets an explicit replacement review. Neither happens just by opening Stage Doctor. An empty file list plus package files would show **LIST-EMPTY-OPEN** and **TABLES-PACKAGES-OPEN**. The first two codes and the tool version are visible in a single screenshot. The report covers all findings. An example reply for that case follows.

> Setup found an incomplete record from an earlier installation and game files that may affect the same menu. It stopped before changing the game. Please keep everything where it is. We have the report we need to test that combination. You can close Setup now.

## ACR Launcher output priority in Setup 1.0.7.7

The published Windows build of [ACR Launcher 0.1.0](https://github.com/VictorLab75/AssettoCorsaRally-Launcher/releases/tag/v0.1.0) chooses a combined patch above enabled inputs. Its distributed TableMods.StemAfter produced patch 1000 with a patch 999 stage menu. The tagged source shows the earlier fixed patch 9. Check the observed patch and the predicted provider for each table. A higher input than 9 alone no longer stops Setup.

Stage Doctor recognizes the standard numeric output and the earlier zz prefix only in the merge directory. Dynamic packages must be table-only. It reads the winning rows, supports the shorter variant header found in the Worldlaps menu, and checks the contributions separately. Unknown names still stop with MENU-OWNER. Tied winners or a high input still winning a contested table need review. Keep all packages in place.

## Reading the menu in Setup 1.0.6.7

Setup checks each of the five cooked assets by full path and stock chunk ID. The report predicts a provider per table using numeric patch priority. It compares the world, Forward variant, track, rally category membership and loading texture with the owned files. It checks links on opening, previews the proposed change and reads back the installed menu before completing registration. A checked menu describes the on-disk records. Actual mounting and driving still need a game test.

Setup 1.0.8.7 also recognizes the dedicated Contour Stages category. The report distinguishes a current Wales listing from an updated category and waits for ACR Launcher if the combined menu still shows the previous listing. Duplicate or missing location membership is a broken link, even if the track and its Forward variant are present.

- `MENU-READ` means the table could not be decoded. Reproduce the named table with the same build. Raw, gzip and zlib tables are supported. Setup 1.0.14 also reads supported Oodle blocks using the bundled decoder. Unsupported compression, oversized blocks and unknown layouts stop review.
- `MENU-INPUT-READ` means the combined menu was readable and a source table failed verification. Opening checks report unreadable tables across the inspected source packages in one pass. Each entry gives the table, source number, patch priority and a reason without exposing the filename. A cooking-layout failure may identify the package version flag, export count or row structure. If support needs to identify the source, ask for the enabled stage mod names or public download links. Keep the mods in place. When this is the only opening issue, Setup links to the stage page. Drivers using ACR Launcher for a first install can choose ACRLauncher Edition there. Check ownership before advising anyone with a previous copy.
- `MENU-TIE` means two providers share first place. Leave both in place and compare their outputs in an isolated fixture.
- `MENU-OWNER` means the launcher output name is unfamiliar. Do not request a forced merge or cleanup. Establish which manager owns the output before suggesting a refresh.
- `MENU-EXTERNAL` means an independent stage menu needs a compatible importer. Preserve it and request the report.
- `MENU-LOSS` means a retained reference would disappear or the installed result differs from the plan. Check recovery status and compare the five providers.
- `MENU-LINK` means the requested stage did not pass the proposed link check. Reproduce the recipe and inspect the identified rows.
- `MENU-CONTENT` means a managed world, texture or entry is missing. Verify and repair can restore missing owned files. A damaged table needs investigation.
- Waiting means Contour verified its own input and ACR Launcher still needs to update the combined list. After an ordinary launch with the supported output, close both apps and reopen this download. Pending means the predicted list differs from the files. Check the individual rows in the report before attempting another change.

## Support decisions

Use the phase suffix as above. These are starting points for support. Only offer an action the tool actually shows. When evidence is insufficient, the next step belongs to the maintainer.

| Code | Next action |
| --- | --- |
| `LAUNCHER-RUNNING`, `LAUNCHER-CHECK`, `LAUNCHER-CHANGED` | Close ACR Launcher, reopen Setup and review again. After the change, reopen ACR Launcher and use Launch to let the tables refresh. |
| `LAUNCHER-PAK`, `LAUNCHER-PAK-TABLE` | Unsupported standalone index or legacy stage table the launcher cannot combine. Keep the files. Use the area in the report to reproduce it. |
| `LAUNCHER-INDEX`, `LAUNCHER-INCOMPLETE`, `LAUNCHER-ACCESS`, `LAUNCHER-LINK` | Preserve the mod folders. Check the package counts and reproduce an unsupported index, missing part, denied access or redirected entry. |
| `LAUNCHER-MERGE`, `LAUNCHER-MERGE-EMPTY` | A map in the launcher merge or no recognizable tables. Preserve the files and review the package layout. |
| `LAUNCHER-MERGE-MIXED`, `LAUNCHER-MERGE-MULTIPLE` | An unfamiliar package also includes non-table assets, or the folder holds multiple packages. Leave them in place and check the launcher layout. |
| `LAUNCHER-MERGE-NAME` | Earlier builds stopped on a name mismatch before reading the index. Retry with Setup 1.0.5.7 or later. |
| `LAUNCHER-PRIORITY`, `LAUNCHER-DUPLICATE` | A competing menu could override the launcher or another package contains a private Contour level. Check priority counts or duplicate ownership. |
| `MENU-WARNING` | Check the individual stage links. A pending listing can reflect an old merge, missing inputs or a removed stage. Do not force a refresh on unidentified output. Equal or higher competing menu packages stop changes in 1.0.6.7. |
| `LAUNCHER-DISABLED`, `LAUNCHER-MOVED` | An existing Contour package may have been moved or switched off. Avoid creating a duplicate. Reproduce the ownership state before recommending a change. |
| `STEAM-NONE`, `STEAM-MULTIPLE`, `STEAM-MANIFEST` | In Steam, right-click ACR and select Manage → Browse local files. In Setup 1.0.19 or later use **Choose ACR folder** to select that folder for this session. Both editions recheck the Steam manifest, build and stock archives. |
| `STEAM-FILES` | Setup found a matching build with incomplete or inaccessible stock archives. Reconnect the game drive, verify installed files in Steam or choose another installation. Leave mods in place. |
| `HOST-TEMP` | Setup could not create a short local working folder using TMP, TEMP or the Windows profile’s Temp directory. Check that a local temporary directory is available and writable. |
| `STEAM-BUILD`, `OLD-BUILD` | Compare the detected game or saved listing with the supported build. Supply a compatible edition if available. Never force the check. |
| `RUNNING`, `GAME-CHECK` | Close ACR, wait for Steam to show Play, then reopen Setup. Investigate process detection if the check still fails. |
| `REDIRECT`, `GAME`, `LOCATION`, `OFFLINE`, `SOURCE` | Check whether the original game library, Windows account or project drive is available. Keep ownership intact. Reproduce a missing, moved or redirected location if unresolved. |
| `RECORD`, `WORLD`, `OWNER-PATH`, `FILE-SET` | Stop takeover. Reproduce the failed listing check for the record shape, stage identity, receipt location or package grouping respectively. |
| `LIST-EMPTY`, `LIST-INVALID` | The earlier listing has zero file entries or lacks a readable file list respectively. Neither proves that game files are absent. Reproduce the corresponding listing and check for a surviving receipt before designing a recovery. |
| `SETUP`, `WINDOWS-ENTRY`, `WINDOWS-COMMAND` | Look for the matching ACR Stage in Installed apps. For a changed command or conflicting ownership, stop and reconcile registration against the original kit in a fixture. Never run a changed command. |
| `FILES`, `RECEIPT`, `CATALOG`, `BUILD` | Another copy may still be active. Reproduce surviving files, receipt, menu or build record respectively. Require an unambiguous owner and a reviewed transition. |
| `EDITOR-OWNER`, `EDITOR-BUILD`, `EDITOR-FILES` | The editor handover failed validation. Check the receipt and Windows state, build metadata or installed packages respectively. Preserve projects and reproduce the failed handover. |
| `TABLES-PACKAGES`, `TABLES-NESTED`, `TABLES-UNKNOWN` | Preserve the directory. Check the package counts, nested structure or unrecognized entry in an isolated fixture. Determine menu compatibility before allowing coexistence. Empty or notes-only directories already pass. |
| `TABLES-ACCESS` | Close other tools and retry once. Escalate persistent access failure. Contents remain unknown. |
| `OVERLAY`, `MOD-FOLDER`, `MOD-PACKAGE`, `MANAGED-NAME` | Check for extra content outside the mod folder, another subfolder, unclaimed packages or unsupported receipt names respectively. Require proof of compatibility before changing the rule. |
| `MISSING`, `CHANGED`, `REPAIR-SET`, `VERSION` | Look for **Missing managed files** in the opening checks. Open the original installer for the listed stage and use **Verify and repair** if offered. Review the restoration list before applying. Preserve modified files. Compare the original edition and recipe for mismatches. Stop if ownership is unclear. |
| `MISSING-MENU` | A shared menu file is absent. Keep all files and receipts in place and send the report. Stage repair restores only private stage files. With older installers, check the original stage's report if a second installer reports `MISSING-OPEN`. The menu warning alone cannot identify the missing file. |
| `SPACE`, `FULL` | Use the reported additional space for each group of folders. Windows may also run out of temporary space. Free space without touching stage or recovery files and reopen. |
| `BUSY`, `ACCESS`, `STALE` | Let any other setup finish, close tools using the files, reopen and review again. Preserve Windows protections. Check the Windows number if it repeats. |
| `TEMP-CLEANUP` | Windows could not clear private build files. If this is the only issue, close Setup, wait briefly and retry once. On recurrence collect the report and check the phase and Windows number. Never ask for manual cleanup. |
| `ZIP-VERIFY` | ACRLauncher Edition could not confirm all nine files. Keep installed mods in place and collect the EXPORT report. Verify the download and game build before retrying. |
| `ZIP-EXISTS` | A different or damaged ZIP occupies the export path. Preserve it by moving it out of `%LOCALAPPDATA%\ContourDrivers\Exports`, then choose **Create launcher ZIP** again. No stage was installed. |
| `DEPENDENCIES`, `REBUILD`, `LOCAL-VERIFY` | Verify ACR through Steam. For a repeat failure, reproduce with the exact release kit and compare the build step, source location and output hashes. |
| `STOCK-SCENERY` | A painted object was absent from the stock index before the world build. Verify ACR through Steam. This check covers direct painting references. It does not check every template or texture. |
| `RECOVER-OTHER`, `PENDING`, `REMOVAL` | Recover the named stage or finish the interrupted operation in its original tool first. If unavailable, investigate recovery privately before suggesting more changes. |
| `STAGE-ENTRY`, `REGISTER`, `RECOVERY` | Keep ACR closed. Check the marker and corresponding recovery screen. For a missing recovery option or a repeat failure, reproduce the failed menu, registration or rollback step and preserve all copies. |
| `HOST-EXTRACT`, `HOST-KIT`, `HOST-RECIPE`, `HOST-MAINTENANCE`, `HOST-UNPACK` | Check the Windows error for access or space first. Otherwise compare the release checksum and retry with a fresh official copy once. Reproduce extraction of the named component. |
| `HOST-WORKER`, `HOST-REPLY` | The worker failed to start or communicate. Check the phase, Windows error and last available report. Treat a lost response during apply as an interrupted change. |
| `HOST-LAUNCH` | Installation finished. Open ACR through Steam. Investigate the launch handoff separately. |
| `UNKNOWN` | Group by version, fingerprint, phase, action and source line. Reproduce in the matching checkout. An ID groups symptoms and cannot prove the root cause. Add the missing distinction, a safe response and a regression test before closing the case. |

## What can be shared

The report preview shows the exact clipboard text. It can include the three known stage listing categories, tool and game versions, operation, process status, package counts, estimated space shortfall, recovery status, an allowlisted source location, exception category and Windows error number. No automatic submission. It excludes private paths, arbitrary filenames, file contents, raw exception text and logs. A screenshot of the normal review screen can show a local path. Prefer **Copy report**. Avoid posting reports publicly without consent.

## ACR Launcher compatibility

Starting with 1.0.3.7, a new installation in a recognized ACR Launcher layout uses the fixed group `~mods/Stages/Contour Community Stages`. Existing receipts stay tied to their original destination. Setup does not relocate or take over earlier loose installations. It checks for moved and disabled Contour packages to avoid duplicates. Do not advise disabling mods or moving files.

The [0.1.0 launcher guide](https://github.com/VictorLab75/AssettoCorsaRally-Launcher/blob/v0.1.0/docs/README.md#merged-tables) describes automatic merging when starting through ACR Launcher. Setup builds the Contour menu from the stock tables and this group's verified providers. It leaves the external merge and category folders under launcher control. Use the launcher after a supported change, including removal. Never force a refresh for unidentified output. If the launcher offers a merge, let it finish before driving. The standalone Steam shortcut is hidden for this path.

- Recognition uses the known merged index, the four category folders together, a launcher-specific fixes or pacenotes folder, or the existing Contour group. These are layout indicators. They cannot establish which application or version is installed.
- Setup 1.0.4.7 checks launcher categories and packages elsewhere in Paks. Reconstruction uses stock containers only. Setup reads bounded unencrypted IoStore and standalone PAK indexes, including the full filename directory in modern PAKs. It does not decode external assets, audit companion PAKs or validate final merged rows. Unreadable indexes, incomplete sets, redirects, private collisions, standalone stage tables and unknown top-level folders under ~mods stop Setup. Changing packages during review requires a fresh review.
- The previous 1.0.5.7 index check accepted a single differently named package with a complete set and a readable table-only asset index in the launcher merge folder. Setup never takes ownership of it. Compare the observed patch number and competing menus against the launcher default of 9. Priorities can change on refresh. If the stage is missing, ask for a fresh report after launch. The scan cannot confirm which rows the game will display.
- Setup leaves external packages and priorities untouched. The reserve is 10% capped at 5 GiB per volume plus 256 MiB of headroom. Staging, backups, maintenance and game files are budgeted separately.
- The launcher's [table priority rules](https://github.com/VictorLab75/AssettoCorsaRally-Launcher/blob/v0.1.0/src/AcrLauncher.Core/TableMods.cs) give its combined menu priority 9. The dedicated group uses slots 1 through 8 for its menus. Stage removal retires old Contour menus before reusing available slots in subsequent operations. The world and paint files retain their release hashes.
- For validation, use disposable profiles and the three release kits. Simulate an external car, stage and launcher merge. Check the external file hashes after every reviewed action. Exercise install, repair, removal, disabled packages and a changed review. Verify the menu, photo entries and launcher scanner separately. A real launcher refresh, actual driving and independent driver acceptance are separate checks.

## Before the next release

Run these from the repository root with the development Python on Windows. Use a fresh output directory outside the repository for each preview.

```powershell
python -I -B driver/test_driver.py
python -I -B driver/preview_doctor.py "$env:TEMP/Contour-preview-$([guid]::NewGuid())" --stage panuco-forward
python -I -B build/OfflineChecks.py
```

- Inspect the generated setup and maintenance screens and their companion reports. Include the healthy path, two simultaneous conflicts, review, interrupted apply and early host failure. The preview compiles the real forms with sample inputs. It never installs a stage.
- For every new stop, add a specific code, plain-language next action, entry above and isolated failure test. Verify omitted personal data and unchanged game files. Include a second independent blocker where possible. The Windows offline checks exercise both forms. Review actual wording, layout and accessibility separately.
- Before publishing, test the extracted kits in isolated profiles including a former editor user, clean install, unrelated files, damaged records, interrupted operations and a supported repair. Check the public link and file version after publication. Keep package integrity, successful installation, in-game driving and driver acceptance as separate results.
