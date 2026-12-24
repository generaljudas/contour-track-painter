# Review an installed stage in replay

Experimental Windows developer tool. The camera and gallery have synthetic tests. Live capture and scenery loading need an offline check on ACR build 26756580.

## Choose a route

Use the [Contour development environment](../../docs/development.md), your managed installation workspace, Pillow 11.2.1 or later and a configured Quick Drive 0.2.3 installation with its matching UE4SS adapter. Run from the repository root.

```powershell
$review = 'build/StageInspection/inspect_stage.py'
python -B $review
python -B $review --choose
```

The first command lists compatible managed Forward roads. The second saves a camera plan to a new folder in Downloads. Planning reads the installed build and checks the road packages against their receipts. It uses the centre lane with the same three-dimensional distance measurement as the camber editor. The start and finish refer to the timing gates. The camera sits a few metres behind each mark. Spacing determines how much you will skip between samples. For a short test stage try 10 m.

## Capture a review

Close ACR first. Select this option only when you want the temporary helper installed and a game session launched. Quick Drive starts one local Free Practice session with a Škoda Fabia RS Rally2 at clear noon, zero wetness and zero snow. This uses ACR's renderer and can take focus. Normal session saves and logs apply. Keep the window visible. The tool sends Enter to the confirmed service park once. If the game stays there, choose Start Session. Leave the car at the grid.

```powershell
python -B $review --choose --capture --quick-drive $quickDriveExe
```

Set `$quickDriveExe` to the path of Quick Drive.exe. For repeatable batches use a listed stage ID instead of `--choose`. For example, after setting `$stage` to that ID, use the following to include extra shots around a bend.

```powershell
python -B $review $stage --step 250 --extra 480 490 500 --views wide gravel --settle 1.5 --capture --quick-drive $quickDriveExe
```

The external camera stops at each station. An invisible camera actor carries one additional World Partition streaming source. The car remains at the start. The helper checks for local offline playback, the source position, camera position and streaming completion, then allows extra time for texture detail. The existing grid streaming source can remain active. No global draw distance changes or stage edits are needed.

Open `index.html` to browse the saved JPEGs. Click a photo and use arrow keys or the slider to move through the route. Select **Original** for the full image. The gallery updates on disk after each photo. Refresh to see a partial run. The helper checks for visible hierarchical instanced components with instances overlapping a 25 m sphere. **No nearby instances** can mean an empty location or missing scenery. **Check unavailable** means the engine query failed. A hit can be a prop. Inspect the actual photo for texture quality, foliage density and framing. A streaming completion signal alone cannot confirm these.

## Recovery

The helper uses only its new `ue4ss/Mods/ContourStageInspection` folder beside ACR's executable. It refuses an existing folder. After a run it requests camera restoration and a normal window close for the verified ACR session. If interrupted, close ACR normally before removing that temporary folder. Leave all other mods intact. The route and partial photos remain in the output folder. If recording stops at a location, check `progress.txt` and repeat with a longer settle delay or fewer marks. Each session expires after one hour. There is no packaged editor change.

## Verification

Run `python -B -m unittest discover -s build/StageInspection`. The optional Lua mock uses Lupa with Lua 5.4. Test against a disposable installation before live use. Compare fixed views at the start, a dense distant area and the final bend against the same lighting and known scenery. Check the camera when returning to a previously visited area. Verify that the game closes and the temporary folder is gone. Reject blank or repeated images and investigate missing instanced scenery before using pictures for approval.
