# Licensing and distribution status

Contour is being prepared for an open-source release. A repository-wide first-party license is pending the source/provenance audit; repository access does not grant a new blanket license.

The vendored native cooker/reader stack includes GPL-3.0-or-later code and separately noticed components. Keep those boundaries and notices intact; do not apply a permissive blanket license to derived code. `app/engine/notices` and `app/engine/remixer` retain source license texts. The WebView2 SDK's notices remain under `app/`.

The private tester package retains Python/NumPy/SciPy/Pillow notices with runtime files, the complete matching Node license, the decoder GPL notice and WebView2 SDK notices. It does not bundle the system WebView2 installer; setup directs users to Microsoft. The manifest records payload hashes and pins. Verify redistribution obligations and provide complete corresponding source/build instructions before a community binary release. This locally assembled preview is not a completed public-release license audit.

The private GitHub prerelease provides Contour source at its release tag and [portable build instructions](development.md). The bundled ooz-wasm 2.0.0 decoder is distributed with a separate source archive containing its C/C++ source, CMake build files and GPL license. The upstream source is [ooz-wasm at ebed828](https://github.com/SnosMe/ooz-wasm/tree/ebed82851988add824e092dc4db320c8fa39aaca). The packager verifies the published npm archive before extracting the WASM. The pinned [ACR Remixer source](https://github.com/vale981/acr-remixer/tree/36bb09ed3487b1b52a5954679dfe27072a34e3c9) supplies the empty package stub.

Stock game resources and cooked track packages stay on the owner's machine. Share permitted survey inputs/references, recipes and placement edits with source terms and credits. Shared Contour files include derived terrain/road data, so survey-sharing rights apply. Never include player saves, game assets or account data in source/downloads.

The shipped sample and five starter tracks have separate data notices. The starters include derived Welsh Government survey data and fitted road geometry based on OpenStreetMap. Preserve the source, licence and attribution with any exported copy, and review the applicable ODbL terms before public distribution. [Gold Hill credits](../app/sample-data/README.md) · [Welsh starter credits](../app/sample-data/starter-roads/README.md) · [OpenStreetMap terms](https://www.openstreetmap.org/copyright)

Before public release, inventory first-party/derived files, choose compatible component licenses, include required texts/notices in source and packages, and document geographic attribution. [The alpha handoff](../app/LIDAR-ALPHA.md) records the IGN/OpenStreetMap example provenance and existing USGS/OSM stage sources.
