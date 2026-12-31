"""Shared stage dressing planner and survey-local readback for the editor and rebuilds."""
import hashlib

import numpy as np

from dressing_native import Decode, ESCAPE, SPAWN, require
from host import FORWARD
from stagegen.extract.zen import Package


def _driver_layout(row, doc, crowd_plan):
    # The two audited driver recipes only remove steep foliage. Neither
    # introduces a new obstacle, so both keep their original camera layouts.
    import os
    if crowd_plan is None or os.environ.get('CONTOUR_SETUP_STOCK_ONLY') != '1':
        return False
    from showcases import scene_hash
    approved = {
        'hafren': '980f0b87be204c2c240b308c75c37d774a094a27fb3155781619d519f4bc43ff',
        'north-wales': '63cc568e221779079643d0eb58afa76bfc586959aff8c855ae3a2b724ac44469',
    }
    return (not doc['removed'] and doc.get('far_away') == {'preset': 'imperial_360'}
            and scene_hash(doc['added']) == approved.get(row['id']))


def _crowd_tape(placed, barriers):
    """Solid props block every span. Low forest litter only blocks pole feet."""
    from stage_dressing import obstacles
    from forest_fill import MARK, LITTER_MAX_SCALE, low_branch_litter

    solid, feet = [], []
    for p in placed:
        # At maximum generated scale these debris meshes rise less than
        # 4 cm. Reserve their measured XY extent plus a pole footing. Manual
        # copies and oversized edits keep the usual upright prop clearance.
        if low_branch_litter(p):
            feet.append((p['x'], p['y'], .46))
        elif (p.get('id', '').startswith(MARK+'litter') and 0 < p['scale'] <= LITTER_MAX_SCALE
              and p['asset'] in ('/Game/Props/Rocks/SM_Stones_and_Pebbles_Pack_001',
                                 '/Game/Props/Rocks/SM_Stones_and_Pebbles_Pack_004',
                                 '/Game/Props/Rocks/SM_Stones_and_Pebbles_Pack_006')):
            feet.append((p['x'], p['y'], .12))
        else:
            solid.append(p)
    return np.vstack((obstacles(solid, []), barriers)), np.asarray(feet).reshape(-1, 3)


def plan_dressing(track, doc, placed, base, info, progress, *, crowd_plan=None, reservations=(), rail_boxes=(),
                  desert=False):
    """Use the same obstacles, authored layouts and final camera checks in both paths."""
    from replay_cameras import plan
    from stage_dressing import adapt_layout, obstacles
    from dressing_cells import generate
    from showcases import DENSE, curated, edition_layout, identify, layout_edits
    from replay_clearance import authored_shots, spline_views, verify
    row = identify(track)
    edition = None
    if row and not doc.get('pavement') and doc['stage_dressing'] == DENSE:
        recipe = edition_layout(row, track)
        if track.key == row['key']:
            if len(placed) != len(doc['added']) or not (curated(row, doc) or _driver_layout(row, doc, crowd_plan)):
                raise ValueError('The official painting changed. Open an editable copy.')
            edition = recipe
        else:
            edition = adapt_layout(track, recipe, layout_edits(row, placed, recipe), placed)
    adapted = edition is not None and 'relocated' in edition
    shots = (authored_shots(edition) if edition else
             plan(track, placed, timing=info['sector_stations_m'], rail_boxes=rail_boxes))
    forward_cell = f'acr/Content/Levels/{track.level}/_Generated_/{FORWARD}.umap'
    pk = Package(base.read(forward_cell))
    sampled = spline_views(pk, track, shots)
    props = obstacles(placed, [])
    barriers = np.empty((0, 3))
    if len(rail_boxes):
        from forest_rails import rail_index
        # Protect the full beam between placement pivots.
        centres = rail_index({'boxes': rail_boxes}).data
        barriers = np.column_stack((centres, np.full(len(centres), .9)))
        props = np.vstack((props, barriers))
    crowd_tape = (_crowd_tape(placed, barriers) if doc.get('pavement') and doc['stage_dressing']['tape'] else None)
    desert_clear = None
    if desert and not edition and crowd_plan is None and not doc.get('pavement'):
        from desert_audience import crown_test
        desert_clear = crown_test(placed)
    extras, dressing, volumes, ribbons = generate(
        track, base, info, doc['stage_dressing'],
        props, progress, layout=edition, shots=shots, views=sampled[0],
        crowd_plan=crowd_plan, reservations=reservations, crowd_tape=crowd_tape, desert_clear=desert_clear)
    progress('Checking replay views against the final spectators, officials and tape.')
    shots, visibility = verify(pk, track, placed, shots, volumes, ribbons, sampled=sampled,
                               authored=edition is not None and not adapted, rail_boxes=rail_boxes)
    if edition:
        expected = edition['counts']
        skipped = dressing['skipped']
        actual = (dressing['people'] - dressing.get('added_spectators', 0) + skipped.get('spectators', 0),
                  dressing['escapes'] + skipped.get('runners', 0), dressing['tapes'], len(shots))
        if actual != tuple(expected[k] for k in ('spectators','runners','tape_spans','cameras')):
            raise ValueError('Showcase dressing or replay count changed.')
        if not adapted and any(s.blocked_rays or s.scenery_rays for s in shots):
            raise ValueError('A verified showcase replay sightline has changed.')
        dressing['showcase'] = row['id']
        if adapted:
            dressing['relocated'] = edition['relocated']
    # Keep approved layouts and their adaptations on the authored path.
    camera_obstacles = None if edition or crowd_plan is not None else (volumes, ribbons)
    return extras, dressing, shots, visibility, camera_obstacles


