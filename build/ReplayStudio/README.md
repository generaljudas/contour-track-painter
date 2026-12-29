# Contour Replay Studio

A Windows source preview for planning, recording and comparing offline Free Practice footage. The [released editor](../../docs/status.md) builds automatic roadside cameras. Studio is a separate tool. Always ask the driver before adding a helper, controlling an open replay or starting a separate scenery session.

For a new sequence, [plan one edit](#plan-one-edit) or use the [Codex recording guide](OPERATOR.md). Already have recordings from several cameras? [Cut one drive together in Multicam](#multicam).

## Get a useful shot quickly

1. For existing footage, go straight to **Review footage**. Add local recordings, then **Make review** and **Open gallery**. Originals stay in place. With the command line you can also review a whole session folder.
2. For a new drive, select an installed stage or enter its exact game world. With ACR closed, choose **Prepare**. Inspect the two paths and new session folder. Confirm only if that specific temporary helper is approved. Keep the session folder.
3. Drive normally in offline Free Practice with time uploads disabled. Studio waits. The driver finishes, opens Replay, hides its controls, leaves playback running and hands over. Stop any other camera controller first. Check **Drive over, replay open**, then **Read replay clock**.
4. Use **Plan an edit** for one finished sequence, **TV master** for one full pass or **Add angles** for three independent views. A master’s `source.sync.csv` lets **Find turns** suggest other moments. Set in and out points in replay seconds. The top view shows the camera relative to the subject. Use **Fine framing** to swap sides, reverse or edit the move.
5. **Check list**, **Save as**, then **Record list**. Start with a short proof. Keep the game window visible and avoid changing its size. Allow extra time for seeking and encoder startup. Studio restores camera and speed on disconnect when the same replay is still available. The playhead moves during filming.
6. **Review footage** opens a private gallery. Compare angles at the same estimated replay time. Use the frame buttons, set in/out with **I** and **O**, select with **S**, and **Save selects**. Reopen that file for later changes. **Render selects** reads the originals and writes one full-size 60p MP4 per selected range. **Plan retakes** suggests another pass at gaps. Check that the gallery and replay match before accepting a list.
7. Once finished, close ACR normally. Choose **Remove helper**. After restarting Studio, **Open session** with the original `session.json` to do this. Removal keeps every recording and checks the helper contents and ownership first.

Avoid online sessions, competition, time submission, other replay helpers and sensitive on-screen overlays. ACR window capture includes visible game UI. There is no desktop or microphone fallback. Galleries, clocks, paths, notes and route plans can reveal private locations. Keep them local.

## Plan one edit

1. Choose the stage. Enter a replay length to plan offline, or use the exact clock reading after handoff. **Plan an edit** opens a range in replay seconds. **Find turns** can start an edit around a turn in a continuous master.
2. Choose a 1× master for uninterrupted coverage. Check **Keep continuous game audio** if you want the process recording and have the adapter. Choose alternate views and a recording speed. The extra time before and after each shot gives the replay clock room to settle.
3. **Staggered** splits the range across alternate cameras, with overlap at each cut. **Full length** records every view throughout for maximum editing freedom. For a 13-second edit, four alternates at 0.4× and 0.65 s extra on both sides, planned recording time falls from 157.3 s to 59.8 s with staggered coverage. Allow extra time to seek and start each recorder.
4. **Use plan** or **Replace list** updates the shot list. Save changes to an older list first. Check each lens and time, then **Check list** and **Save as**. **Detach** keeps the individual shots and removes the linked edit. The recording stage and explicit handoff are the same as above.
5. **Check takes** compares the plan with this session. **Skip completed shots** looks for a matching revision with usable clocks. A different height, encoder, frame limit, quality or framing needs a new take. If a newer attempt failed, an earlier usable take can still match.
6. **Cut sequence** builds the [Multicam](#multicam) project. This also works after closing the game. Use **Open session** and open the saved shot list. You can always go directly to Multicam to work with selected originals instead.

## Set up the tools

Use the [development environment](../../docs/development.md) with Python 3.12 and the repository dependencies. Planning needs no game. For review add PyAV (tested with 19.1.0). For encoding, use a trusted FFmpeg executable with libx264 and, for capture, Windows `gfxcapture`. Use the configured Contour workspace and supported Steam game build with Quick Drive and its matching UE4SS adapter for live work. Run `doctor` before filming.

Set `CONTOUR_FFMPEG` or pass `--ffmpeg`. Sound is off by default. A trusted, separately supplied Windows process-loopback recorder may be selected with `CONTOUR_ACR_SOUND` or `--sound-exe`. This is an optional adapter for the AcrSound interface. It runs as `record PID game LIMIT_SECONDS` in a fresh take folder, uses only that game's process, writes `game.ready` with PID, `perf_counter_ns`, `rate` 48000 and `channels` 2, writes `game.wav`, and closes on `game.stop`. Studio checks the ready file. No recorder binary is distributed here. Use only footage and audio you have rights to use.

For the optional desktop, build against the WebView2 files in a trusted extracted Contour package. Supply absolute paths to a prepared Python interpreter, FFmpeg and fresh output. Use `-Media` for a separate local PyAV package folder and `-AcrSound` for the optional recorder. Keep the same source revision in place through helper removal. The generated `local.json` records local paths and stays outside version control.

```powershell
& .\build\ReplayStudio\Build.ps1 -Base $base -OutputDirectory $out -Python $python -FFmpeg $encoder -Rushes $rushes
& "$out\Replay.ps1" doctor
& "$out\Contour Replay Studio.exe"
```

## Choose a recording mode

**Software** (x264) is the default. Choose **AMD · AMF** on a compatible Radeon to move encoding off the CPU. It keeps the BGRA texture on D3D11. High-quality **Edit** needs a fast drive. Use **Compact** to reduce storage, or **Proof** to check framing. **Frame limit** caps recording at 30, 60, 90, 120 or 144 frames per second. Actual presentation times remain variable. Playback speed and export frame rate are separate settings.

**Test encoder** writes a temporary pattern in the chosen mode and reads it back. No window capture or game access occurs. The test requires PyAV, FFmpeg, a local D3D11 device and room for temporary media. Studio repeats it before connecting for an AMD recording. If the test fails, choose Software or check the driver and encoder. Use **Check list** for a storage estimate. Studio checks for at least 10% free space or 2 GB, whichever is larger. The estimate includes startup time. High-detail footage can exceed it.

```powershell
$tool = 'build/ReplayStudio/studio.py'
python -B $tool test-encoder --encoder amd --capture-fps 60 --height 1080 --profile edit
```

Supply the same options to `check` and `roll` or to `location`. Use `--encoder x264` for software. A passed pattern does not measure the game’s available CPU or GPU budget. After an approved handoff, compare short takes of the same moment. Check for holds and gaps at delivery speed, including across foliage and fast pans.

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

`--only` accepts exact names in filming order. `--resume` skips complete takes with matching world, duration, shot digest, profile, height, encoder, frame limit, video size and required sidecars in this session. Never reuse a session for a different run. Identical world and duration cannot prove two drives are the same. Use **Retake shot** or omit `--resume` to keep another version. `edit` favors acquisition speed and low compression, `compact` saves disk at higher CPU cost and `proof` favors smaller test files. Target heights are 720, 1080, 1440 and 2160. A larger canvas cannot recover detail absent from the game window.

```powershell
python -B $tool marks "$session\01-tv-001\source.sync.csv" --gap 8 --count 6
python -B $tool review $session --out review-01 --proxy
python -B $tool pickups review-01/index.json --world $world --out retakes.json --cameras high trackside
python -B $tool export review-01/index.json selects.json --out cuts-01 --realtime
```

After the driver closes ACR, run `python -B $tool remove $session`.

## Shot file

The original `contour-reel/1` format holds independent shots. Use `cover` or **Plan an edit** to generate `contour-reel/2` with linked `program` and `recording` fields. These store the exact output interval, pace, frame rate, named master and capture settings. Older builds of Studio can open a detached shot list saved as version 1.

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

## Multicam

Turn several passes over the same replay into one continuous real-time movie. Keep the original clips, their clocks and your project folders together on a local disk.

1. Choose **Multicam**. **Add folder** for a Studio session or **Add files** for selected originals. Earlier recordings need matching `.sync.csv` files. If you have separate process recordings, use **Earlier game audio** for the folder containing their same-stem WAV and ready files.
2. **Find shared moments** reads the clocks. Try a suggested range or enter exact replay times. Suggestions favor movement, turns, launches, overlapping views and continuous game sound. The suggested length is a target. A short collection can return a shorter interval.
3. Choose frame rate, target shot length and sound, then **Make first cut**. Choose **Edit angles** to open the board in a current browser. Short colored bars show when each camera is available. The initial edit favors clean timing, varied views and fewer near-black or held frames. Check composition, clipping, visible UI and the sound by eye and ear.
4. Press **Space** to play. Click a camera or press **1–9** to switch. Hold **Shift** to swap between cutting at the playhead and replacing a shot. Drag a cut or nudge it one frame. Use **[** and **]** to visit cuts, **Backspace** to remove one, **Ctrl+Z** to undo. Click the check count to visit a flagged interval. **I** and **O** mark the first and last included frames.
5. **Save cut** downloads a small JSON file. Keep it with this project. In Studio choose **Render saved cut** and select it, or choose **Render first cut** to use the initial edit. After restarting Studio, use **Open project** with `angles.json`. Each render uses a new destination. The browser monitors are for decisions. The renderer checks each chosen frame against its original timestamp.

Codex can inspect overlaps, build the project and render the first cut without opening any windows. Replace the range with one from `coverage`, or omit `--span` for automatic selection. Specify `--seconds` to change the automatic target. Use `--no-monitors` if there is no need for a browser board.

```powershell
python -B $tool coverage $session --seconds 10
python -B $tool direct $session --out cameras-01 --span 12.4 25.4 --fps 60 --pace 2.5 --sound auto --render master
python -B $tool finish cameras-01/angles.json --cut saved.json --out revision-01 --quality prores
```

- **Matching.** Use unique take names from one drive. A continuous master helps connect shorter views. The matcher isolates stable clock runs across seeks, pauses and rate changes. It compares reported worlds, replay lengths and car positions during overlaps. Two or more angles must connect and include movement. Position checks reduce mistakes, but cannot prove drive identity. Inspect `skipped` and `warnings` before accepting an edit.
- **Sound.** `auto` keeps one uninterrupted 1× game recording across picture cuts. If no synced track covers the interval, it warns and stays silent. Specify the take name to require that track, or use `off`. A separate `game.wav` preserves the selected 48 kHz stereo PCM samples. For older recordings, supply `--audio` with the folder used above.
- **Picture.** Choose 24, 25, 30, 50 or 60 fps. `draft` makes a quick H.264 MP4 up to 720p. `master` makes a high-quality H.264 MP4. `prores` writes ProRes 422 HQ with PCM sound when available. The latter gives an editing format, with detail limited by the recording. Use `finish --height` to set a delivery size. `cut.json` uses integer project frames with an exclusive out point.
- **Checks.** Inspect `render.json` and `flags.json`. `timeline.csv` maps every output frame to the chosen source time. The reported misses measure the nearest frame’s offset from the fitted clock target in replay milliseconds. The real clock can still be offset. Review the movie at normal speed and step through flagged regions. Reshoot an angle or choose another view if a gap is visible.

## Empty road

`location` builds a plan from a managed Forward installation. Pass up to twelve moves across the requested distances or let the planner select separated bends and crests. Review `route.json`. Marks are metres from the timing gate.

```powershell
python -B $tool location $stageId --out location-plan --marks 160 550 --moves glide rise orbit pass
```

Only for a separately authorized, unattended Windows session, use a new output, `--capture --quick-drive $launcher` and the same planning arguments. This mode launches and closes its own offline Free Practice via [Stage Inspection](../StageInspection/README.md). It sends the existing start action, records a short grid replay, waits for streaming and moves the source with the lens. Keep the desktop free. Check the plan, estimated media heads, streaming warnings, terrain and view direction manually. The scenery speed is a camera duration multiplier, independent of the replay clock. These clips need manual trimming.

## Verification boundary

`python -B -m unittest discover -s build/ReplayStudio` covers plan validation, ownership, clock fits, interrupted takes and recovery. Install Lupa 2.9 to exercise the synthetic Lua camera and offline guards. For the optional queue layout test install Playwright with Edge and run `node build/ReplayStudio/check_layout.cjs`. Set `CONTOUR_TEST_FFMPEG` to a trusted executable and install PyAV to run the generated test pattern through the encoder, review and trim. To include the D3D11 checks set `CONTOUR_TEST_D3D11=x264,amd`, or select just a supported backend. These tests use no live game or desktop source.

On 29 December 2026, local Windows checks included the WebView2 host, two synced angle pairs, a game-audio WAV pair, a full-resolution trim and an installed-road plan. A 200 ms media gap at 0.2× represented 40 ms at real time. A second view of the same moment at 0.125× had a largest interval of 40 ms, equivalent to 5 ms. Both transferred through the gallery. Live camera ownership, seek stability, streaming, audio and performance of the new capture paths still need an approved offline drive.

A second check matched seven recordings of one drive. A 13-second 1080p60 edit used five camera positions and one continuous game track. All 780 chosen source timestamps matched on the final render. The 95th percentile absolute miss from the fitted target was 8.68 ms, with a maximum of 11.70 ms. The monitor, frame controls, replacement, switching, undo, retiming a cut, trimming, saving a revision and reopening it were exercised in Edge. A separate 720p30 ProRes check produced 240 frames with stereo PCM. Run `node --test build/ReplayStudio/test_switches.cjs` for the timeline rules.

### Encoder comparison on 29 December 2026

On one RX 6700 XT, FFmpeg 9.0.2 and PyAV 19.1.0, 40 local pattern checks covered both encoders at 720p, 1080p, 1440p and 2160p across all five frame limits, rotating the quality preset. Each of the 45-frame files kept its irregular timestamps within 0.5 ms. A separate synthetic roll exercised the progress pipe, replay clock fit and resume matching for each encoder.

Two offline comparisons used the same 1080p forest edit. The detail test sampled every third frame over 13 seconds (260 frames), uploaded BGRA to D3D11 and compared decoded luma to the uncompressed software BT.709 conversion. Storage is normalized to 60 input frames per second. For the throughput test a one-second moving sequence was decoded and repeated ten times, including texture upload, encoding and an SSD write. The last two columns are medians across three runs per mode. CPU time sums work across threads.

| Mode | Luma PSNR | MB/s at 60 | CPU seconds | Wall seconds for 600 frames |
| --- | ---: | ---: | ---: | ---: |
| Software Edit | 45.04 dB | 39.47 | 14.78 | 3.38 |
| AMD Edit | 45.12 dB | 38.09 | 2.69 | 4.13 |
| Software Compact | 37.73 dB | 16.06 | 29.47 | 6.54 |
| AMD Compact | 39.53 dB | 20.14 | 2.66 | 3.74 |

The AMD edit used about 82% less aggregate CPU time here. Its mean luma was 0.58 of an 8-bit code lower and the chroma measurements were 0.43 and 1.44 dB lower. Software Edit finished the throughput test fastest. Neither test included a running game or measured display capture latency.
