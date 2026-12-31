# Editor workflow review

Source preview · 29 December 2026 · [Using the new controls](getting-started.md#source-preview-controls) · [Current download](status.md)

On the smallest desktop window, the original library left 17 pixels for assets. The route finish button could sit behind the Wizard invitation. Reaching the brush radius required scrolling past stage settings even at 1400 × 900. In the embedded Free Draw editor, changing height meant scrolling the road out of view.

The revised workspace separates **Brush** from **Stage**. The library keeps search, collection and category visible. **Filters** holds size and test status, with a count for non-default choices. Object transforms move into the right panel until the author expands the map. Chat takes the library column in narrow windows. The first-track guide has its own row in the editor.

## What changed on screen

The comparison used the same 1.24 km synthetic survey, desert palette and local catalog, first at [the previous source revision](https://github.com/generaljudas/contour-track-painter/commit/f2f9f3412ad5a4ae76c5f555dcae5f10da211487) and then with the new controls. Measurements are CSS pixels in headless Edge with the guide and chat closed and the default panel split. Cards count when a hit test at their centre reaches the card. Radius is the top of the slider relative to the top of the client area. A value greater than the window height puts it off screen. The map rectangle includes its floating tools.

| Client area | Grid height | Card centres | Radius position | Map size |
| --- | --- | --- | --- | --- |
| 834 × 561 | 17 → 278 | 0 → 6 | 1069 → 235 | 428 × 326 → 436 × 389 |
| 960 × 600 | 56 → 315 | 2 → 8 | 1069 → 235 | 554 × 379 → 538 × 426 |
| 1024 × 640 | 96 → 355 | 2 → 8 | 1069 → 235 | 618 × 419 → 602 × 454 |
| 1152 × 648 | 117 → 363 | 2 → 8 | 999 → 235 | 653 × 427 → 704 × 462 |
| 1280 × 680 | 149 → 375 | 4 → 8 | 999 → 257 | 781 × 459 → 813 × 475 |
| 1366 × 768 | 237 → 463 | 6 → 10 | 999 → 257 | 867 × 547 → 867 × 563 |
| 1400 × 900 | 356 → 555 | 8 → 12 | 1056 → 409 | 901 × 679 → 889 × 695 |
| 1536 × 864 | 320 → 519 | 6 → 10 | 1056 → 409 | 1037 × 643 → 975 × 659 |
| 1920 × 1050 | 506 → 705 | 10 → 21 | 1056 → 426 | 1421 × 829 → 1334 × 845 |

The larger side panels cost horizontal map space at several sizes. Drag the edges to set a split. The editor remembers both widths in the local profile and temporarily constrains them as the window shrinks. With keyboard focus on an edge, left or right moves it 12 px. Shift reduces the step to 1 px. Home or a double-click restores both defaults. F expands the map. Personal layouts, Favourites and recent messages do not change a shared draft.

## Finding similar assets

On one local installation, 738 of 6,196 available catalog entries shared a display name with another entry. Comparing only the first 14 characters grouped 5,277 entries with at least one other item. The test counts prefixes. The actual number of visible letters depends on the panel width. Every name and source caption pair in the new list was distinct. The original source path remains available above the larger preview.

In **All installed** at the default size setting, the old search returned 243 matches for `Hafren North` and none for `North Hafren`. Both queries now produce 313 matches on this installation. Folder names can match even when the title uses an abbreviation. Searching `Wales embankment 0103` returned two results, one mesh and one material. The group, folder, size, test and favourite filters still apply. Folder and asset names are clues to identity. Neither proves that the object can be built or driven past safely.

The [layout check](../build/CheckEditorLayout.cjs) exercises the full-name list, the preview, quick favourites, keyboard focus, page boundaries and a search while the old preview closes. The local catalog check also compared same-name shrubs from four folders, checked a recovered landscape on a short screen and moved through assets with the rotation held at 15 degrees. Closing a preview restores the current result unless another search has already taken focus.

## Finding a saved painting

The previous Drafts dialog placed all saved paintings in a scroll list with no search. One local workspace held 54 drafts. With 360 draft summaries in the layout fixture, the new dialog renders 24 cards initially and adds 24 at a time. Search uses the loaded summaries, matches terms across the draft and route names, and ignores accents. The current route filter uses the stage ID, so two routes with the same label remain separate. An active named draft is identified in the list.

The eight-size browser check covers the visible search, route filter and recovery entry, plus keyboard focus in search and on the first result. It loads more entries without replacing earlier cards. Tests also cover returning to an empty filter, switching routes, cancelling a route switch and reopening a deleted draft. The saved file, route and installation review still use their existing checks.

## Asset previews

The library previously discarded an entire model when one material could not be read. The source preview retains readable sections, shades missing parts in grey and labels the result. If only the vertex and index data are readable, the inspector can still rotate a shape. Material tiles can also sample a referenced or streamed colour. A colour sample cannot reproduce the full layered material. The native writer still requires the original streams and sections.

On one local catalog, 170 of 1,252 entries in the terrain category exposed a supported resident colour sample. The wider lookup found 961 more. The remaining 121 included effects and physical materials. Some entries in this category are unsuitable for painting a road.

With meshes and textures in memory, rendering all 13 textured Field kit models at 0°, 45° and 180° took 13.13 s on [the previous source](https://github.com/generaljudas/contour-track-painter/commit/3bb9cd40e07d1d4db7a6b0fbf85b3dc45f5a406f) and 2.03 s with bounded scan conversion. All 39 decoded RGBA images matched pixel for pixel. Timings include PNG encoding. These local measurements say nothing about gameplay frame rates.

To include stock reads, request the first 36 available catalog entries in each ecosystem in catalog order. Use two preview workers and a fresh cache directory per run. Clear in-memory preview caches for the disk pass. One paired run on the same machine gave the following elapsed times, with the catalog already loaded. File system caches and other work can affect these times.

| Ecosystem | Earlier, empty cache | New, empty cache | New, read from disk | Earlier errors | New labels |
|---|---:|---:|---:|---:|---|
| Desert Gravel | 16.15 s | 7.85 s | 74 ms | 2 | 1 shape, 1 partial |
| Forest Gravel | 25.82 s | 7.04 s | 114 ms | 3 | 2 shapes, 1 partial |

The browser pass exercised a town, a shrine, an olive tree, two ground materials, a material without a swatch and an unreadable mesh. It also changed rotation rapidly and checked that the explanation, controls and image fit at 834 × 561. Repeat with a different game build when updating the catalog.

### Landscape pieces

The inspector and Driver view now share the same surface checks. A loose index match inside the vertex data can represent a few triangles from a much larger mesh. When the native reader rejects the model and the first list misses vertices, the preview can use the index list directly after a verified native colour stream. It requires the expected index width and length, complete coverage of all vertices, contiguous material sections, matching vertex bounds per section and a valid UV stream. A recovered view carries a **Preview only** notice. The writer still uses the ordinary native reader.

The local check found 106 such pieces across 174 sections. The first lists covered 1,675 triangles. The verified surfaces covered 2,379,602. The corresponding Driver packets matched all section bounds and vertex counts, and the regular native reader continued to reject the same 106 inputs. Of 6,196 default thumbnails, exactly those 106 changed. All 47 that had shown an empty projection now had visible geometry. The [read-only catalog check](development.md#check-the-stock-reader) counted 2,609 textured models, 598 partial models, 1,704 shapes, 1,131 colour samples, 33 unreadable meshes and 121 materials without a sample.

The short-window check included a long Monte Carlo piece name, all four views, rapid rotation, an unavailable model and the recovery warning. Use **Top down** for a footprint. A flat patch can all but disappear in **Side view**.

## Workflow matrix

The inventory on opening the survey found 261 distinct control IDs among 347 elements, including hidden dialog controls, compound details, map canvases and repeated asset cards. Counts vary with stage capabilities and results. This inventory identifies the paths to exercise. It does not count every combination as tested.

| Author's task | What to check | Evidence and boundary |
| --- | --- | --- |
| Start for the first time | Guide visible, next step in reach, dismissal and project shortcuts | Guide-on and returning fixtures. Guide and Wizard introductions no longer cover the finish or brush controls. |
| Reopen a project | Search tracks, filter drafts by name and route, recover a draft, handle conflicts and resume a named painting | Layout checks with 360 summaries at eight sizes and a round trip on a disposable track. State tests cover conflicts, recovery and changing tracks. |
| Choose a starting route | Free Draw, survey, showcase and Practice Area with and without guidance | All four panels opened. Installation and switching a live managed stage are separate checks. |
| Draw or resume a road | Example, profile zoom, endpoint heights, sculpt, banking, undo, save, continue or leave | Browser exercised the real embedded frame. At 834 × 561, the frame measured 494 px high, with a 209 px plan and an 86 px elevation canvas. Save, dirty warning and resume passed. |
| Import a measured route | Trace, insert, delete, undo, GPX fit, review, scale, reverse, credit, trim and return | Synthetic projected GeoTIFF and GPX reached fit, reverse, scale and guide adjustment via the picker callbacks. Unit tests cover invalid tiles, gaps, sections, trimming and source limits. No system picker or real-world survey approval was exercised here. |
| Choose and identify scenery | Search from home or editor, rotate a preview, filter, reset, star, return, keyboard selection, missing artwork | Browser tests covered both entry points, profile persistence, empty lists and filter reset. Unsupported materials need an explicit preview notice. A preview cannot certify how ACR renders the asset. |
| Paint and remove | Scatter, single placement, fence, terrain, erase scope, sampling, layers and map visibility | Disposable painting, layer selection, erase scope and undo checked in browser. Related editor tests cover fences, fine details, highlighting and placement math. |
| Navigate | Fit, WASD, start and finish, profile, large tools, custom labels, half-way, expanded view and panel resize | Hit tests at multiple sizes, real mouse drag, keyboard movement, shrink and restore, reload and reset. Camera controls follow the rendered toolbar height. |
| Visit or edit an object | Place, Select, multi-select, transform, duplicate, fixed event items and blocked ground | Place, typed controls, expand and generated group selection checked in browser. [Driver view](driver-view.md) and the geometry tests cover transforms and restrictions. |
| Fill the route | Ecosystem, custom fill, cancellation, site filters, keep a site, shuffle, apply, visit, undo and redo | A survey run reviewed three sites, kept one, shuffled, applied, selected a 319-object group and reversed the fill. [Landmark verification](landmarks.md) covers offline cooking. |
| Finish the stage | Dressing density and options, loading photo, road width, background, active stage capabilities | Inspector and keyboard routing exercised. The real photo picker, final driving surface and display in ACR require separate checks. |
| Use personal tools | Chat, prompt, local layout, draft tool, preview, undo, discard, keep, saved spacing and a chart | Hidden WebView2 host with a simulated provider and the bundled worker. No remote assistant conversation. Two disposable surveys each retained 16 placements after a draft round trip. |
| Save or collaborate | Name a first draft, update, Save As, Share & Combine, file import and export | Browser exercised two creations, one update, reopen, menu navigation and dialog focus. State and backend tests cover revision guards and compatible bundles. |
| Build, install or recover | Review the selected revision, omissions, replacement confirmation, progress, error, cancel, release recovery | Browser opened review and recovery panels. Installation actions were blocked in the layout harness. Offline tests use isolated receipts and fixtures. |
| Change camber | Installed road picker, unavailable stage, preview, review and leave | Browser verified the missing-installation path. The separate camber tests cover geometry and state. A drive is still needed for grip, surface and appearance. |
| Troubleshoot a warning | Read the full status, recent messages, help and shortcuts | Long save messages and the recent list checked. The list keeps up to 24 messages in the current window, in memory. |
| Restart or update | Save before closing, discard, cancel, busy build and failed save | [Update tests](../app/test_app_update_ui.mjs) and the desktop update fixture. No live editor update or replacement. |

## Recheck a change

1. Run the [offline suite](development.md) including [workspace unit tests](../app/test_workbench.mjs). For a quick editor run use `python -B build/OfflineChecks.py --ui-only`.
2. With Node.js 24, Playwright available to Node and Edge installed, run `node build/CheckEditorLayout.cjs`. The [optional layout test](../build/CheckEditorLayout.cjs) uses local files and a synthetic survey. It checks Plan, Stage, filters, placement, large tools, expanded view, chat and Project at eight sizes, then the embedded sketch. The practice palette has four items and no ecosystem description. Its exact grid heights differ from the catalog measurements above. The test checks minimum usable room and accessible targets. Playwright is a development dependency only.
3. Run [personal tool validation](development.md#personal-tool-validation) against fresh host output. Check narrow windows with the extra route strip, larger tools, custom labels and an active assistant. Recheck compact and large asset cards.
4. Before release, use a physical Windows desktop at multiple DPI settings, non-English keyboard layouts and a screen reader. Check both a clean profile and an upgrade. Run a long editing session with a real large draft, notifications, loss of graphics context and recovery. Review in ACR separately. No completion-time study with independent stage authors or live FPS measurement is claimed here.

## Desert 360 foliage (source only)

For a standard Desert Dunes Fill surround, run Greece Style Fill again, save the draft and rebuild. On a 16 m verge the cook continues the outer verge planting rates to 32 m on each side, then thins vegetation across the hills. The surround can carry foliage up to 54 m beyond the editable edge. Terrain slope, spacing and landmark clearances affect actual counts. This additional scenery appears in the built stage. Existing drafts retain their saved interior placements. Imperial Dunes and Welsh Forest have separate planting rules.

Both standard Desert 360 and Imperial Dunes now add a separate layer of boxthorn and occasional Aleppo pines on full editor builds with Greece Style Fill. It overlaps the near planting and extends up to 450 m from the road. Stands thin out across the final hills, with open ground between clusters. This layer uses the actual surround mesh and excludes steep faces and landmark clearances. Placement range describes where plants can grow. The game controls how far away they remain visible.