def read_layout(summary, origin, read_cell):
    """Read the native transforms, including earlier installations without a preview."""
    people, runners, marshals, signs, tape = [], [], [], [], []
    origin = np.asarray(origin)

    def pose(component):
        xyz = np.asarray(component['RelativeLocation']) / 100 - origin
        return [*xyz, component.get('RelativeRotation', [0, 0, 0])[1]]

    for row in summary['cells']:
        raw = read_cell(row['copy_id'])
        require(hashlib.sha256(raw).hexdigest() == row['sha256'], 'dressing cell changed')
        pk = Package(raw)
        decoder = Decode(pk)
        for entry in pk.exports:
            if row.get('signs_only') and entry.name != 'StaticMeshComponent0':
                continue
            if entry.name.startswith(SPAWN + '_'):
                for member in decoder.group(entry)['Elements']:
                    people.append([*(member['xyz'] - origin), member['yaw']])
            elif entry.name == 'BodySkeletalMesh':
                owner = pk.exports[entry.outer].name
                if owner.startswith(ESCAPE + '_') and entry.outer not in row.get('inactive_runners', ()):
                    runners.append(pose(decoder.read(entry, 'CrowdSkeletalMeshComponent')))
                elif owner.startswith('BC_Marshal_C_') and not row['override']:
                    marshals.append(pose(decoder.read(entry, 'CrowdSkeletalMeshComponent')))
            elif entry.name == 'Tape':
                span = decoder.tape(entry)
                tape.append([(span[k] - origin).tolist() for k in ('a', 'b')])
            elif entry.name == 'StaticMeshComponent0' and not row['override']:
                component = decoder.read(entry, 'StaticMeshComponent')
                if not component.get('AttachParent'):
                    signs.append(pose(component))
    for label, items in (('people', people), ('escapes', runners), ('signs', signs), ('tapes', tape)):
        require(len(items) == summary[label], 'incomplete ' + label)
    require(len(marshals) == summary['added_marshals'], 'marshal count')
    return dict(people=people, runners=runners, marshals=marshals, signs=signs, tape=tape,
                skipped=summary['skipped'], extra_marshals=summary['added_marshals'])


def clears_dressing(layout, props):
    """Test new footprints against people, escape space and entire ribbon segments."""
    from scipy.spatial import cKDTree

    for key, margin in (('people', .8), ('runners', 6.), ('marshals', .5), ('signs', .6)):
        if layout[key]:
            sites = cKDTree(np.asarray(layout[key])[:, :2])
            if np.any(sites.query(props[:, :2])[0] <= props[:, 2] + margin):
                return False
    if layout['tape']:
        spans = np.asarray(layout['tape'])[:, :, :2]
        start = spans[:, 0]
        delta = spans[:, 1] - start
        length2 = np.sum(delta ** 2, axis=1)
        if np.any(length2 <= 0):
            return False
        for x, y, radius in props:
            offset = [x, y] - start
            along = np.clip(np.sum(offset * delta, axis=1) / length2, 0., 1.)
            if np.any(np.linalg.norm(offset - along[:, None] * delta, axis=1) <= radius + .18):
                return False
    return True


def clears_views(views, spline, props):
    """Check the edits along each installed cut at the same spacing as the full planner."""
    from replay_cameras import _scenery

    distance = np.r_[0., np.cumsum(np.linalg.norm(np.diff(spline, axis=0), axis=1))]
    for i, (start, eye) in enumerate(views):
        end = views[i + 1][0] if i + 1 < len(views) else distance[-1]
        targets = spline[(distance >= start - .3) & (distance <= end + .3)]
        if not len(targets):
            return False
        low = np.minimum(eye[:2], targets[:, :2].min(axis=0))
        high = np.maximum(eye[:2], targets[:, :2].max(axis=0))
        margin = props[:, 2:3] + 1.55
        nearby = props[((props[:, :2] >= low - margin) & (props[:, :2] <= high + margin)).all(axis=1)]
        if len(nearby):
            if np.any(np.linalg.norm(nearby[:, :2] - eye[:2], axis=1) <= nearby[:, 2] + 1.55):
                return False
            for j in range(0, len(targets), 48):
                # Test the complete measured footprint even for buildings over 12 m.
                if any(_scenery(eye[:2], targets[j:j+48], nearby, max_radius=None)):
                    return False
    return True


