# Stage generation decisions

## One survey and one owner per installation

A fitted LiDAR survey defines playable geometry. A project holds stable painted IDs and settings. A manual save creates or replaces a named checkpoint with revision checks and recovery. Build freezes its revision. A compatible shared project keeps its identity. Combine appends new IDs after review and preserves the target's settings, removals and previous revision.

The guided import keeps the source, review and saved route separate. Check classification, projection and coverage before fitting. The author confirms LiDAR ground, supplies or traces a guide, reviews a fit and chooses the extent, direction, scale and any local elevation repair. Creating a new reviewed route assigns a new identity. [Architecture](architecture.md#survey-review)

Each showcase has a distinct stable installation ID. An editable copy gets a fresh one. The editor hides official projects and the writer checks survey, ordered scene, settings and photo before building under an official ID. Pánuco – Copala uses the fitted forward North Wales survey and its authored timing, calls, event layout and camera plan. Each showcase has one playable direction per world and a unique Quick Drive row. [Data format](../app/sample-data/showcases/README.md)

## Road, start and visual ground

Standard long imports reserve up to 350 m of measured road after the flying finish, leaving up to 343 m to the native stop trigger. Preserve at least 3 km of timed driving when extending the previous 120 m allowance. Short roads, authored runouts, showcases and custom timing retain their rules. The preview and cooker use the same override. The cache key includes the target distance and an earlier finish invalidates reuse if its sector stations or surveyed runout disagree. Timing changes require a new world, gates, pace notes, dressing and menu distances.

The native writer preserves measured driving surfaces and collision and derives the approach, start, finish, marshal links, sector gates and runoff before scenery. Keep Quick Start at the timing line and Drive to Start 35 m upstream on supported full routes. El Habal – La Noria starts at station 40 m. The new 368.11 m section extends the driving mesh, collision, shoulders and terrain. The flying finish is at 6,240 m. Stop control is at 6,522.81 m, seven metres from the end of the road. The finish arch, advance signs, finish boards, sponsor board, stop boards, tent, replay cuts, sector lengths and menu follow the extended route. Earlier editable copies keep their own poses, cuts and timing. Pánuco – Copala starts at 310 m. The custom gameplay border follows the measured verge. The Ridge call grouping is scoped to the surveyed bends. Unknown custom timing must use its original compatible builder.

Fit the start and finish gantries to the timing stations on ordinary full routes, with paired boards when an arch has insufficient clearance. The visible course markings use their own native cells and stay independent of spectator density. Clear duplicate gantries and background marshals from the donor timing cells while preserving the linked gameplay officials. Authored showcase fixtures keep their verified layouts.

Desert Dunes Fill selects continuous gravel, soil and a visual outer ring. Match the verge material, smooth normals across the join and leave the driving mesh intact. Width controls visual extension. A foliage preset never chooses the ground. The renderer uses the same choice with approximate texture blending and shading. Keep [Driver view](driver-view.md) and Plan on a shared edit history. Generated actors and physics need a built stage.

## Shared native geometry and crowd cells

Group repeated vegetation spatially using shared native meshes. Keep buildings in their supported static components. The North Wales survey uses up to 224 native slots per group, with reduced shadows on small vegetation. Ordinary routes and the Hafren survey use 56. Rebuilding a scene without retired slots can change the number of groups. Check every placement ID exactly once, transforms, bounds, stream links, materials and binary readback. Group count and archive size do not measure frame time.

Copy native crowd templates locally with animation, variation, sound and trigger references intact. Earlier static stand-ins lost appearance and behavior. Retain timing-linked marshals. Fit complete groups on measured banks, allow safe omissions and verify the linked five-pole tape assemblies. Missing or null dressing on an old draft stays off. New eligible full routes default to Automatic. Ordinary Greece autofill pebble patches up to scale 3 are ground cover. Keep larger and hand-painted patches in the obstacle checks.

Fit crowd barriers along the occupied bank, then compare both verges for exposed edges and mark bends where space allows. Crowd placement checks slope, drop and the view to the road. Tape checks the terrain, lane, escape paths and camera clearance. Preview and cooking use the same planners, so a scenery edit that changes those clearances can require a new plan.

Use the native approach spawn for the guide’s Start event. Place ComeCloser along the surveyed approach. Resolve both events relative to the grounded body and check the links after packing. The driver still needs to check first-frame visibility and the moving feet.

The original showcase layouts supply candidate positions. Apply the same drop, bend and escape checks to both authored and automatic dressing. Keep each baked group together. Omit the runner and its child trigger together if no strip fits. The group’s static contact volumes use ACR’s RespawnBoxComponent. Each runner retains the character box attached to the animated root. ACR handles the response. A successful package check establishes neither the penalty type nor the position or speed after a reset.

The original showcase layouts retain their authored tape and camera cuts. Dense editable copies with both options enabled compare the current painting with the original by placement ID. Deletions and rotations of circular plant footprints create no new obstacles. For changed obstacles, check both planners' footprints against the linked sites and try moving displaced spectators along their own bank. Preserve the original cuts and validate the finished views with the editable camera rules. The audit reports the relocated count. If an escape lane, ribbon, board or official is blocked or a person cannot fit, generate a fresh layout. Changing dressing options also requests a new plan.

## Replays follow the final scene

When placing a new reaction group, check the runners' starting positions against nearby camera views as well as checking the escape paths on the banks. Reject a blocked candidate while there is still time to try another site. The final check uses the cooked spline for every camera, including those on editable copies.

The donor layout follows a different road. Early short cuts caused rapid switching. Use the completed route, timing and painted obstacles to choose longer intervals and protect camera positions before fitting actors. Check the cooked centre spline at roughly half-metre resolution, including the entry and runoff. Test terrain edges, conservative painted footprints, individual spectator and official bounds, signs, posts and ribbon chords. Escaping spectators have different bounds from marshals.

First raise a blocked view within its height budget. On ordinary routes a second position within the same cut must clear the actual finished crowd, scenery and terrain. Search intermediate setbacks when the preferred ones miss a narrow gap. Preserve the final focus targets and write this same plan. Reject occupied positions and unresolved crowd conflicts. Report residual estimates in the audit. Curated views cannot silently move or retain obstructions. Fast hairpins can have shorter intervals. In-game occlusion, tracking and pacing still require observation.

## Rebuild boundaries and recovery

Saved pace-note edits travel with editable full LiDAR drafts. Match each cue against the exact stored survey station and generated tokens before grouping it or removing it. Existing notes keep their IDs, distances and durations. Include the edits in the native world cache key so a full rebuild and cache reuse use the same cue table.

The immutable road key includes writer version, game build, geometry, direction, level and palette. A change invalidates cached terrain even when the draft name is unchanged. A pending installation uses the current writer signature. Rebuild after upgrading. An older experimental installation may need its original builder.

Use the same parent selection for the dressing preview and repeat builds. Read the installed actor transforms and camera cuts from the frozen native cells, including installations made before the preview existed. Eligible deletions can retain the layout. For small additions and moves, test the new footprints against the people, escape space, signs, entire ribbons and sampled replay views. Keep the original linked actors and camera cells together when every check passes. A conflict or change to dressing, width or timing calls for a compatible fresh cook.

Visual revisions reuse all placements and cameras. A sun edit changes only the Sun component in the main map. A skyline or soft shading edit replaces the last visual section in the Forward cell after checking the material and each foreground section hash. Lighting changes must preserve vertex positions and triangle indices. The soft option reduces horizontal normal components toward the horizon. Earlier golden sand trials can adopt the same soil mapping and edge normals as the foreground while keeping their outer foliage in place. A replacement loading photo retains its package identity. The builder verifies package imports and streams the unchanged chunks into a replacement painting. Prepare and apply derive the permitted changes from both frozen snapshots and check the parent identity, package inventory and retained world again. The preview has no authority to skip file verification or approve an install.

Loading photos are metadata-free 1920 × 1080 PNG frames in the draft. The private painting contains the local texture. The shared loading table preserves other rows. Check the entire saved photo fingerprint before reusing an archive, including same-name replacement. A clear operation removes the row during an update.

Review the plan against the active game build, managed inventory, source hashes and physical destination. Apply its exact ID only with ACR closed. Preserve ownership, previous files, menu tables and launcher descriptors together. Restore newer dependent changes first. An uninstall retains independent projects and has its own recovery copy. [Architecture and storage](architecture.md) · [Developer checks](development.md)
