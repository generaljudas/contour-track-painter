# Starting from a rally road

Contour currently has two starting points: the bundled short Gold Hill experiment, or a LiDAR-derived ground GeoTIFF and a route you mark yourself. Neither gives a new creator a choice of ready-to-paint rally roads. An ACR stage installed by Contour is the *driveable output*; it is not the paintable source that appears in Contour's track selector.

## What the recent Wales experiment required

The three longer Dyfi/Gartheiniog experiments were prepared from native 1 m Welsh Government bare-earth LiDAR ground cells and OpenStreetMap forest-road guides. The process was:

1. Find continuous, promising roads and check public ground-survey coverage and licence terms.
2. Crop ground GeoTIFF cells without resampling; record their source and hash.
3. Align the mapped route to the road bench visible in the ground survey. A map centreline alone did not reliably follow the driveable surface.
4. Reject missing ground, folded road geometry and extreme camber; shorten or move endpoints around unsuitable sections. Keep start, finish and timing gates on a coherent route.
5. Cook the complete Contour stage, check collision/spawn/timing and drive it in ACR. Driving feedback still decides whether a route is worth painting.
6. Export a portable `.contour.json` source project with the survey, road, starting painting and credits. Install the cooked game files separately through a reviewed plan.

The experiment produced three unpainted source projects: **Dyfi West – Forest Traverse** (4.79 km), **Gartheiniog – Ridge Stage** (4.31 km), and **Dyfi – Long Descent** (6.82 km). The local test artifacts include source bundles, attribution and geometry audits. These are test candidates, not an approved public starter pack. The user has driven the installed routes; detailed quality and performance acceptance has not yet been recorded.

## Bare ground before painting

The three longer routes drive well according to the tester, but their unpainted off-road ground still looks poor. Their installed preview 14 builds used the original Elatia terrain material for soil and backdrop. A separate short-route pilot blended four WalesShared textures into a visual ground atlas and the tester preferred its starting appearance. That pilot was opt-in, limited to a terrain span under 500 m, and was not included in preview 14; it cannot simply be toggled on for a 4–7 km route.

The intended fix is a dependable Wales-style **default generated during the base ground build** for this ecosystem. Generate masks or blending from each new route's road and terrain, keep the recipe with its project and shared source file, and verify the whole route in ACR. Painters should start with reasonable bare ground before placing scenery. Once multiple proven ground styles exist, an optional choice could be added; choosing a material is not a prerequisite for the first painting workflow.

## Intended creator workflow

1. Choose a ready-to-paint road from a **Starter roads** library, or import a compatible ground GeoTIFF and mark your own route.
2. Contour creates a paintable project in the creator's workspace. The track selector lists these local projects and shows length, source and readiness. It does not imply the stage is installed in ACR.
3. Paint and save named drafts. Export `.contour.json` files for teammates; combine work only when the survey, road and shared starting painting match.
4. Build a saved draft, review the installation plan, install with ACR closed, then drive from Quick Drive.

The proposed library should distribute **portable source bundles plus a small manifest**, independent of cooked ACR files and user paintings. Each entry needs a plain name, location, road and timed lengths, survey resolution, source URLs, licence/attribution, file hash, readiness status, and known driving limitations. The app should verify the hash, show provenance, and import without replacing an existing project. A route can be marked *candidate*, *driven*, or *accepted* only from recorded evidence. Public redistribution needs the open-data and OpenStreetMap attribution/licence review to be completed first.

Until that library exists in the UI, open a `.contour.json` candidate through **Share & Combine → Export or open one draft → Open a draft file → Open this shared track**. The project then appears in Contour's top-left selector. This imports authoring source only; installing the ACR stage remains a separate Build & Install step.