def installed_layout(prior, audit, edits):
    """Return the verified installed layout only when the edited painting can retain it."""
    from native_foliage import mesh_corners
    from replay_cameras import _obstacles
    from replay_native import camera_views
    from stage_dressing import obstacles
    from stagegen.extract.iostore import Container
    from stagegen.extract.splines import read_spline_curve, sample_spline

    stem, = (k for k, role in audit['container_roles'].items() if role == 'paint')
    archive = Container(str(prior / (stem + '.utoc')))
    prefix = 'acr/Content/Levels/' + audit['level'] + '/_Generated_/'
    origin = np.asarray(audit['native_world']['origin_ue_m'])
    layout = read_layout(audit['stage_dressing'], origin, lambda k: archive.read(prefix + k + '.umap'))
    layout['course'] = audit.get('course_markings', [])
    if not edits:
        return layout
    # Include both planners' exclusions and the mesh's extent from its pivot.
    # The brush radius can be much smaller than a house or a long fence.
    footprints = [*obstacles(edits, []), *_obstacles(edits)]
    for item in edits:
        corners = mesh_corners(item['asset'])[:, :2]
        radius = np.linalg.norm(corners, axis=1).max() * item['scale'] / 100
        footprints.append((item['x'], item['y'], radius))
    props = np.asarray(footprints)
    if not np.isfinite(props).all() or not clears_dressing(layout, props):
        return None
    path = prefix + FORWARD + '.umap'
    raw = archive.read(path)
    require(hashlib.sha256(raw).hexdigest() == audit['container_chunks'][stem][path], 'replay cell changed')
    pk = Package(raw)
    views = camera_views(pk, origin)
    require(len(views) == audit['replay_cameras']['cameras'], 'incomplete camera layout')
    spline = sample_spline(read_spline_curve(pk, 'CenterSpline'), step_cm=50) / 100 - origin
    if clears_views(views, spline, props):
        return layout
    return None


class PreviewWorld:
    """Supply only the spline and local templates needed by the dressing planner."""
    def __init__(self, track, game):
        from host import CELL, SOURCE
        from lidar_host import class_fields, property_map
        from lidar_native import fit_world
        from lidar_startup import SEQUENCES, anchors, cell_file, move_sequence
        from native import gameplay
        from new_stage_cook import world_road
        from stagegen.build.rename import level_renamer

        road, _ = world_road(track)
        road, _, origin = fit_world(road, [])
        forward, timings = gameplay(game, road, [], include_render=False)
        self.info = dict(level=track.level, build=game.build, origin_ue_m=origin, sector_stations_m=timings)
        self.game = game
        self.rename = level_renamer(SOURCE, track.level)
        self.level = track.level
        self.files = {path.replace(SOURCE, track.level) for path in game.index
                      if path.startswith(f'acr/Content/Levels/{SOURCE}/_Generated_/')}
        source = anchors(Package(game.read(CELL)))
        dest = anchors(Package(forward))
        fields = class_fields(property_map(game.build), 'CrowdSkeletalMeshComponent')
        self.updated = {CELL: forward}
        for cell in SEQUENCES:
            path = cell_file(cell)
            self.updated[path], _ = move_sequence(Package(game.read(path)), cell, source, dest, fields, road)

    def read(self, path):
        from host import SOURCE
        from stagegen.build.rename import rename_package
        src = path.replace(self.level, SOURCE)
        raw = self.updated[src] if src in self.updated else self.game.read(src)
        return rename_package(raw, self.rename)


def preview(doc):
    import course_markings
    from incremental_paint import select_parent
    from new_stage_cook import _inputs
    from project import catalog, game, validate

    track = validate(doc)
    if doc.get('stage_dressing') is None:
        raise ValueError('Choose a stage dressing density to preview.')
    _inputs(doc, track)
    parent = None if doc.get('pavement') else select_parent(doc, lambda _: None, preview=True)
    if parent:
        return dict(parent['layout'], source='installed')
    library = catalog()
    placed = [p for p in doc['added'] if library[p['asset']]['group'] != 'Terrain']
    reservations = rail_boxes = ()
    fixtures = []
    if doc.get('pavement'):
        import forest_rails
        from new_stage_cook import paved_track
        track = paved_track(track)
        rails = forest_rails.plan(track)
        from forest_fill import MARK
        forest_rails.check_manual([p for p in placed if not p['id'].startswith(MARK)], rails)
        fixtures = rails['fixtures']
        reservations, rail_boxes = rails['reservations'], rails['boxes']
    world = PreviewWorld(track, game())
    course = course_markings.plan(track, world.info['sector_stations_m'], placed)
    if doc.get('pavement'):
        import forest_posts
        posts = forest_posts.plan(track, world.info['sector_stations_m'],
                                  placed + [f['placement'] for f in course], rails)
        reservations = reservations + posts['reservations']
        course.extend(posts['fixtures'])
    course.extend(fixtures)
    placed.extend(obj['placement'] for obj in course)
    from desert_audience import applies
    cells, summary, _, _, _ = plan_dressing(track, doc, placed, world, world.info, lambda _: None,
                                           reservations=reservations, rail_boxes=rail_boxes,
                                           desert=applies(doc, placed))
    return dict(read_layout(summary, world.info['origin_ue_m'], cells.__getitem__), course=course, source='planned')
