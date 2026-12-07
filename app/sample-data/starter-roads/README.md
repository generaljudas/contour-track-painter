# Starter-track survey data

These five candidate roads contain derived ground samples and fitted road geometry from the Welsh Government National LiDAR Survey 2020–2023, 1 m DTM. Contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Source: [DataMapWales LiDAR download](https://datamap.gov.wales/maps/lidar-data-download/).

Road guides contain information from OpenStreetMap, © OpenStreetMap contributors, available under the [Open Database License 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Way IDs and survey credits are preserved in each track's metadata. Changes include cropping, route selection, fitting the mapped guide to the surveyed road bench and trimming endpoints. The compressed files contain derived survey and road authoring data. [OpenStreetMap attribution](https://www.openstreetmap.org/copyright)

These tracks are candidates pending the user's full driving assessment. North Wales Forest Run includes a short steep section reaching approximately 31% grade. Redistribution and first-party licensing still require review before a public release.

## Update the catalog

1. Start from a full, surveyed Contour route with a verified driveable corridor. Use `stage.json`, `sample.json` and `road.json` from its authoring workspace. Preserve source hashes, processing notes, map way IDs and attribution. Remove local paths and personal information.
2. Store those documents under `metadata`, `sample` and `road` in a `contour-starter-road/1` JSON object. Compress it as UTF-8 JSON in `<id>.json.gz`. Use a stable lowercase ID with hyphens.
3. Add or update the entry in `manifest.json` with its name, full road length from the last `road.station` value, compressed file SHA-256 and uncompressed byte count. Verify the compressed file before packaging.
4. Open the road in an isolated workspace using `stage.create_starter` and compare the geometry and length with the source. Build from a saved test draft. Record driving observations separately from geometry and package checks. [Contributor setup](https://github.com/generaljudas/contour-track-painter/blob/main/docs/development.md)
