"""Build study for extending Greece Soft Fill over the surveyed sand apron.

Run in the Contour worker with the same fitted terrain used for the visual
section. These extra cells do not form part of the editable draft.
"""
from copy import copy

import numpy as np
from scipy.spatial import cKDTree

WIDTH_M = 54.


def select(rows, distances):
    """Use the original fill order and seed so comparisons keep the same plants."""
    if len(rows) != len(distances):
        raise ValueError('Expected one rim distance per autofill candidate.')
    x = np.clip(np.asarray(distances) / WIDTH_M, 0., 1.)
    keep = np.random.default_rng(7471).random(len(rows)) < 1. - x*x*(3. - 2.*x)
    return [dict(row, id='dune-edge-' + row['id'])
            for row, chosen in zip(rows, keep, strict=True) if chosen]


def extend(track, vertices, faces):
    import project

    extended = copy(track)
    near = cKDTree(track.points[:, :2]).query(vertices[:, :2])[0] < 95.
    apron = dict(vertices=vertices, triangles=faces[near[faces].any(axis=1)])
    terrain = dict(track.road['terrain'], dune_fade=apron)
    extended.road = dict(track.road, terrain=terrain)
    extended.ground = project.Ground(extended.road)
    return extended


def candidates(track, rows):
    """Match the Hairpin trial's ten nearest segment candidates on the original rim."""
    from ground_sampling import sample_heights
    from horizon import _rim

    if not rows:
        return []
    xy = np.array([(row['x'], row['y']) for row in rows])
    d = cKDTree(track.points[:, :2]).query(xy)[0]
    outside = ~np.isfinite(sample_heights(track.ground, xy))
    ids = np.flatnonzero(outside & (d > 5.) & (d < 72.75))
    rim, edges = _rim(track.road)
    a, b = rim[edges, :2].transpose(1, 0, 2)
    v = b - a
    length2 = (v*v).sum(1)
    if not len(edges) or np.any(length2 < 1.e-12):
        raise ValueError('Invalid survey rim.')
    tree = cKDTree((a+b)/2)
    delta = np.empty(len(ids))
    for start in range(0, len(ids), 8192):
        block = ids[start:start+8192]
        near = tree.query(xy[block], k=list(range(1, min(10, len(edges))+1)))[1]
        w = xy[block, None, :] - a[near]
        u = np.clip((w*v[near]).sum(2)/length2[near], 0., 1.)
        delta[start:start+len(block)] = np.linalg.norm(w-u[..., None]*v[near], axis=2).min(1)
    return select([rows[i] for i in ids], delta)


def encode(track, vertices, faces, fit, index_start, progress):
    """Return separate generated scenery records and cells, preserving all painted IDs."""
    import greece_soft_fill
    import ground_contact
    import project
    from new_stage_cook import encode_cells

    extended = extend(track, vertices, faces)
    fill = greece_soft_fill.generate(extended, progress=progress,
                                     select_candidates=lambda rows: candidates(track, rows))
    rows = fill['placements']
    if not rows:
        return [], []
    if any(not row['id'].startswith('dune-edge-' + greece_soft_fill.PREFIX) for row in rows):
        raise ValueError('Unexpected asset source in Greece Soft Fill.')
    doc = project.blank(track.key)
    doc.update(added=rows, far_away=dict(preset='elatia_360'))
    scene = project.scene_export(doc, locate=lambda _, ps: project._locate_placements(extended, ps))
    ground_contact.apply_ground_contact(scene, extended, progress)
    plants = scene['instances']
    if any(not plant['road_clearance_m'] > 0 for plant in plants):
        raise ValueError('Outer fill overlaps the road.')
    records, cells = encode_cells(plants, scene['assets'], fit, track, True, progress, index_start=index_start)
    if sorted(row['id'] for row in rows) != sorted(i for rec in records for i in rec['placement_ids']):
        raise ValueError('Outer fill inventory changed during cell encoding.')
    return records, cells
