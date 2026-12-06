# Blend Contour drafts

Contour exchanges **`.contour.json` draft files**. Pick a **target** and a **source** from the same LiDAR track; the source painting is added to the target. Repeat with more source files to build up a stage. No account, server or Git is required.

## Make separate drafts

1. Create and mark a LiDAR track. In **Share & Combine → Export or open one draft**, export a starting file and give it to contributors. Everyone opens that file once so the survey, road and track identity match.
2. Paint separate local copies. For example, one person can paint boxthorn and another grass. Use **Save Draft / Ctrl+S** to keep each local painting, then **Export current draft file** to make a shareable file. Export alone does not save the local painting.
3. To combine, open **Share & Combine**, choose **1. Target draft** and **2. Source draft**, review the expected placement count and any conflicts, then click **Blend into target & save**. The combined painting opens in Contour and is saved locally. Export it as a new `.contour.json` file if you want to send it onward or use it as the target for another blend.
4. Build and install the accepted painting separately, after reviewing the installation plan.

The target can already contain work from earlier blends. If the workspace has a different painting for that track, Contour saves it as a recovery draft before opening the selected target. **Drafts** also keeps the pre-blend painting. These checkpoints protect local progress; they are not a live shared workspace.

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

Matching filenames or track titles alone are insufficient. Each file carries versioned track, terrain, road and baseline hashes. Shared files include derived terrain and road data, so check the survey's sharing terms and credits. They exclude game assets, executable tools, original GeoTIFF paths and cooked packages. A recipient needs their own supported ACR installation to build or drive the stage.

This tester preview supports **Low boxthorn and High Grass 01** on imported tracks. Trees, fences and spectators still need asset and build support. Layer assignments are a group agreement today. A multi-user pilot, visual conflict preview and richer contributor history remain on the [roadmap](roadmap.md).
