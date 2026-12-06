# Contour automation API v1

Independent LiDAR track creation is available through `source.inspect` and `stage.create`. See [LiDAR alpha contracts and validation](LIDAR-ALPHA.md). Required LiDAR input, route marking, painting, saved drafts, native cooking and reviewed installation share the desktop workflow; no button finding is needed for automation.

Before starting a route-wide scenery build, follow [Foliage packaging and performance](FOLIAGE-PACKAGING.md). Ajo's default build includes its entire authored baseline and supported painted foliage in native instancing. Unsupported painted foliage stops the build. Terrain, horizon and other props may still use procedural sections. Switzerland retains its earlier hybrid policy.

performance.inspect describes the planned default path, including original counts and unaccounted asset types. A completed Ajo audit includes baseline_native_instances, baseline_baked_instances_remaining, per-section baseline_checks and scenery_coverage for every registered streaming cell. install.plan verifies original placement coverage before preparing a full-conversion plan. Count or representation differences are content evidence, not measured FPS.

The UI and automation share project files, survey geometry, asset catalog, validation and native cooker.

## Entry points

Run the existing project Python environment followed by automation.py and an API method. Optional --params accepts a JSON parameters file. Use --stdio for a JSON-RPC 2.0 service over stdin/stdout. A Python caller can import automation.dispatch(method, params). The desktop transport exposes POST /api/v1/rpc through its private request pipe.

Call api.describe to list operations and inputs. Errors contain a code and message. Revision conflicts use -32009. CLI failures have a nonzero exit code.

Example stdio request

    {"jsonrpc":"2.0","id":1,"method":"asset.search","params":{"query":"Boxthorn","limit":20}}

## Authoring sequence

1. Call stage.list to resolve the stage ID. elatia is Switzerland Trail · Elatia Study. ajo is Ajo Mountain Drive · Elatia Style.
2. Call project.get with {"stage":"elatia"}. Keep the returned revision.
3. Use asset.search to find an asset. Its exact /Game/ path is its ID. Paginate with offset, limit and next_offset.
4. Call project.paint with commit false to inspect the proposed project and counts.
5. Repeat with commit true and the same expected_revision to save. A changed revision rejects the write.
6. Call build.start with stage and expected_revision. Store the job ID.
7. Poll build.status or call build.wait for up to 60 seconds at a time.

Example brush parameters

    {
      "stage":"elatia",
      "expected_revision":"COPY_FROM_PROJECT_GET",
      "asset":"/Game/Foliage/Trees/Boxthorn/SM_Boxthorn03",
      "points":[[120,30],[150,35],[180,28]],
      "radius":9,
      "density":6,
      "randomness":0.65,
      "scale":1,
      "seed":731905,
      "commit":false
    }

Coordinates are metres in the saved local X/Y survey frame. Randomness uses 0 to 1. Density is objects per 100 square metres, fence segments per 10 metres, or percentage coverage for terrain.

The API samples the surveyed terrain and rejects points in the road corridor. The seeded generator is deterministic for the same inputs and saved revision. It uses its own sampling, so a stroke may differ from the desktop brush distribution.

project.patch accepts add with complete placement records, remove with baseline placement IDs, and delete_added with previously painted IDs. Each added placement uses id, asset, x, y, angle in radians, scale, and radius. The complete result is validated before saving.

scene.export returns a complete builder scene from a saved stage or an explicit project.

## Concurrent editing and jobs

Project reads and writes acquire the same Windows file lock. A save checks the expected content revision while holding the lock and atomically replaces the file. The prior document is retained. If automation changes a saved project, an open desktop session encounters a save conflict and keeps its unsaved edits in memory for export or review.

Builds take an immutable project snapshot. A dedicated worker records persistent job status so the caller can exit and reconnect. Logs and input snapshots live under local/jobs. Job IDs are opaque 12-character hexadecimal strings.

Building produces local package files. Game installation requires an exact plan and explicit approval. The audit records source providers and changed chunk hashes. File readback, appearance and driving are separate verification steps.


