# Licensing and distribution status

Contour is being prepared for an open-source release. A repository-wide first-party license is pending the source/provenance audit; repository access does not grant a new blanket license.

The vendored native cooker/reader stack includes GPL-3.0-or-later code and separately noticed components. Keep those boundaries and notices intact; do not apply a permissive blanket license to derived code. `app/engine/notices` and `app/engine/remixer` retain source license texts. The WebView2 SDK's notices remain under `app/`.

The private tester package retains Python/NumPy/SciPy/Pillow notices with runtime files, the complete matching Node license, the decoder GPL notice and WebView2 SDK notices. It does not bundle the system WebView2 installer; setup directs users to Microsoft. The manifest records payload hashes and pins. Verify redistribution obligations and provide complete corresponding source/build instructions before a community binary release. This locally assembled preview is not a completed public-release license audit.

Stock game resources and cooked track packages stay on the owner's machine. Share permitted survey inputs/references, recipes and placement edits with source terms and credits. Shared Contour files include derived terrain/road data, so survey-sharing rights apply. Never include player saves, game assets or account data in source/downloads.

Before public release, inventory first-party/derived files, choose compatible component licenses, include required texts/notices in source and packages, and document geographic attribution. [The alpha handoff](../app/LIDAR-ALPHA.md) records the IGN/OpenStreetMap example provenance and existing USGS/OSM stage sources.
