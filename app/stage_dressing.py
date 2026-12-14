"""Saved stage dressing and deterministic planning in survey metres."""
import numpy as np

VERSION = 5
SEED = 20261214
# Metres between candidate banks and between reaction sites. The dense
# setting uses the spacing of the driven Hafren Crowd and Dirt Lab study.
SPACING = {'sparse': (155, 740), 'auto': (84, 475), 'dense': (49, 340)}


def defaults():
    return dict(density='auto', tape=True, officials=True)


def validate(value):
    if value is None:
        return
    if (not isinstance(value, dict) or value.keys() != defaults().keys()
            or not isinstance(value['density'], str) or value['density'] not in SPACING
            or type(value['tape']) is not bool or type(value['officials']) is not bool):
        raise ValueError('Choose a supported stage dressing density, tape and officials setting.')


# These three ground-contact patches are filed under /Props/Rocks/. Treating
# them as boulders can veto every native tape and reaction site on a full fill.
FILL_PEBBLES = frozenset(f'/Game/Props/Rocks/SM_PebblesMerge_0{i}' for i in range(3))


def obstacles(placements, cameras):
    """Protect painted props, large plants and the planned replay views."""
    positions = []
    for item in placements:
        asset = item['asset']
        if (asset in FILL_PEBBLES and item.get('id', '').startswith('greece-soft-fill-')
                and item['scale'] <= 3.):
            continue
        name = asset.rsplit('/', 1)[-1]
        if any(word in name for word in ('Boxthorn', 'Pine', 'Smoketree', 'Limestone')):
            radius = .65 if 'Limestone' in name else .9 if 'Boxthorn' in name else 1.6
            radius = radius * item['scale'] + .34
        elif 'HighGrass' in name:
            radius = .47 * item['scale']
        elif '/Props/' in asset and 'Pebbles' not in name:
            radius = 2.6 if ('Tent' in name or 'Gantry' in name) else 1.24
        elif any(word in asset for word in ('Tree', 'Bush', 'Rock', 'Building', 'Fence')):
            radius = max(1., float(item.get('radius', 1.))) * item['scale']
        else:
            continue
        positions.append((item['x'], item['y'], min(4., radius)))
    # On a bend the line to the car can cross a bank far from the tripod.
    # Reserve the five focus rays before fitting people and tape. The final
    # 3D clearance check still runs on the entire cooked spline.
    for shot in cameras:
        eye = np.asarray(shot.eye[:2])
        positions.append((*eye, 1.55))
        for target in shot.targets:
            end = target[:2]
            count = int(np.ceil(np.linalg.norm(end - eye)))
            positions.extend((*p, 1.55) for p in np.linspace(eye, end, count + 1)[1:])
    return np.asarray(positions, dtype=float).reshape(-1, 3)


def banks(start, finish, length, turn, rng, density):
    """Concentrate viewers near timing lines and favor the outside of bends."""
    step, _ = SPACING[density]
    if finish - start < 180:
        yield (start + finish) / 2, 1
        return
    for at, side in ((start+30, 1), (finish-40, -1)):
        yield at, side
    if density != 'sparse':
        for at, side in ((start-4, 1), (start+48, -1), (finish-15, -1),
                         (finish+42, -1), (finish+90, 1)):
            if 3 < at < length - 3:
                yield at, side
    for lo in np.arange(start+80, finish-74, step):
        s = max(np.arange(lo, lo+39, 3), key=lambda st: abs(turn(st)) + rng.uniform(0, 6))
        bend = turn(s)
        side = (-1 if bend > 0 else 1) if abs(bend) > 7 else int(rng.choice([-1, 1]))
        yield s, side
        if density != 'sparse' and (abs(bend) > 19 or rng.random() < .32):
            yield s, -side
        if density == 'dense' and abs(bend) > 26:
            yield s+19, side


def reactions(start, finish, density, officials):
    """Keep triggers downstream of green and actors clear of the finish."""
    _, step = SPACING[density]
    for i, goal in enumerate(np.arange(start+108, finish-110, step)):
        lead = (52, 65, 80, 72, 92, 58)[i % 6]
        # The sign template contains a linked marshal group and slip reaction.
        if officials and i % 7 == 3 and goal + 440 < finish:
            yield 'signs', goal, -1, lead
        elif officials and i % 2:
            yield 'marshals', goal, 1, lead
        else:
            yield ('group' if i % 4 == 2 else 'pair'), goal, -1, lead
