# Photographs while local stages load

## Choose a photo in Contour

1. Open a LiDAR track and find **Loading photo** near the top of the inspector.
2. Click **Choose photo…** and select a PNG, JPEG or WebP from Documents or another folder. Use a still image of up to 32 MB. The preview shows the framing Contour will build. A 1920×1080 photograph fills a 1080p loading screen. Other aspect ratios keep the full photo with black margins as needed.
3. Use **Save** to update the current draft or **Save As…** for a separate version. Contour copies the picture into the draft, so moving the original file later is fine. Use **Change photo…** or **Remove photo** to edit the selection.
4. Open **Build & Install** and build the draft. Review the loading photo in the build summary. Close ACR and select **Install this draft** or **Update installed stage**. The photo appears when ACR loads that local stage.

An exported painting or shared draft includes the selected photo. Share it only if you want recipients to receive a copy. **Share & Combine** keeps the target draft’s photo when it blends scenery. Use the current Contour version to open files that contain a photo.

To remove a photo from ACR, choose **Remove photo**, then save, build and install. Manage separate forward and reverse projects in their own drafts. Contour includes the photo in the painting package and its loading row in the reviewed menu. What you see in ACR follows the installed build, so changes in the editor take effect after installation. An uncompressed loading photo adds about 63 MiB to the painting package.

Routes with a custom start and finish still require their original stage cooker.

## Earlier standalone overlays

The commands below maintain the earlier standalone format. Use the editor for new photos.

ACR looks up the track ID in `DT_LoadingScreen`. A custom Contour track needs its own row there; inheriting a stock track's menu registration alone leaves a black background.

`app/loading_screens.py` adds the selected custom track IDs and verifies the resulting table and archive by reading them back. For the 1080p loading screen, ACR displays the center 3840×2160 texels of its 7680×2160 background at half scale. The tool fits each photo into that area and preserves its aspect ratio. A 1920×1080 source fills the screen with one source pixel per screen pixel. The uncompressed UI texture needs about 63 MiB per distinct photo. Ordinary stage rebuilds keep the separate overlay installed.

Create a local JSON object mapping **exact installed track IDs** to photograph paths. Use the world IDs from Quick Drive's verified custom-stage descriptors, rather than stock Hafren IDs or display titles. Forward and reverse stages with independent world IDs each need an entry. Multiple IDs can use the same photograph. Keep this mapping, photographs and generated files outside Git.

```powershell
python -B app/loading_screens.py prepare --photos '<local photos.json>' --output '<fresh workspace build folder>'
```

Review the track IDs and source-photo hashes under `photos` in `install-plan.json`. The plan lists the affected rows and exact files. The generated `preview-*.png` files sample the visible center of each cooked texture at 1920×1080.

With ACR closed, apply the exact reviewed ID:

```powershell
python -B app/loading_screens.py apply --plan '<build folder>/install-plan.json' --approval '<exact plan_id>'
```

The tool uses a separate ownership receipt under the workspace's `engine-state/loading-screens/`, checked backups, the shared installation lock and the existing transactional file swap. It rejects unmanaged conflicting loading-art overrides, stale ownership and modified files. A later partial update retains the other photographs. Keep build folders for recovery and restore updates in reverse order:

```powershell
python -B app/loading_screens.py restore --plan '<build folder>/install-plan.json' --approval '<same plan_id>'
```

Run `python -B -m unittest test_loading_screens` from `app/` with isolated profile/workspace variables. Binary and fixture checks do not establish in-game appearance; verify the photo while each target loads in a local session.
