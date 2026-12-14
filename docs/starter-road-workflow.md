# Starting from a rally road

Open **New Track**, choose a road under **Ready-to-paint rally tracks**, and click **Open starter track**. Contour opens the entire surveyed route as a fresh project. You can start painting immediately, then **Save** and use **Build & Install**. Open the same starter again to make a separate project. To continue an existing project, select its **LiDAR route** and open its saved draft instead. [First track walkthrough](getting-started.md)

| Included starter | Full road | Timed section |
| --- | ---: | ---: |
| Hafren Ridge Forest | 5.36 km | 5.22 km |
| Hafren Long Forest | 11.37 km | 11.24 km |
| North Wales Forest Run | 12.77 km | 12.64 km |
| North Wales Forest Ridge | 8.41 km | 8.28 km |

The four routes are driving-test candidates. North Wales Forest Run has a short section of about 31% grade roughly 3 km into the road. The short **Gold Hill Road sample** is also available for a quicker experiment. [Tester evidence](preview-0.2.md)

## What comes with a starter

Each starter contains the fitted road and derived ground samples needed to paint and build it. The original GeoTIFF and installed game files are separate. Contour gives the project a new stage identity so its game installation can coexist with another copy. The initial painting is empty. New projects start with **Desert Dunes Fill**. The build blends Elatia gravel into soil that continues onto the dunes. Choosing **No added background** keeps the Wales off-road treatment. [Starter data, credits and terms](../app/sample-data/starter-roads/README.md)

To work together, one person opens a starter and shares a `.contour.json` export before everyone begins painting. Sharing propagates the same project identity and starting painting, which the merge requires. [Share & Combine](collaboration.md)

## Prepare a road from your own scan

Custom LiDAR import is coming to the desktop editor. For scripted creation today, the automation API accepts a supported bare-earth GeoTIFF, route points and a physical road width. Choose `test` for a small painting area or `full` for the whole marked route. Both build with a gravel driving surface. Keep your source scan and its credits for future re-imports. [Input requirements and limits](../app/LIDAR-ALPHA.md)

The starter roads were prepared from native 1 m Welsh Government LiDAR ground cells and OpenStreetMap road guides. The guides were aligned to the actual road bench visible in the survey. Missing ground, folded road geometry, steep slopes and high camber led to route adjustments or rejection. Building the final routes checked the generated road, collision, spawn and timing. A drive assesses how those sections feel in ACR.

Direct LAS/LAZ import, larger survey preparation, and assisted road selection and fitting are tracked together in [Full LiDAR file support](roadmap.md#future-goal-full-lidar-file-support).

See the [Clocaenog forest autofill drive review](forest-autofill-drive-review.md) for the retired starter and the checks for future forest routes.
