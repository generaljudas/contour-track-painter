# Recording with Codex

Use [Replay Studio](README.md) on local, authorized Free Practice footage. The commands below run from a source checkout in PowerShell. With a built desk, use `& "$out\Replay.ps1"` in place of `python -B $tool`. Commands return one JSON object per line. Read every event and check the exit code. Keep session files, logs, clocks and raw recordings private.

## Start with the files you have

Choose a fresh output for every project or render. If an older recording has a separate process-audio folder, supply `--audio $folder` to `coverage` and `direct`. Monitor videos let the driver edit the first cut locally. Omit them with `--no-monitors` for a batch render.

```powershell
$tool = 'build/ReplayStudio/studio.py'
$session = Join-Path $rushes 'Session01'
python -B $tool coverage $session --seconds 10
python -B $tool direct $session --seconds 10 --out suggested-01 --render draft
```

Read the chosen times and warnings. Check the program, car placement, trees crossing the lens, HUD and sound. A flagged interval can be fixed by choosing another camera in `index.html` and saving a revision. Use `finish` to render a [saved selection](README.md#multicam).

## Choose shots before a drive

In the source editor, use [Review replay cameras](../../docs/getting-started.md#review-replay-cameras-in-the-source-preview) or query [`replay.review`](../../app/AUTOMATION.md#automatic-replay-review-in-the-source-preview) with `check_sites: true`. Compare `plan_id` and `painting_revision` with the intended build. A copied `contour-replay-cues/1` shortlist has a `cue_m` for each chosen camera. A star overrides the suggested distance.

Use the cut numbers and visible features to identify moments in a fresh automatic replay. Check the sight lines and both sides of each cut. Capture a wider interval when uncertain. The shortlist uses distance from the approach. Studio ranges use seconds on one recorded replay clock. Match the actual times before planning a cut. Preview speed cannot establish those times.

## Plan a new sequence

[Set up Studio](README.md#set-up-the-tools). Get approval for the temporary helper before applying the [session preparation](README.md#script-a-session) with ACR closed. Never use an online or competitive session. Wait until the driver confirms the drive is over and the correct replay is open and running with the HUD hidden. Only then use `--after-finish`. Keep one session per drive.

Use the world ID and length from `status`. Replace the sample times below. The first two commands need no live control. Keep `--sound` only if the driver wants game audio and the process recorder is available. The frame limit applies to capture, while `--fps` sets delivery cadence.

```powershell
python -B $tool doctor
python -B $tool test-encoder --encoder amd --height 1080 --capture-fps 60
python -B $tool status $session --after-finish
python -B $tool cover cut-01.json --world $world --length $length --span 12.4 25.4 --master cockpit --sound --cameras trackside chase high lead --rate .4 --encoder amd --capture-fps 60 --fps 60
python -B $tool check cut-01.json
```

An alternative for a continuous master is `--turns $clock --seconds 8 --rank 1` in place of `--span 12.4 25.4`. The planner ranks separated corners by absolute yaw rate. Confirm this is the intended drive and inspect the chosen time. Add `--full` for complete coverage on every pass. Use `--handles` for more extra footage. Edit a copy of the shot list for fine framing. Keep the master at 1× with room on each side of the edit. The saved mode travels with the list. Override only the settings you intend to change.

## Record and recover

When the driver hands over, confirm the range, estimated space and camera ownership. Start with one proof. A different quality or height keeps that proof separate from the final pass. Recording controls the replay and requires the game window to stay visible at the same size.

```powershell
python -B $tool roll $session cut-01.json --after-finish --only 01-trackside --profile proof --height 720
python -B $tool inventory $session cut-01.json
python -B $tool roll $session cut-01.json --after-finish --resume --assemble cut-01 --render master
```

- `inventory` works offline. Read `ready`, `missing`, `skipped`, `conflict` and `remaining_seconds`. File sizes, modification times, requested framing, exact capture settings, recorded clocks, sound coverage and overlapping car paths serve different checks. A plan with no usable master cannot produce a matched edit.
- During `roll`, display `progress.index`, `total`, `shot` and `remaining_s`. The estimate excludes setup. Each finished take reports `saved`. `--resume` skips usable takes. If every take is ready, Studio can assemble without reconnecting. Assembly follows disconnection.
- Stop through the desktop button or create an empty `STOP` file in the session. Inspect partial media and errors. Remove the stop signal only after deciding to continue. Use the same drive, recheck the clock and handoff, then resume. For a targeted retake use `--only` with the exact name and omit `--resume`. Existing takes remain.
- For a conflict, check the selected recordings and session. Never stitch different drives to force a match. Use [Review footage](README.md#review-and-recovery) to inspect older or partial takes. A new output path avoids confusing previous edits with a new attempt.

## Finish offline

After the driver closes ACR, remove the exact helper using the original session. The saved plan and takes remain usable. If recording finished but rendering was interrupted, start with `assemble` and a fresh folder. Use `finish` when you already have a project.

```powershell
python -B $tool remove $session
python -B $tool assemble $session cut-01.json --out retry-01 --render draft
python -B $tool finish retry-01/angles.json --cut revision.json --out final-01 --quality prores
```

Check `recordings.json`, `Output/render.json`, `Output/flags.json` and the actual movie. Record the path, frame count, fps, sound source, skips and issues. Leave Windows and game settings alone. Share the requested deliverable only with approval.