ContourAPI.cmd is a shortcut to the same CLI. stage.geometry provides station, centre, right vector and width samples for constructing road-relative edits. project.summary provides a compact saved-edit report.

install.plan takes a completed build folder, verifies output and installed source chunks, and returns the exact plan ID, destination, filenames and sizes. install.apply requires that plan file and explicit approval matching its ID. install.restore uses the same approved plan to remove its overlay with ACR closed. Both use the existing managed installer and ownership receipt.

Use build.list to discover completed builds and folders, including builds started from the desktop app.

## Drafts and the desktop workflow

The desktop buttons use the same API below. Draft creation saves progress without cooking. A workflow freezes one immutable draft and never writes back into a newer working painting.

1. Read project.get. Call draft.create with project, expected_revision and optional name. It returns revision and draft metadata including id. A version conflict rejects the save.
2. Call draft.list with stage to list versions, or draft.get with stage and id to retrieve one. draft.restore requires stage, id and expected_revision; it preserves the current painting as a recovery draft and returns the restored project and revision.
3. Call workflow.start with stage and draft_id. Poll workflow.status with its opaque 32-character id. workflow.list discovers recent jobs. Build workers survive closing the editor and write status, logs and exact source snapshots locally.
4. A ready job includes its exact plan, physical and logical destinations, replacement/install files, sizes and hashes. Show the review to the user. Only after their explicit approval call workflow.install with id and approval equal to the displayed plan_id. The desktop Install this draft button supplies that approval from the displayed review. Close ACR normally before installing. No external installer is required for this desktop workflow.
5. Poll until installed, or until a ready status contains install_error. A failed install keeps the draft and built files for retry. Painting and draft saving remain available. workflow.reveal opens the built files. Installation uses the existing managed swap and recoverable prior build; it never kills ACR.

Legacy build.start remains available and now defaults to representation auto. It preserves supported Low boxthorn as stock-mesh HISM instances, and bakes only other asset types, baseline removals and material edits before merging them. representation baked explicitly requests the old path; native-hism-experimental remains accepted for compatibility. A native-only 8,748-bush scene passed a driver-reported visibility/performance check; mixed-asset binary validation passed but further appearance and frame-time checks remain necessary.

Container versions advance on each build, allowing the managed installer to replace the previous Contour trio for the same stage while retaining unrelated mods. The approved plan specifies the rollback build folder. Incoming, outgoing and rollback files use SHA-256; retained files use the managed receipt and file sizes. Provider chunks are checked again at apply time. Stale ownership or conflicting unmanaged overlays reject installation.

The native host sends UTF-8 protocol bytes and propagates worker exits to pending requests. Saving and draft APIs use a separate request executor from asset preview rendering. Normal app closing waits for the working painting to save.

performance.inspect accepts stage, or project for a fixed snapshot. It reports the number of painted items by asset, the build representation and available source triangle counts, plus baseline counts. These are workload estimates before culling, not frame times or a promise of performance. It is read-only and never changes a draft.

An explicit build.start representation native-green-experimental tests Green boxthorn by substituting its stock mesh into a HISM component. It preserves the exact placement and uses the stock mesh's true bounds. This path is not automatically selected and is not validated in ACR; material overrides, visibility, shadows, streaming and FPS may differ. Other unsupported assets remain on the baked writer. It is suitable for a reviewed offline comparison only. A previous 1,729-item Ajo snapshot produced a 45,750,975-byte overlay in 14.94 seconds with complete package readback; the artist may have continued painting since that snapshot. Do not install an old snapshot as the current painting.

far_away.presets lists the two experimental stock Elatia mountain meshes and allowed placement ranges. A project may include far_away with preset, side, distance_m, scale, station_fraction, and height_offset_m; null or omission retains the current background. Changes participate in the normal revision-protected draft and workflow build. The builder anchors the mesh's actual bottom-centre relative to the survey road, appends a non-colliding section, and expands the forward-cell streaming bounds only if the existing loading radius permits it. This is one coarse visual backdrop, not surveyed terrain or a reconstruction of the entire Greece landscape. In-game position, appearance, streaming and FPS are unverified.
