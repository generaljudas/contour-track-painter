# Alpha setup and first track

Contour currently runs in a configured development environment. A repository ZIP alone is not an installable app. The community package is a roadmap task; until it exists, use [developer setup](development.md) with the existing authoring dependencies.

## Create and test a track

1. Open the configured desktop build and choose **New Track**.
2. Select a north-up, single-band LiDAR-derived ground GeoTIFF in metre coordinates and elevation units. Confirm the source. Preserve its original file and credits.
3. Mark the road on the elevation preview and choose the physical width. Select **Quick test patch** or **Full marked route**. The app samples actual ground elevations; it does not discover the road for you.
4. Paint with Low boxthorn or High Grass 01. Adjust radius, density, randomness and scale. Use WASD and its speed control to navigate; undo/redo works without building.
5. Choose **Save Draft** or **Ctrl+S**. Closing or switching with unsaved changes should warn before discard. Build saves its own frozen checkpoint, allowing painting to continue separately.
6. Open **Build & Install**. When the build is ready, inspect its draft, destination and replacement details. Close ACR and approve the exact plan through **Install this draft**.
7. Drive the track under offline Free Practice. Inspect contact, start/finish/reset, materials, vegetation interaction, lighting, streaming and performance. Restore/recover through the managed installer when needed.

The test mode's paint area is about 18.288 m, with roughly 40 m of measured approach and runoff on each side. It provides a quick iteration area while retaining the surrounding gameplay setup and a fixed base-world build cost.

## Important distinctions

Physical road width is chosen when creating a route. The inspector's **Road texture width** is a visual extension, up to 12 m extra per side. It does not widen the physical driving surface or edit route alignment.

The alpha uses Wales/Hafren for the tested gameplay/menu template and Elatia gravel/ground for appearance. A different scenery theme also needs compatible materials, physical surfaces and validation. Unsupported presets are not hidden working features.

The latest imported example was installed and verified locally; a drive result is still pending. Ajo's accepted performance is evidence for its driven configuration, not a guarantee for every new stage or machine. [Exact input limits and evidence](../app/LIDAR-ALPHA.md)
