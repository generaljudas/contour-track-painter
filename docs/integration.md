# Stage generation decisions

## One survey and one owner per installation

A fitted LiDAR survey defines playable geometry. A project holds stable painted IDs and settings. A manual save creates or replaces a named checkpoint with revision checks and recovery. Build freezes its revision. A compatible shared project keeps its identity. Combine appends new IDs after review and preserves the target's settings, removals and previous revision.

Each showcase has a distinct stable installation ID. An editable copy gets a fresh one. The editor hides official projects and the writer checks survey, ordered scene, settings and photo before building under an official ID. The two North Wales routes share placement data and use distinct fitted roads, gates, calls, event layouts and camera plans. The reversed survey has a native Forward slot with a Reverse display label. This keeps one playable direction per world and a unique Quick Drive row. [Data format](../app/sample-data/showcases/README.md)

## Road, start and visual ground

The native writer preserves measured driving surfaces and collision and derives the approach, start, finish, marshal links, sector gates and runoff before scenery. Keep Quick Start at the timing line and Drive to Start 35 m upstream on supported full routes. El Habal – La Noria starts at station 40 m. Both directions of the North Wales survey start at 310 m. The custom gameplay border follows the measured verge. The Ridge call grouping is scoped to the surveyed bends. Unknown custom timing must use its original compatible builder.

Desert Dunes Fill selects continuous gravel, soil and a visual outer ring. Match the verge material, smooth normals across the join and leave the driving mesh intact. Width controls visual extension. A foliage preset never chooses the ground. The renderer uses the same choice with approximate texture blending and shading. Keep [Driver view](driver-view.md) and Plan on a shared edit history. Generated actors and physics need a built stage.

## Shared native geometry and crowd cells

Group repeated vegetation spatially using shared native meshes. Keep buildings in their supported static components. The North Wales survey uses up to 224 native slots per group, with reduced shadows on small vegetation. Ordinary routes and the Hafren survey use 56. Rebuilding a scene without retired slots can change the number of groups. Check every placement ID exactly once, transforms, bounds, stream links, materials and binary readback. Group count and archive size do not measure frame time.

Copy native crowd templates locally with animation, variation, sound and trigger references intact. Earlier static stand-ins lost appearance and behavior. Retain timing-linked marshals. Fit complete groups on measured banks, allow safe omissions and verify the linked five-pole tape assemblies. Missing or null dressing on an old draft stays off. New eligible full routes default to Automatic. The authored layouts reproduce explicit positions even in dense sections. Dense editable copies retain the layout after deletions, rotations of vegetation with circular footprints and other edits that create no obstacles for either planner. New obstacles or changed dressing settings trigger procedural placement. A rotated gantry can move both posts, so it needs a fresh plan.

## Replays follow the final scene

The donor layout follows a different road. Early short cuts caused rapid switching. Use the completed route, timing and painted obstacles to choose longer intervals and protect camera positions before fitting actors. Check the cooked centre spline at roughly half-metre resolution, including the entry and runoff. Test terrain edges, conservative painted footprints, individual spectator and official bounds, signs, posts and ribbon chords. Escaping spectators have different bounds from marshals.

First raise a blocked view within its height budget. On ordinary routes a second position within the same cut must clear the actual finished crowd, scenery and terrain. Search intermediate setbacks when the preferred ones miss a narrow gap. Preserve the final focus targets and write this same plan. Reject occupied positions and unresolved crowd conflicts. Report residual estimates in the audit. Curated views cannot silently move or retain obstructions. Fast hairpins can have shorter intervals. In-game occlusion, tracking and pacing still require observation.

## Rebuild boundaries and recovery

The immutable road key includes writer version, game build, geometry, direction, level and palette. A change invalidates cached terrain even when the draft name is unchanged. A pending installation uses the current writer signature. Rebuild after upgrading. Eligible deletion-only updates can retain verified dressing and replay cells. Moving or adding scenery to a dressed stage or changing the photo, dressing, width, background or timing requires a compatible fresh cook. An older experimental installation may need its original builder.

Loading photos are metadata-free 1920 × 1080 PNG frames in the draft. The private painting contains the local texture. The shared loading table preserves other rows. Check the entire saved photo fingerprint before reusing an archive, including same-name replacement. A clear operation removes the row during an update.

Review the plan against the active game build, managed inventory, source hashes and physical destination. Apply its exact ID only with ACR closed. Preserve ownership, previous files, menu tables and launcher descriptors together. Restore newer dependent changes first. An uninstall retains independent projects and has its own recovery copy. [Architecture and storage](architecture.md) · [Developer checks](development.md)
