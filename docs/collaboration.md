# Blend Contour drafts

Contour exchanges **`.contour.json` draft files**. A shared draft carries the surveyed road, terrain, track identity, common starting painting and the contributor's edits. Choose a **target** to receive changes and a **source** to contribute them. Repeat with more source files to build up a stage. This workflow runs locally through file exchange.

## Make separate drafts

1. Open a prepared starter track or create your own LiDAR route. One person saves a starting draft and uses **Share & Combine → Export or open one draft → Export current draft file** to share it. Each contributor uses **Open a draft file…**, then **Open this shared track** when offered. Opening the same starter separately gives each person a different track identity, so use the exported starting file for a team project.
2. Paint separate copies. One person could paint boxthorn and another grass. Use **Save** or Ctrl+S to keep each local painting, or **Save As…** to try another named version. Then use **Export current draft file** to share a snapshot of the painting on screen. Export and saving locally are separate actions.
3. To combine, open **Share & Combine**, choose **1. Target draft…** and **2. Source draft…**, review the placement counts and any conflicts, then click **Blend into target & save**. The combined painting opens in Contour and is saved locally. Use **Save As…** to give it a name, and export it as a new `.contour.json` file to share it or use it as the target of another blend.
4. Build and install the accepted painting separately. [Build and install a draft](getting-started.md#build-install-and-drive)

The target can already contain work from earlier blends. Selecting a matching pair opens the target for review. If the workspace has a different saved painting for that track, Contour saves it as a recovery draft before opening the selected target. **Drafts** also keeps the pre-blend painting. Each collaborator works in their own workspace.

## Matching and conflicts

| Case | Result |
| --- | --- |
| Different placements | Both retain their positions, rotations, scales and stable IDs. |
| One side changes an existing placement | The change is accepted. |
| Both sides change the same placement or setting | Choose **Keep target** or **Use source** before blending. |
| One side deletes an item the other edits | Choose a version before blending. |
| Same source file is blended again | Its file ID prevents duplicate application. |
| Different survey, road, terrain, track revision or starting painting | The blend is refused before the target changes. |
| Saved painting changes during review | The blend stops; review the files again. |

Each file carries versioned track, terrain, road and baseline hashes. Keep shared files under 64 MiB. They contain derived terrain, road data and placement instructions, so keep the source credits and check the survey's sharing terms. Recipients use their own supported ACR installation for assets and building. Contour's **Project → Export painting file** omits the surveyed road and terrain. Use **Export current draft file** from **Share & Combine** for a portable team draft.

Share a draft using the same supported ACR build so contributors can resolve the selected assets. Road texture width and the 360° background are shared settings, and conflicting edits to them require a choice in the blend. Agree on areas or scenery types to paint before assigning work. A multi-user pilot, visual conflict preview and richer contributor history remain on the [roadmap](roadmap.md).
