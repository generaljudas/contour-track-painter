# Blend Contour drafts

**Share & Combine supports additive blending only.** Choose a **target** draft to receive the painting and a **source** draft to contribute scenery. Both files must come from the same shared track. Each `.contour.json` file carries the road, terrain, painted placements and information Contour uses to compare the drafts.

Choose the draft whose existing scenery, stage dressing, road texture width and 360° background you want to keep as the **target**. If both contributors resized the same 2,000 shrubs, the blend keeps all 2,000 target versions automatically. Any new shrubs in the source are added. If a shrub was erased from just one draft, the copy still present survives. Make final removals after the last blend and save the result.

## Make separate drafts

1. Start from one route. Use an editable showcase copy, the Gold Hill practice area, an existing project or a route made through guided LiDAR import. One person saves a starting draft and uses **Share & Combine → Export or open one draft → Export current draft file**. Each contributor uses **Open a draft file…**, then **Open this shared track** when offered. Use the exported starting file so everyone works on the same track identity. [Import a survey](survey-review.md)
2. Paint separate copies. One person could paint boxthorn and another grass. Use **Save** or Ctrl+S to keep each local painting, or **Save As…** to try another named version. Then use **Export current draft file** to share a snapshot of the painting on screen. Export and saving locally are separate actions.
3. To combine, open **Share & Combine**, choose **1. Target draft…** and **2. Source draft…**, review how many placements will be added, already match or differ, then click **Blend into target & save**. The combined painting opens in Contour and is saved locally. Use **Save As…** to give it a name, and export it as a new `.contour.json` file to share it or use it as the target of another blend.
4. Build and install the accepted painting separately. [Build and install a draft](getting-started.md#build-install-and-drive)

The target can already contain work from earlier blends. Selecting a matching pair opens the target for review. If the workspace has a different saved painting for that track, Contour saves it as a recovery draft before opening the selected target. **Drafts** also keeps the pre-blend painting. Each collaborator works in their own workspace.

## How Contour blends the two drafts

The same rules apply to compatible older drafts. Before saving, you can choose different files or reverse their roles to give the other draft priority. When the source has no new placements, the review shows zero to add and the blend button stays disabled.

| Case | Result |
| --- | --- |
| Each contributor paints different items | The blend keeps both sets of placements, even if two people paint the same asset in the same spot. Each separately painted item has its own ID. |
| Both drafts carry the same placement with identical edits | The blend keeps one copy. |
| A painted item appears in just one draft | The blend keeps the version present, including its position and scale. Erasing it in one draft leaves the other draft’s contribution available. |
| Both drafts carry different versions of the same painted item | The target version stays. The review counts it as a difference and handles all such placements together. |
| Stage dressing, road texture width, 360° background, loading photo or pace-note edits differ | The target keeps its settings. The review names any settings that differ. |
| The source requests removal of original stage scenery | The target keeps its original-scenery removals. The review reports how many additional source removals were ignored. |
| Same source file is blended again | Its file ID prevents duplicate application. |
| Different survey, road, terrain, track revision or sharing checkpoint | Contour requires compatible files before it can blend them. |
| Saved painting changes during review | The blend stops; review the files again. |

Each file carries versioned track, terrain, road and baseline hashes. Large paintings take more memory and time to save, share and build; actual capacity depends on the machine and available resources. They contain derived terrain, road data and placement instructions, so keep the source credits and check the survey's sharing terms. Recipients use their own supported ACR installation for assets and building. Contour's **Project → Export painting file** omits the surveyed road and terrain. Use **Export current draft file** from **Share & Combine** for a portable team draft.

Use the same supported ACR build so contributors can resolve the selected assets. Agree on areas or scenery types to paint before assigning work. A multi-user pilot and richer contributor history remain on the [roadmap](roadmap.md).
