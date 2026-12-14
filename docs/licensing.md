# Licensing and distribution status

Contour's original source code and documentation are available under the MIT License. Include the copyright and permission notice with copies or substantial portions. The repository and Windows ZIP both include the license. The components and data below carry their own notices and terms. [MIT License](../LICENSE)

The vendored native cooker and reader include GPL-3.0-or-later code and separately credited components. Adaptations retain applicable upstream terms. The engine's `notices` and `remixer` directories contain the upstream license texts, including the ACR Extra Stages MIT notice. The WebView2 SDK notice and license sit beside the desktop executable.

The Windows package retains Python/NumPy/SciPy/Pillow notices with runtime files, the complete matching Node license, the decoder GPL notice and WebView2 SDK notices. It does not bundle the system WebView2 installer; setup directs users to Microsoft. The manifest records payload hashes and pins. Verify redistribution obligations and provide complete corresponding source/build instructions for each binary release. The public preview includes component notices and source links. Review the terms of the combined distribution and its third-party content before describing any broader redistribution rights.

The GitHub prerelease provides Contour source at its release tag and [portable build instructions](development.md). The bundled ooz-wasm 2.0.0 decoder is distributed with a separate source archive containing its C/C++ source, CMake build files and GPL license. The upstream source is [ooz-wasm at ebed828](https://github.com/SnosMe/ooz-wasm/tree/ebed82851988add824e092dc4db320c8fa39aaca). The packager verifies the published npm archive before extracting the WASM. The pinned [ACR Remixer source](https://github.com/vale981/acr-remixer/tree/36bb09ed3487b1b52a5954679dfe27072a34e3c9) supplies the empty package stub.

Stock game resources and cooked track packages stay on the owner's machine. Share permitted survey inputs/references, recipes and placement edits with source terms and credits. Shared Contour files include derived terrain/road data, so survey-sharing rights apply. Never include player saves, game assets or account data in source/downloads.

The three showcases, short sample and four starter tracks have separate data notices. The starters include derived Welsh Government survey data and fitted road geometry based on OpenStreetMap. Preserve the source, licence and attribution with any exported copy, and review the applicable ODbL terms before public distribution. [Gold Hill credits](../app/sample-data/README.md) � [Welsh starter credits](../app/sample-data/starter-roads/README.md) � [OpenStreetMap terms](https://www.openstreetmap.org/copyright)

Track the rights to first-party and derived code separately, retain required notices in packages and source, and carry geographic attribution into exported data. [The alpha handoff](../app/LIDAR-ALPHA.md) records the IGN/OpenStreetMap example provenance and existing USGS/OSM stage sources.

## Collection

The [showcase data notice](../app/sample-data/showcases/README.md) accompanies the compressed survey, road, scene and layout inputs in the source and portable package. Retain the Welsh Government, DataMapWales and OpenStreetMap credits. The two full-screen photographs are supplied by the project owner with permission for inclusion in the source and beta. That permission is specific to the images. Distribution excludes extracted game art and locally built stages. Before release, verify the exact source snapshot, build scripts, third-party notices and matching decoder source against the files being uploaded.
