# Contour Replay Studio

A Windows source preview for planning, recording and comparing offline Free Practice footage. The [released editor](../../docs/status.md) builds automatic roadside cameras. Studio is a separate tool. Always ask the driver before adding a helper, controlling an open replay or starting a separate scenery session.

## Get a useful shot quickly

1. For existing footage, go straight to **Review footage**. Add local recordings, then **Make review** and **Open gallery**. Originals stay in place. With the command line you can also review a whole session folder.
2. For a new drive, select an installed stage or enter its exact game world. With ACR closed, choose **Prepare**. Inspect the two paths and new session folder. Confirm only if that specific temporary helper is approved. Keep the session folder.
3. Drive normally in offline Free Practice with time uploads disabled. Studio waits. The driver finishes, opens Replay, hides its controls, leaves playback running and hands over. Stop any other camera controller first. Check **Drive over, replay open**, then **Read replay clock**.
4. Use **TV master** for one full pass or **Add coverage** around one moment. A master’s `source.sync.csv` lets **Find turns** suggest other moments. Set in and out points in replay seconds. The top view shows the camera relative to the subject. Use **Fine framing** to swap sides, reverse or edit the move.
5. **Check list**, **Save as**, then **Record list**. Start with a short proof. Keep the game window visible and avoid changing its size. Allow extra time for seeking and encoder startup. Studio restores camera and speed on disconnect when the same replay is still available. The playhead moves during filming.
6. **Review footage** opens a private gallery. Compare angles at the same estimated replay time. Use the frame buttons, set in/out with **I** and **O**, select with **S**, and **Save selects**. Reopen that file for later changes. **Render selects** reads the originals and writes one full-size 60p MP4 per selected range. **Plan retakes** suggests another pass at gaps. Check that the gallery and replay match before accepting a list.
7. Once finished, close ACR normally. Choose **Remove helper**. After restarting Studio, **Open session** with the original `session.json` to do this. Removal keeps every recording and checks the helper contents and ownership first.

Avoid online sessions, competition, time submission, other replay helpers and sensitive on-screen overlays. ACR window capture includes visible game UI. There is no desktop or microphone fallback. Galleries, clocks, paths, notes and route plans can reveal private locations. Keep them local.

## Set up the tools

Use the [development environment](../../docs/development.md) with Python 3.12 and the repository dependencies. Planning needs no game. For review add PyAV (tested with 19.1.0). For encoding, use a trusted FFmpeg executable with libx264 and, for capture, Windows `gfxcapture`. Use the configured Contour workspace and supported Steam game build with Quick Drive and its matching UE4SS adapter for live work. Run `doctor` before filming.

Set `CONTOUR_FFMPEG` or pass `--ffmpeg`. Sound is off by default. A trusted, separately supplied Windows process-loopback recorder may be selected with `CONTOUR_ACR_SOUND` or `--sound-exe`. This is an optional adapter for the AcrSound interface. It runs as `record PID game LIMIT_SECONDS` in a fresh take folder, uses only that game's process, writes `game.ready` with PID, `perf_counter_ns`, `rate` 48000 and `channels` 2, writes `game.wav`, and closes on `game.stop`. Studio checks the ready file. No recorder binary is distributed here. Use only footage and audio you have rights to use.

For the optional desktop, build against the WebView2 files in a trusted extracted Contour package. Supply absolute paths to a prepared Python interpreter, FFmpeg and fresh output. Use `-Media` for a separate local PyAV package folder and `-AcrSound` for the optional recorder. Keep the same source revision in place through helper removal. The generated `local.json` records local paths and stays outside version control.

```powershell
& .\build\ReplayStudio\Build.ps1 -Base $base -OutputDirectory $out -Python $python -FFmpeg $encoder -Rushes $rushes
& "$out\Replay.ps1" doctor
& "$out\Contour Replay Studio.exe"
```

## Script a session

[studio.py](studio.py) prints newline-delimited JSON for normal commands. Check the exit code. A nonzero exit means stop and inspect the error and take folder. Use fresh destination names. The helper supports local ASCII session paths. Replace example IDs and times with values from the chosen installation. The following blocks are separate steps.

```powershell
$tool = 'build/ReplayStudio/studio.py'
$world = 'WalesS4HafrenSouth'
$session = Join-Path $rushes 'Session01'
python -B $tool doctor
python -B $tool prepare $session --world $world
```

Preparation is a preview. After approval, with ACR closed, add `--apply` to the same command. The two helper files are `ContourReplayStudio/Scripts/main.lua` and `ContourReplayStudio/enabled.txt` in the UE4SS Mods directory. The helper expires after five hours. Remove it even if a drive is cancelled.

Only after the driver's explicit post-finish handoff, read the open replay.

```powershell
python -B $tool status $session --after-finish
```

Use the exact length reported and inspect the generated plan before recording.

```powershell
python -B $tool plan sequence.json --world $world --length 90.2 --marks 12.3 37 61.5 --cameras tv sweep crane --seconds 4 --rate .4
python -B $tool check sequence.json --height 1080 --profile edit
python -B $tool roll $session sequence.json --after-finish --only 01-sweep --height 720 --profile proof
python -B $tool roll $session sequence.json --after-finish --resume
```

