# Stage Doctor support guide

Stage Doctor runs inside Stage Setup and its Windows maintenance copy starting with 1.0.2.7. Each download contains its own tools. Installing a new download elsewhere cannot change a saved older EXE or an existing Windows maintenance copy.

## First reply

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

## Support decisions

Use the phase suffix as above. These are starting points for support. Only offer an action the tool actually shows. When evidence is insufficient, the next step belongs to the maintainer.

| Code in 1.0.2.7 | Next action |
| --- | --- |
| `STEAM-NONE`, `STEAM-MULTIPLE`, `STEAM-MANIFEST` | Confirm Steam can see one usable installation. Reconnect the library or verify ACR in Steam as indicated. Stop if more than one remains. |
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
| `MISSING`, `CHANGED`, `REPAIR-SET`, `VERSION` | For verified missing files use the matching stage's **Verify and repair** if offered. Preserve modified files. Compare the original edition and recipe for mismatches. Stop if ownership is unclear. |
| `SPACE`, `FULL` | Use the reported additional space for each group of folders. Windows may also run out of temporary space. Free space without touching stage or recovery files and reopen. |
| `BUSY`, `ACCESS`, `STALE` | Let any other setup finish, close tools using the files, reopen and review again. Preserve Windows protections. Check the Windows number if it repeats. |
| `DEPENDENCIES`, `REBUILD`, `LOCAL-VERIFY` | Verify ACR through Steam. For a repeat failure, reproduce with the exact release kit and compare the build step, source location and output hashes. |
| `RECOVER-OTHER`, `PENDING`, `REMOVAL` | Recover the named stage or finish the interrupted operation in its original tool first. If unavailable, investigate recovery privately before suggesting more changes. |
| `STAGE-ENTRY`, `REGISTER`, `RECOVERY` | Keep ACR closed. Check the marker and corresponding recovery screen. For a missing recovery option or a repeat failure, reproduce the failed menu, registration or rollback step and preserve all copies. |
| `HOST-EXTRACT`, `HOST-KIT`, `HOST-RECIPE`, `HOST-MAINTENANCE`, `HOST-UNPACK` | Check the Windows error for access or space first. Otherwise compare the release checksum and retry with a fresh official copy once. Reproduce extraction of the named component. |
| `HOST-WORKER`, `HOST-REPLY` | The worker failed to start or communicate. Check the phase, Windows error and last available report. Treat a lost response during apply as an interrupted change. |
| `HOST-LAUNCH` | Installation finished. Open ACR through Steam. Investigate the launch handoff separately. |
| `UNKNOWN` | Group by version, fingerprint, phase, action and source line. Reproduce in the matching checkout. An ID groups symptoms and cannot prove the root cause. Add the missing distinction, a safe response and a regression test before closing the case. |

## What can be shared

The report preview shows the exact clipboard text. It can include the three known stage listing categories, tool and game versions, operation, process status, package counts, estimated space shortfall, recovery status, an allowlisted source location, exception category and Windows error number. No automatic submission. It excludes private paths, arbitrary filenames, file contents, raw exception text and logs. A screenshot of the normal review screen can show a local path. Prefer **Copy report**. Avoid posting reports publicly without consent.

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
