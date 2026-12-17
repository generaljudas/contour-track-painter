# Showcase project data

The names pay tribute to Sinaloa. [El Habal – La Noria](https://tics.mazatlan.gob.mx/tourist/es/turismo-rural/9) uses the Hafren survey. [Pánuco – Copala](https://www.sec.gov/Archives/edgar/data/1796073/000106299322010617/exhibit99-1.htm) uses the North Wales survey. Both are fictional desert stages built on Welsh road geometry. Keep the survey keys and installation IDs stable when editing display titles. Contour reads the required meshes, templates and materials from the player's own supported ACR installation at build time. The two project loading photographs are included by permission for distribution with Contour. This notice grants no separate rights in the images or in ACR.

## Survey and map credit

Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Elevations come from the Welsh Government National LiDAR Survey 2020–2023, 1 m bare earth model, via [DataMapWales](https://datamap.gov.wales/maps/lidar-data-download/).

Road guides © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright). The derived road databases are supplied here under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Keep the credits, terms and access to the corresponding data with shared projects. The survey files include map way IDs, source hashes and processing notes. Edits include cropping, fitting roads to the measured bench, widening and scaling corridors, setting timing and reversing the North Wales run.

## Format

Read `catalog.json` for stage IDs, direction, checksums, expanded byte lengths, expected gate distances, baseline cell counts and native actor totals. Verify compressed SHA-256 before gzip decoding. Concatenate numbered parts in ascending order, beginning at zero. Each survey contains the sampled terrain, fitted road and source metadata.

Placement rows hold ID, asset reference, X and Y in metres, scale, angle in radians and radius. The two North Wales routes share a base painting. Forward skips omitted and superseded IDs and inserts its overrides at their original indices. Keep the stable order. `scene_sha256` covers the ordered ID, asset and five numeric fields serialized by `showcases.scene_hash`.

Each stage has its own layout. It includes the selected surroundings and road width, event poses, removals, native template references, spectator locations, officials, reactions, signs, tape, and complete replay intervals and targets. Locations use survey metres, station and lateral offsets. Only the local native writer translates these into game resources. Treat a survey or layout change as a new edition. Recheck both stages after changing a shared file and assign a new official identity for incompatible changes.

The approved Forward Pánuco edition retains the public survey and installation ID. Its layout records the final hairpin foliage, eight updated spectator poses and saved pace-note edits. The previous recipe remains available for existing editable copies and verification when advancing an official draft.

El Habal adds 160 cross sections to the original driving surface, extending the last tangent by 368 m in plan. The new road is a designed continuation across the same 1 m elevation survey. A crowned gravel lane blends into measured ground within 18.4 m of the centre. The layout moves nine event fixtures and 25 spectators, adds 31,097 scenery placements, eight tape spans and two camera cuts. The locked project reads the new road in memory after matching the previous survey hash. Older editable copies keep their original road, layout and timing. For both full stages the catalog distinguishes the authored candidate totals from the active spectator and runner counts after the bank and escape checks. No driving acceptance has been recorded for these changes.

## FENCING/CONES TEST

This short stage uses the USGS CO DRCOG 3 2020 public-domain survey excerpt and OpenStreetMap Gold Hill Road way 944673384. Retain the OpenStreetMap ODbL credit above. The release carries the prepared survey, timed route and 24 placement references. See the [Gold Hill data notice](../README.md) for the full source and derivation.

## North Wales hillside

The North Wales stage uses derived heights outside the playable corridor. The visual mesh uses 13 m and 27 m sampling bands close to the surveyed edge and the pre-trim landscape centre beyond them. The hillside file contains the ordered grid hash, exterior indices and 25,645 blended heights in metres. The road and collision stay independent. Keep these measurements under the same survey credits. To reproduce them from the original hash-matched 1 m DTM crop, run `python -B build/RidgeHeights.py <crop.tif> <new-output.gz>` from the source tree. Verify the exterior grid before updating the catalog. The desktop application uses the supplied heights directly.