`--only` accepts exact names in filming order. `--resume` skips complete takes with matching world, duration, shot digest, profile, height, video size and required sidecars in this session. Never reuse a session for a different run. Identical world and duration cannot prove two drives are the same. Use **Retake shot** or omit `--resume` to keep another version. `edit` favors acquisition speed and low compression, `compact` saves disk at higher CPU cost and `proof` favors smaller test files. Target heights are 720, 1080, 1440 and 2160. A larger canvas cannot recover detail absent from the game window.

```powershell
python -B $tool marks "$session\01-tv-001\source.sync.csv" --gap 8 --count 6
python -B $tool review $session --out review-01 --proxy
python -B $tool pickups review-01/index.json --world $world --out retakes.json --cameras high trackside
python -B $tool export review-01/index.json selects.json --out cuts-01 --realtime
```

After the driver closes ACR, run `python -B $tool remove $session`.

## Shot file

```json
{
  "format": "contour-reel/1",
  "world": "WalesS4HafrenSouth",
  "length": 90.2,
  "shots": [
    {"name":"establish","camera":"tv","start":10,"end":16,"rate":1,"sound":false},
    {"name":"outside","camera":"crane","start":11,"end":15,"mark":13,"rate":0.25,
     "poses":[[-1,-8,2.2,60,0],[4,-9,9,69,0]]}
  ]
}
```

- **Native views** include `current` (at handoff), `tv` and `cockpit`. **Follow views** include `chase`, `lead`, `sweep` and `high`. **Roadside views** include `trackside` and `crane`. Roadside views pin a horizontal frame to the car at `mark`, defaulting to mid-shot.
- Each pose gives forward, right and height in metres, horizontal field of view and roll in degrees. Moves ease between two poses and aim 75 cm above the car origin. [reel.py](reel.py) validates the line of travel relative to the subject. Inspect terrain, bushes, water, other cars and lens placement in a proof take.
- Speed ranges from 0.1× to 2×. Four replay seconds at 0.25× takes 16 recording seconds. Leave at least 0.25 seconds at the end of the replay.

## Review and recovery

Each recording has a request, media, sync samples and a completion report. The MKV master keeps variable frame timing. [media.py](media.py) reads real presentation timestamps, compares small luma frames, flags near-black frames and long holds, and writes six samples, a frame log, a take table and a local index. A locked shot can correctly have very little motion. Frame gaps can stem from the game, Windows capture or the encoder. These measurements cannot stand in for GPU frame timings.

Use `--span IN OUT` on synced takes to compare one replay event. Clock alignment fits a stable run at the dominant speed and estimates video and WAV offsets from the same monotonic clock. The gallery separates media time from estimated replay time. A large residual, a seek, another replay, slow texture loads or clipping needs visual and sound review. The audio path uses a synced process WAV only. `--audio` accepts a folder of earlier same-stem WAV and ready sidecars. Speed changes in `--realtime` exports are silent. Proxies and exports sample at 60p without synthesizing missing detail.

[Pickups](pickups.py) scores the largest source intervals in real-time 60p frames. The default threshold is over two frames. It groups nearby gaps and prefers a slower fresh take. No plan is written when no candidate qualifies. Verify the chosen view and timing. Custom paths must be adjusted manually. Unknown and poorly synced takes are listed as unscored.

**Stop recording** or create an empty `STOP` file in the session. Incomplete takes stay for inspection. Move the stop file aside to resume. A changed window, stale clock, departure from offline replay or low free space stops capture. Allow at least 10% free disk and 2 GB after the initial estimate. Recheck during long recordings. If cleanup refuses a changed file or folder, preserve the session and inspect the reported paths with ACR closed. Do not delete another helper.

## Empty road

`location` builds a plan from a managed Forward installation. Pass up to twelve moves across the requested distances or let the planner select separated bends and crests. Review `route.json`. Marks are metres from the timing gate.

```powershell
python -B $tool location $stageId --out location-plan --marks 160 550 --moves glide rise orbit pass
```

Only for a separately authorized, unattended Windows session, use a new output, `--capture --quick-drive $launcher` and the same planning arguments. This mode launches and closes its own offline Free Practice via [Stage Inspection](../StageInspection/README.md). It sends the existing start action, records a short grid replay, waits for streaming and moves the source with the lens. Keep the desktop free. Check the plan, estimated media heads, streaming warnings, terrain and view direction manually. The scenery speed is a camera duration multiplier, independent of the replay clock. These clips need manual trimming.

## Verification boundary

`python -B -m unittest discover -s build/ReplayStudio` covers plan validation, ownership, clock fits, interrupted takes and recovery. Install Lupa 2.9 to exercise the synthetic Lua camera and offline guards. Set `CONTOUR_TEST_FFMPEG` to a trusted executable and install PyAV to run the generated test pattern through the encoder, review and trim. These tests use no live game or desktop source.

On 29 December 2026, local Windows checks included the WebView2 host, two synced angle pairs, a game-audio WAV pair, a full-resolution trim and an installed-road plan. A 200 ms media gap at 0.2× represented 40 ms at real time. A second view of the same moment at 0.125× had a largest interval of 40 ms, equivalent to 5 ms. Both transferred through the gallery. Live camera ownership, seek stability, streaming, audio and performance of the new capture paths still need an approved offline drive.
