# SPDX-License-Identifier: GPL-3.0-or-later
"""Build native dressing from the route's verified Wales world in memory.

Adapted from the Stage Lab Hafren 115% generator at bb999bc. Template IDs
belong to the supported game build. Every pose is fit to the current survey.
"""
import hashlib
import math
import struct
from collections import Counter
from functools import lru_cache

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from dressing_native import BUILD, ESCAPE, SPAWN, Decode, replace_unique, require, world_pose
from native import import_path
from scene import Ground
from sequence_scenery import strip_donor_scenery
from stage_dressing import SEED, VERSION, banks as viewing_banks, obstacles, reactions, spectator_height, survey_frame, validate
from stage_dressing import escape_lane, viewing_exclusions, paved_banks, group_barrier
from tape_planner import bank_profile, plan_tape, rail_overlap
from stagegen.build.rename import rename_package
from stagegen.build.wp_dup import copy_cell_package, new_cell_id
from stagegen.build.zen_write import rewrite_package
from stagegen.extract.zen import Package


class NoSpace(Exception):
    """The complete group cannot stand together in this part of the survey."""


def clearance_index(obs):
    avoid = cKDTree(obs[:, :2])

    def clearance(v):
        if not len(obs):
            return np.full(np.shape(v)[:-1], np.inf)
        dist, idx = avoid.query(v, k=list(range(1, min(10, len(obs))+1)))
        return (dist - obs[idx, 2]).min(axis=-1)

    return clearance


def _clear_tape_offsets(stations, side, offsets, xy, origin, clearance):
    """Reject obstructed runs in plan view before sampling any pole heights."""
    if not len(offsets):
        return offsets
    # Each offset uses the same stations. Evaluate their lateral axes
    # once and keep the world/local round trip used by the fitted poles.
    lateral = side * offsets[:, None]
    poles = xy(stations, lateral)
    gaps = clearance((poles + origin[:2]) - origin[:2])
    return offsets[~(gaps < 0).any(axis=1)]


def _tape_footing(rise, paved):
    """Mark a roadside bank, never a ribbon stranded high on a rock cut."""
    return np.min(rise) >= -.7 and (not paved or np.max(rise) <= .8)


def generate(track, world, info, options, props, progress, *, layout=None, shots=(), views=(),
             crowd_plan=None, reservations=(), crowd_tape=None, desert_clear=None):
    from replay_clearance import blocks_dressing_view, runner_blocks_view
    validate(options)
    require(info['build'] == BUILD and info['level'] == track.level, 'game or world version')
    lvl = track.level
    prefix = 'acr/Content/Levels/' + lvl + '/_Generated_/'
    road = track.road
    origin = np.asarray(info['origin_ue_m'])
    banks = track.ground
    pavement = Ground({**road, 'terrain': {'lane': road['driving_mesh']}})
    stations, points = np.asarray(track.station), np.asarray(track.points)
    length = float(stations[-1])
    green, finish = map(float, (info['sector_stations_m'][0], info['sector_stations_m'][-1]))
    require(0 <= green < finish <= length + .01, 'timing gates')
    half = np.asarray(road['widths']) * .5
    require(half.shape == stations.shape and np.all(half > 0), 'road widths')
    rng = np.random.default_rng(SEED)
    clearance = clearance_index(np.vstack((props, obstacles([], shots))))
    prop_clearance = clearance_index(props)
    route = cKDTree(points[:, :2])
    cells = {}
    skipped = Counter()
    tape_metres = 0.

    def edge(s):
        return np.interp(s, stations, half)

    def shift(s):
        # Keep the driven setbacks on narrower roads and move away from wider lanes.
        return np.maximum(edge(s) - 2.415, 0.)

    pos, tangent, xy = survey_frame(track)
    profile = bank_profile(track, 0., length)
    excluded = viewing_exclusions(track, profile)

    def angle(s):
        return np.degrees(math.atan2(*tangent(s)[::-1]))

    def turn(s, span=14):
        return (angle(s + span) - angle(s - span) + 180) % 360 - 180

    def xyz(s, x):
        v = xy(s, x)
        hit = banks.sample(*v) or pavement.sample(*v)
        if hit is None:
            raise NoSpace
        return origin + np.r_[v, hit[0]]

    def wrap(y):
        return (y + 180) % 360 - 180

    def rot(z):
        return Rotation.from_euler("z", z, degrees=True)

    def keyp(p, e):
        return p.exports.index(e)

    @lru_cache(None)
    def donor(key):
        return Package(world.read(prefix + key + ".umap"))

    def groups(p):
        return [e for e in p.exports if e.name.startswith(SPAWN + "_")]

    def sound(p):
        return [e for e in p.exports if e.name.startswith("BC_CrowdManagedAmbientSound_C_")]

    def escape(p):
        return [e for e in p.exports if e.name.startswith(ESCAPE + "_")]

    def actors(p):
        return [
            (i, e)
            for i, e in enumerate(p.exports)
            if 0 <= e.outer < len(p.exports)
            and p.exports[e.outer].name == "PersistentLevel"
            and e.name not in ("WorldSettings", "Model_0")
        ]

    def floats(v):
        return np.array(v, dtype="<f8").tobytes()

    def chance(d, e, cls, fmt):
        return d.read(e, cls, insert=(4, struct.pack(fmt, 1.0)))

    def move(d, e, cls, at, yaw=None):
        pose = d.read(e, cls)
        b = replace_unique(d.pkg.export_bytes(e), pose["RelativeLocation"], np.array(at) * 100)
        if yaw is not None:
            r = [0.0, wrap(yaw), 0.0]
            if "RelativeRotation" in pose:
                b = replace_unique(b, pose["RelativeRotation"], r)
            else:
                index = 239 if cls == "CrowdSkeletalMeshComponent" else 164
                b = d.read(e, cls, insert=(index, floats(r)))
                b = replace_unique(b, pose["RelativeLocation"], np.array(at) * 100)
        return b

    start = "A0I1JHQ2458PSST2XD0UTWQ2I"
    end = "0QY7AIYF1F7BYQ1BH0V2NX22R"
    ordinary = [
        "1QZC0KZNRUO0524MYN8G0XQ58",
        "3TI158QKX9G6FMX19LDVPII51",
        "7RUCDIOJWYF2YZ2WCZXO41XI2",
        "80MAC8913SLMJXK78BSL172AC",
        "0SEKWS6594N5CV2V6D2XLJYYI",
        "C95D5WIN7VC5SXQLR8AVFHLCX",
    ]
    right = "2FFZMJOCWBEPIZ4YGP503YFX7"
    left = "03PSD2HH86EBH2JZ1KDCPD5O8"
    free = "4T4E13Z2AVS7LW1XCR9TW4L0E"
    slip = "4IBGZ7V9J4KJMH3I2UFH0HR86"
    tape = "BV7Q2G4FSCIY1Q41JK32W2AKJ"
    rows = []
    log = []
    used = []
    volumes, ribbons = [], []
    runs = []
    poles = []
    viewing_groups = []
    paved = road.get('surface') == 'asphalt' and layout is None
    crowd_sites = []
    crowd_nets = []
    if crowd_tape is not None:
        solid, feet = crowd_tape
        tripods = np.array([[*shot.eye[:2], 1.55] for shot in shots]).reshape(-1, 3)
        crowd_clearance = clearance_index(np.vstack((solid, tripods)))
        foot_clearance = clearance_index(feet)
    signposts = []
    sound_count = 0
    guids = set()

    # Copy whole native cells. Only the two promoted sequence cells keep their identities.
    def emit(src, p, payload, coords, verify, override=False, signs_only=False, sequence=None):
        # A rejected site must not give its actor identities to the next one.
        cid = src if override else new_cell_id(lvl + src, site if sequence is None else sequence)
        if not override:
            for i, e in actors(p):
                b = payload.get(i, p.export_bytes(e))
                require(b[-16:] == bytes(16) and any(b[-32:-16]), 'actor GUID')
                uid = hashlib.sha256(f"{cid}/{i}".encode()).digest()[:16]
                require(uid not in guids, 'duplicate actor identity')
                guids.add(uid)
                payload[i] = b[:-32] + uid + b[-16:]
        raw = rewrite_package(p, payload)
        if override:
            new = Package(raw)
            require(all(
                new.export_bytes(new.exports[i]) == p.export_bytes(e)
                for i, e in enumerate(p.exports)
                if i not in payload
            ), 'sequence actor changed')
            raw = strip_donor_scenery(new, src, fitted=True)
        else:
            raw = copy_cell_package(raw, "/Game/Levels/" + lvl, src, cid)

            def rename(n):
                if "_UAID_" not in n:
                    return n
                return (
                    n.split("_UAID_")[0]
                    + "_UAID_"
                    + hashlib.sha256((n + cid).encode()).hexdigest()[:18].upper()
                )

            raw = rename_package(raw, rename)
        if groups(p) and not signs_only:
            from spectator_contact import add_boxes
            raw = add_boxes(raw)
        pk = Package(raw)
        require(pk.name == "/Game/Levels/" + lvl + "/_Generated_/" + cid, 'cell path')
        require(p.imported_package_names() == pk.imported_package_names(), 'cell imports')
        for check in verify:
            check(Decode(pk))
        path = prefix + cid + '.umap'
        require(cid not in cells and (path in world.files) == override, 'duplicate dressing cell')
        cells[cid] = raw
        arr = np.array(coords)
        rows.append(
            dict(
                copy_id=cid,
                source=src,
                override=override,
                bounds_cm=[
                    (arr.min(axis=0) * 100 - [100, 100, 60]).tolist(),
                    (arr.max(axis=0) * 100 + [100, 100, 280]).tolist(),
                ],
                sha256=hashlib.sha256(raw).hexdigest(),
            )
        )

    def occupied(v, r):
        return bool(used and np.min(np.linalg.norm(np.array(used)[:, :2] - v[:2], axis=1)) < r)

    def slots(s, side, n, near=5.0, attempt=0):
        # Search staggered rows in station coordinates. Keep steep drops and foliage out of the standing area.
        anchor = np.clip(s, 3, length-3)
        # Four-person templates can use short gaps on steep roadside banks.
        # Densify the search grid without relaxing clearance or slope limits.
        compact = n <= 4 and attempt > 0
        offsets = np.arange(-45, 46) * .5 if compact else np.arange(-19, 20) * 1.15
        if desert_clear is not None:
            offsets = offsets[np.abs(offsets) < 15.]
        if paved:
            # Use one pocket on a single bank. Never scatter the members of a
            # native group over a 45 m search area to fill the template.
            offsets = np.arange(-6, 7) * .9
            compact = True
        ss = (
            anchor
            + np.tile(offsets, 6)
            + np.repeat(np.arange(6) % 2 * 0.55, len(offsets))
            + rng.uniform(-0.09, 0.09, 6 * len(offsets))
        )
        depth = 3.85 if compact else near
        if desert_clear is not None:
            depth = max(5.52, near+.08)
        if paved:
            xx = side * (edge(ss) + 2.24 + np.repeat(np.arange(6)*.65, len(offsets))
                         + rng.uniform(-.18, .18, len(ss)))
        else:
            xx = side * (np.repeat(np.arange(6) * (.65 if compact else 1.16) + depth, len(offsets))
                         + shift(ss) + rng.uniform(-.21, .21, len(ss)))
        ss = np.clip(ss, 0, length)
        v = xy(ss, xx)
        gap = clearance(v)
        prior = cKDTree(np.array(used)[:, :2]).query(v + origin[:2])[0] if used else np.ones(len(v)) * 100
        distances, segment = route.query(v)
        valid = ((ss > 1) & (ss < length-1) & (gap > 0) & (prior > 1.)
                 & (distances > np.maximum(near-.6, half[segment]+1.25)))
        valid &= ~excluded(ss, side)
        if desert_clear is not None:
            valid &= desert_clear(v)
        if paved:
            valid &= (distances > half[segment] + 1.9)
            for centre in crowd_sites:
                valid &= abs(ss - centre) > 26.
        for ev in runs:
            if ev["side"] == side:
                valid &= abs(ss - ev["s"]) > 6
        score = (
            abs(ss - anchor)
            + np.abs(xx - side * depth) * 2
            + np.maximum(0, 0.5 - gap) * 3
            + rng.uniform(0, 1, len(v))
        )
        found = []
        for i in np.argsort(score):
            if not valid[i]:
                continue
            if any(np.linalg.norm(v[i] + origin[:2] - other[2][:2]) < .97 for other in found):
                continue
            if paved:
                if found and min(np.linalg.norm(v[i] + origin[:2] - o[2][:2]) for o in found) > 2.8:
                    continue
                foothold = banks.sample(*v[i])
                if foothold is None or foothold[1] > .34:
                    continue
            height = spectator_height(track, v[i])
            if height is None:
                continue
            if blocks_dressing_view(views, ss[i], [[*v[i], height, .8, 2.48]]):
                continue
            z = np.r_[v[i], height] + origin
            yaw = wrap(angle(ss[i]) - side * 90 - side * float(rng.uniform(-6, 25)))
            found.append((ss[i], xx[i], z, yaw))
            if len(found) == n:
                break
        if len(found) != n:
            options = [
                (s, side, 4.2),
                (s, -side, 4.5),
                (s + 19, -side, 4.4),
                (s - 38, side, 4.3),
                (s + 68, side, 4.45),
                (s, -side, 4.2),
            ]
            if not paved and attempt < len(options):
                nxt, sg, x = options[attempt]
                if desert_clear is not None:
                    nxt = np.clip(nxt, s-14., s+14.)
                return slots(nxt, sg, n, x, attempt + 1)
            raise NoSpace
        used.extend(o[2] for o in found)
        return sorted(found, key=lambda o: o[0])

    # Keep all per-person customization, prop, attribute and animation metadata.
    def bake_group(p, d, e, targets, payload, verify):
        actor = d.read(e, SPAWN)
        for k, role in [
            ("CrowdRuntime", "Crowd Runtime"),
            ("CrowdAnimation", "Crowd Animation"),
            ("SpawnerComponent", "Mass Spawner Component"),
        ]:
            d.child(e, actor[k], role)
        root = d.child(e, actor["RootComponent"], "Root")
        pose = d.read(root, "SceneComponent")
        require(set(pose) <= {"RelativeLocation", "RelativeRotation"}, 'unsupported crowd pose')
        _, R = world_pose(pose, [0] * 3)
        block = p.export_bytes(e)
        center = np.mean([t[2] for t in targets], axis=0)
        payload[keyp(p, root)] = move(d, root, "SceneComponent", center)
        data = actor["BakedSpawnData"]
        for x, (_, _, v, yaw) in zip(data["Elements"], targets, strict=True):
            tr = x["Transform"]
            q = (R.inv() * rot(yaw - 90)).as_quat()
            block = replace_unique(
                block, tr["Rotation"] + tr["Translation"], [*q, *R.inv().apply((v - center) * 100)]
            )
        i = keyp(p, e)
        payload[i] = block

        def check(dec):
            before = d.group(e)
            now = dec.group(dec.pkg.exports[i])
            require(before["SetupTag"] == now["SetupTag"], 'crowd setup')
            for x, y, (s, lat, v, yaw) in zip(before["Elements"], now["Elements"], targets, strict=True):
                np.testing.assert_allclose(y["xyz"], v, rtol=0, atol=1e-7)
                require(abs(wrap(y["yaw"] - yaw)) < 1e-6, 'facing')
                for a in (x, y):
                    a.pop("xyz")
                    a.pop("yaw")
                require(x == y, 'spectator identity')
                umbrella = any(m['RepresentationId'] == 'Umbrella' for m in y.get('AdditionalMeshes', []))
                volumes.append([*(v-origin), .8 if umbrella else .5, 2.48 if umbrella else 2.12])
                log.append(dict(setup=now["SetupTag"], s=s, offset=lat))

        verify.append(check)

    # Sound actors own oriented bounds as well as a separate audio root.
    def audio(p, d, grps, payload, verify):
        nonlocal sound_count
        if not sound(p):
            return
        old = []
        new = []
        for e, targets in grps:
            old.extend([a["xyz"] for a in d.group(e)["Elements"]])
            new.extend(t[2] for t in targets)
        for e in sound(p):
            a = d.read(e, "BC_CrowdManagedAmbientSound_C")
            oriented = a["OrientedBox"]
            count = a["GroupSize"]
            closest = np.argsort(np.linalg.norm(np.array(old) * 100 - np.array(oriented["Center"]), axis=1))[
                :count
            ]
            dest = np.array(new)[closest] * 100
            low, high = dest.min(axis=0) - [35, 35, 15], dest.max(axis=0) + [35, 35, 15]
            center = (low + high) / 2
            b = replace_unique(p.export_bytes(e), a["Box"][:6], [*low, *high])
            b = replace_unique(
                b,
                oriented["Center"] + oriented["Rotation"] + oriented["Extent"],
                [*center, 0.0, 0.0, 0.0, 1.0, *np.maximum((high - low) / 2, [65, 65, 25])],
            )
            payload[keyp(p, e)] = b
            comp = d.child(e, a["AudioComponent"], "AudioComponent")
            raw = p.export_bytes(comp)
            before = np.frombuffer(raw[-32:-8], "<f8")
            require(np.linalg.norm(before - oriented["Center"]) < 1200, 'sound origin')
            payload[keyp(p, comp)] = replace_unique(raw, before, center + [0, 0, 97])

            def check(dec, i=keyp(p, e), c=center):
                obj = dec.read(dec.pkg.exports[i], "BC_CrowdManagedAmbientSound_C")
                require(np.allclose(obj["OrientedBox"]["Center"], c), 'sound bounds')
                require(np.allclose(
                    np.frombuffer(
                        dec.pkg.export_bytes(dec.pkg.exports[obj["AudioComponent"] - 1])[-32:-8], "<f8"
                    ),
                    c + [0, 0, 97],
                ), 'sound root')

            verify.append(check)
            sound_count += 1

    def body(p, d, e, payload, verify, v, yaw):
        cls = e.name.split("_UAID")[0]
        if cls == 'BC_Marshal_C':
            child, = [j+1 for j, ent in enumerate(p.exports)
                      if ent.outer == keyp(p, e) and ent.name == 'BodySkeletalMesh']
            a = dict(BodySkeletalMesh=child, RootComponent=child)
        else:
            a = d.read(e, cls)
        b = d.child(e, a["BodySkeletalMesh"], "BodySkeletalMesh")
        require(a["RootComponent"] == a["BodySkeletalMesh"], 'body root')
        payload[keyp(p, b)] = move(d, b, "CrowdSkeletalMeshComponent", v, yaw)

        def verify_body(dec):
            pose = dec.read(dec.pkg.exports[keyp(p, b)], "CrowdSkeletalMeshComponent")
            np.testing.assert_allclose(pose["RelativeLocation"], v * 100, rtol=0, atol=1e-6)
            extent = (.5, 2.1) if cls == 'BC_Marshal_C' else (.48, 2.)
            volumes.append([*(v-origin), *extent])
            require(abs(wrap(pose["RelativeRotation"][1] - yaw)) < 0.0001, 'body yaw')

        verify.append(verify_body)
        return a

    # Keep the whole escape strip away from existing people, officials and
    # barriers, including those later in an authored cell list.
    reserved = None
    if layout:
        fixed = [xy(s, x) for s, x, _ in layout['people']]
        fixed.extend(xy(s, x) for s, x in layout['signs'])
        fixed.extend(pose[:2] for _, group in layout['cells'] for pose in group)
        for s, side, offset in layout['tape']:
            poles_xy = [xy(s + i*5.23, side*offset) for i in range(-2, 3)]
            for a, b in zip(poles_xy, poles_xy[1:]):
                fixed.extend(np.linspace(a, b, 12))
        reserved = cKDTree(fixed)

    # A child trigger is stored relative to its body, even across a bend.
    def runner(p, d, e, payload, verify, s, x, lead):
        # Use the same ground envelope for authored and generated sites.
        if (excluded(s, x) or s - lead <= green or s >= finish
                or any(abs(s - r['s']) < 2. and x*r['offset'] > 0 for r in runs)):
            raise NoSpace
        lane = escape_lane(track, pavement, s, x, clearance=prop_clearance)
        if lane is None:
            raise NoSpace
        if reserved is not None and reserved.query(lane)[0].min() < .9:
            raise NoSpace
        if used and cKDTree(np.asarray(used)[:, :2]).query(lane + origin[:2])[0].min() < .9:
            raise NoSpace
        v = xyz(s, x)
        if runner_blocks_view(track, shots, s, v - origin):
            raise NoSpace
        if desert_clear is not None:
            # A runner can clear the survey samples and still obscure the car
            # on the cooked centre spline. Try another site while we can.
            if (blocks_dressing_view(views, s, [[*(v-origin), .48, 2.]])
                    or not desert_clear(lane).all()):
                raise NoSpace
        if layout:
            # Fixed showcase shots cannot be raised to accommodate a new site.
            from replay_clearance import sight_edges, _eye_heights
            edges = sight_edges([[*(v-origin), .48, 2.]], [])
            for shot, targets in views:
                if (shot.start - 15 <= s <= shot.end + 15
                        and _eye_heights(shot.eye[:2], targets, edges).max() > shot.eye[2] + 1.e-6):
                    raise NoSpace
        ev = d.escape(e)
        require(("Left" in ev["sequence"]) == (x > 0), 'escape side')
        yaw = wrap(angle(s) + 90 - 5 * np.sign(x))
        a = body(p, d, e, payload, verify, v, yaw)
        trig = d.child(e, a["SplineTrigger"], "SplineTrigger")
        react = d.child(e, a["CrowdReactionNew"], "CrowdReactionNew")
        at = pos(s - lead) + origin
        target = rot(yaw).inv().apply((at - v) * 100)
        tr = d.read(trig, "ChildActorComponent")
        payload[keyp(p, trig)] = replace_unique(p.export_bytes(trig), tr["RelativeLocation"], target)
        payload[keyp(p, e)] = chance(d, e, ESCAPE, "<d")
        payload[keyp(p, react)] = chance(d, react, "CrowdReactionNewComponent", "<f")

        def check(dec):
            after = dec.escape(dec.pkg.exports[keyp(p, e)])
            for k in ("mesh", "skins", "anim", "sequence", "config", "skeletal", "materials"):
                require(ev[k] == after[k], 'animation reference')
            require(after["anim"] == "AB_CrowdReaction" and after["materials"], 'reaction setup')
            require(after["chance"] == after["component_chance"] == 1, 'reaction chance')
            np.testing.assert_allclose(after["xyz"], v, rtol=0, atol=1e-7)
            np.testing.assert_allclose(after["trigger"], at, rtol=0, atol=1e-7)

        verify.append(check)
        runs.append(
            dict(
                s=s,
                lead=lead,
                side=int(np.sign(x)),
                offset=x,
                sequence=ev["sequence"],
                xyz=v.tolist(),
                trigger=at.tolist(),
            )
        )
        return [v, at]

    def create(src, s, side, near=5.2, lead=68, curve=None, officials=(), signs_only=False, *, extra=None):
        nonlocal moved_runners
        p = donor(src)
        d = Decode(p)
        payload = {}
        ver = []
        coords = []
        override = src in (start, end)
        inactive = []
        moved = 0
        if signs_only:
            from sequence_scenery import boards_only
            require(layout and src == slip, 'authored distance boards')
            level, data = boards_only(p)
            payload[level] = data
        for j, e in enumerate([] if signs_only else escape(p)):
            if layout:
                goal, x, advance = next(reaction_data)
            else:
                goal, advance = s + j * 3.2, lead + j * 2
                x = side * ([1.36, 2.07, 1.75, 2.17][j] + rng.uniform(-.17, .12))
            # Seek a supported strip for each actor independently. An actor
            # can move along its own bank, never flip its animation side.
            limit = 110 if layout else 18
            for delta in sorted(range(-limit, limit+1, 2), key=abs):
                at = goal + delta
                lateral = np.sign(x) * min(abs(x), max(1., edge(at)-.18))
                try:
                    coords.extend(runner(p, d, e, payload, ver, at, lateral, advance))
                except NoSpace:
                    continue
                moved += int(delta != 0)
                break
            else:
                inactive.append(e)
        if inactive:
            if src == left and not coords:
                raise NoSpace
            from sequence_scenery import omit_reactions
            level, data = omit_reactions(p, inactive)
            payload[level] = data
        if escape(p):
            s = s + 21
        if not override:
            marshals = [e for e in p.exports if e.name.startswith("BC_Marshal_C_")]
            if marshals and not signs_only:
                places = ([(None, None, origin + xyz_yaw[:3], xyz_yaw[3]) for xyz_yaw in officials]
                          if layout else slots(s - 34, -side, len(marshals), 5))
                for e, (_, _, v, yaw) in zip(marshals, places, strict=True):
                    body(p, d, e, payload, ver, v, yaw)
                    coords.append(v)
            for i, e in enumerate([e for e in p.exports if e.name == "StaticMeshComponent0"]):
                require(src == slip, 'unexpected sign')
                obj = d.read(e, "StaticMeshComponent")
                m = import_path(p, obj["StaticMesh"]).split("DistanceSign")[-1]
                if layout:
                    st, y = next(sign_data)
                    sg = 1
                else:
                    st = curve - float(m)
                    sg = -1 if i < 3 else 1
                    choices = []
                    for y in np.arange(edge(st)+1.75, edge(st)+4, .2):
                        pt = xy(st, sg*y)
                        hit = banks.sample(*pt)
                        if (hit and hit[1] <= .6 and not occupied(pt+origin[:2], .9)
                                and route.query(pt)[0] > edge(st)+1.4 and clearance(pt) >= 0):
                            choices.append((clearance(pt), y))
                    if not choices:
                        raise NoSpace
                    _, y = max(choices)
                v = xyz(st, sg*y)
                index = keyp(p, e)
                yaw = angle(st) + 90
                payload[index] = move(d, e, "StaticMeshComponent", v, yaw)

                def check_sign(dec, idx=index, pos=v, heading=yaw, mesh=obj["StaticMesh"]):
                    volumes.append([*(pos-origin), .6, 2.4])
                    pose = dec.read(dec.pkg.exports[idx], "StaticMeshComponent")
                    require(pose["StaticMesh"] == mesh and not pose.get("AttachParent"), 'sign mesh')
                    np.testing.assert_allclose(pose["RelativeLocation"], pos * 100, rtol=0, atol=1e-6)
                    require(abs(wrap(pose["RelativeRotation"][1] - heading)) < 1e-6, 'sign yaw')

                ver.append(check_sign)
                coords.append(v)
                used.append(v)
                signposts.append([st, sg * y])
            require(all(
                e.name.startswith(
                    (
                        SPAWN,
                        ESCAPE,
                        "BC_CrowdManagedAmbientSound",
                        "StaticMeshActor",
                        "BC_Marshal_C_",
                        "SplineTrigger_GEN_VARIABLE_",
                    )
                )
                for i, e in actors(p)
            ), 'unexpected cell actor')
        g = [] if signs_only else groups(p)
        pairs = []
        if g:
            count = [len(d.group(e)["Elements"]) for e in g]
            if extra is not None:
                require(src in ordinary and len(extra) == sum(count), 'supplementary group size')
                spots = [(at, x, origin + point, yaw) for at, x, point, yaw in extra]
            elif layout:
                spots = []
                for _ in range(sum(count)):
                    at, lateral, yaw = next(people_data)
                    spots.append((at, lateral, xyz(at, lateral), yaw))
            else:
                spots = slots(s, side, sum(count), near)
            if paved and extra is None:
                # Fit the entire group and its front net as one unit. A
                # failed fit leaves no spectators, audio or partial barrier.
                if crowd_tape is not None:
                    def fit_group(at, bank, spacing):
                        return line(at, bank, spacing=spacing, group=spots)
                    if not group_barrier([o[0] for o in spots], side, fit_group):
                        raise NoSpace
                crowd_sites.append(float(np.mean([o[0] for o in spots])))
            for e, n in zip(g, count):
                targets = spots[:n]
                spots = spots[n:]
                bake_group(p, d, e, targets, payload, ver)
                coords.extend(t[2] for t in targets)
                pairs.append((e, targets))
            audio(p, d, pairs, payload, ver)
            if not layout and not paved and options['tape']:
                middle = np.median([o[0] for _, group in pairs for o in group])
                viewing_groups.append((float(middle), int(np.sign(pairs[0][1][0][1])), sum(count)))
        emit(src, p, payload, coords, ver, override, signs_only)
        if signs_only:
            rows[-1]['signs_only'] = True
        moved_runners += moved
        if inactive:
            skipped['runners'] += len(inactive)
            rows[-1]['inactive_runners'] = [keyp(p, e) for e in inactive]

    def line(s, side, authored=None, *, spacing=5.23, group=None):
        # Both native chains stay intact. Munster uses four supports, and
        # the authored Welsh route keeps its five original supports.
        nonlocal tape_metres
        paved = crowd_tape is not None and authored is None
        if paved:
            from dressing_munster import NET, RIBBON, particles, pole_pivots, template, treatment
            spacing = min(5.85, spacing * 1.1)
        ss = s + (np.arange(4) - 1.5 if paved else np.arange(-2, 3)) * spacing
        if min(ss) < 1 or max(ss) > length-1 or rail_overlap(reservations, side, ss[0], ss[-1]):
            return False
        if authored is None:
            occupants = occupied_index if group is None else cKDTree(np.asarray(used)[:, :2])
            if any(abs(r["s"] - s) < 22 and r["side"] == side for r in runs):
                return False
            # A ribbon must separate the whole group from the lane.
            reach = (1.5 if paved else 2.) * spacing + .5
            if group is None:
                nearby = lateral[(side*lateral > 0) & (abs(along-s) <= reach)]
            else:
                nearby = np.array([o[1] for o in group])
            nearest_person = np.min(abs(nearby), initial=np.inf)
            road_z = np.interp(ss, stations, points[:, 2])
            crowd_site = paved and len(nearby) >= 3
            setbacks = [1.32, 1.12, 1.63, 2., 2.34]
            if crowd_site:
                # Narrow shelves often have only a few usable centimetres
                # between the crowd and the protected one-metre lane margin.
                setbacks.extend([1.01, 1.22, 1.42, 1.52, 1.78, 1.87, 2.15, 2.55])
            offsets = np.max(edge(ss)) + np.array(setbacks)
            offsets = offsets[nearest_person >= offsets + .62]
            check_spans = crowd_clearance if paved else tape_clearance
            offsets = _clear_tape_offsets(ss, side, offsets, xy, origin, check_spans)
            if paved:
                style = treatment(crowd_site, s, side)
                offsets = _clear_tape_offsets(ss, side, offsets, xy, origin, foot_clearance)
        for offset in ((authored,) if authored is not None else offsets):
            try:
                vv = np.array([xyz(st, side * offset) for st in ss])
            except NoSpace:
                continue
            if authored is not None:
                break
            # A valid footing down the bank can still put the ribbon below
            # the road. Prefer the lip of the drop, keeping the lane clear.
            if not _tape_footing(vv[:, 2] - origin[2] - road_z, crowd_tape is not None):
                continue
            if occupants.query(vv[:, :2])[0].min() < .91:
                continue
            if max(abs(np.diff(vv[:, 2]))) > 1.38:
                continue
            if any(not 3.4 < np.linalg.norm(a - b) < (6.85 if paved else 6.1) for a, b in zip(vv, vv[1:])):
                continue
            samples = np.vstack([np.linspace(a[:2], b[:2], 10) for a, b in zip(vv, vv[1:])])
            gaps, nearest = route.query(samples - origin[:2])
            if (np.any(gaps < half[nearest]+1.) or np.min(check_spans(samples-origin[:2])) < 0
                    or occupants.query(samples)[0].min() < .65):
                continue
            # Reject a chord through a raised bank between two otherwise
            # valid poles. Allow for the sag of the native ribbon.
            if any((sample := banks.sample(*(mid[:2]-origin[:2]))) is None
                   or sample[0] > mid[2]-origin[2]+.6 for mid in (vv[1:]+vv[:-1])*.5):
                continue
            tops = vv - origin + np.array([0, 0, 1.13])
            posts = [[*(v - origin), .18, 1.25] for v in vv]
            if blocks_dressing_view(views, s, posts, list(zip(tops, tops[1:]))):
                continue
            break
        else:
            return False
        if paved:
            p = template(lvl, tape, style)
            pivots = pole_pivots(vv, style)
            root_idx = 11 if style == 'ribbon' else 10
            post_idx, link_idx, actor_idx = 12, 16, 19
        else:
            p = donor(tape)
            pivots = vv
            root_idx, post_idx, link_idx, actor_idx = 12, 14, 19, 23
        d = Decode(p)
        payload = {}
        root = p.exports[root_idx]
        require(root.name == ("SceneComponent_0" if root_idx == 11 else "Root"), 'tape root')
        # The Munster net frame is rotated in the stock survey. After
        # refitting, all child positions and particle rows use world axes.
        yaw = 0 if paved and style != 'ribbon' else None
        payload[root_idx] = move(d, root, "SceneComponent", vv[2], yaw)
        for j, v in enumerate(pivots):
            comp = p.exports[post_idx + j]
            require(comp.name == "StaticMeshComponent0", 'support')
            pose = d.read(comp, "StaticMeshComponent")
            require(pose["AttachParent"] == root_idx+1 and comp.outer == actor_idx+j, 'support link')
            payload[post_idx + j] = move(d, comp, "StaticMeshComponent", v - vv[2], 0)
        links = len(vv)-1
        for j in range(links):
            e = p.exports[link_idx + j]
            data = d.read(e, "TapeComponent")
            require(data["AttachParent"] == post_idx+1+j and data["AttachEndToActor"] == actor_idx+2+j, 'tape link')
            curve = np.array(data["InitialParticlesPositions"], dtype="<f4")
            delta = (vv[j + 1] - vv[j]) * 100 + np.subtract(data["EndLocation"], data["RelativeLocation"])
            if paved:
                new = particles(delta, curve)
            else:
                q = (np.arange(len(curve)) / (len(curve) - 1))[:, None]
                new = q * delta
                new[:, 2] -= 9 * np.sin(q[:, 0] * math.pi)
            raw = p.export_bytes(e)
            require(raw.count(curve.tobytes()) == 1, 'ribbon particles')
            raw = raw.replace(curve.tobytes(), new.astype("<f4").tobytes())
            old = struct.pack("<f", data["TapeLength"])
            require(raw.count(old) == 1, 'tape length')
            payload[link_idx + j] = raw.replace(old, struct.pack("<f", np.linalg.norm(delta)))

        def check(dec):
            for j in range(links):
                e = dec.pkg.exports[link_idx + j]
                link = dec.tape(e)
                if paved:
                    top = .926646118 if style == 'ribbon' else 1.026646118
                    np.testing.assert_allclose([link['a'][2], link['b'][2]], vv[j:j+2, 2] + top, atol=.001, rtol=0)
                np.testing.assert_allclose(link["a"][:2], vv[j, :2], rtol=0, atol=1e-5)
                np.testing.assert_allclose(link["b"][:2], vv[j + 1, :2], rtol=0, atol=1e-5)
                require(abs(link["length"] - link["nominal"]) < 0.001, 'rebuilt ribbon length')

        emit(tape, p, payload, list(vv), [check], sequence=len(poles)+1 if group else None)
        if group:
            crowd_nets.append((s, side, spacing))
            # The next fitting pass must leave the full barrier clear.
            used.extend(np.vstack([np.linspace(a, b, 14) for a, b in zip(vv, vv[1:])]))
        if paved:
            rows[-1].update(event_barrier=style, munster_source=RIBBON if style == 'ribbon' else NET)
        tape_metres += float(np.linalg.norm(np.diff(vv, axis=0), axis=1).sum())
        volumes.extend([*(v-origin), .18, 1.25] for v in vv)
        top = vv - origin + np.array([0, 0, 1.13])
        ribbons.extend(zip(top, top[1:]))
        poles.append([s, side, offset])
        return True

    def attempt(src, *args):
        # A cell contains linked components. If any part won't fit, release
        # its reserved spaces and never emit a partial copy.
        mark = len(used), len(runs), len(signposts)
        try:
            create(src, *args)
        except NoSpace:
            del used[mark[0]:]
            del runs[mark[1]:]
            del signposts[mark[2]:]
            return False
        return True

    progress('Fitting spectators and crowd audio to the surveyed banks.')
    density = options['density']
    compact_groups = moved_runners = 0
    if layout:
        # The edition stores authored locations and donor identifiers only.
        # Both paths use identical component writers and native readback.
        all_people, all_reactions, all_signs, pole_data = (
            iter(layout[k]) for k in ('people', 'reactions', 'signs', 'tape'))
        for site, (src, officials) in enumerate(layout['cells'], 1):
            require(src in (start, end, right, left, free, slip, tape, *ordinary), 'unknown dressing template')
            if src == tape:
                require(line(*next(pole_data)), 'showcase ribbon')
                continue
            # Consume a complete authored cell before deciding whether to
            # emit it. A rejected runner must not shift subsequent actors.
            p = donor(src)
            count = sum(len(Decode(p).group(e)['Elements']) for e in groups(p))
            people = [next(all_people) for _ in range(count)]
            runners = [next(all_reactions) for _ in escape(p)]
            signs = [next(all_signs) for e in p.exports if e.name == 'StaticMeshComponent0' and src == slip]
            people_data, reaction_data, sign_data = map(iter, (people, runners, signs))
            if (any(excluded(s, x) for s, x, _ in people)
                    or not attempt(src, 0, 0, 5.2, 68, None, officials)):
                skipped['unsafe_cells'] += 1
                skipped['spectators'] += count
                skipped['runners'] += len(runners)
                if signs:
                    sign_data = iter(signs)
                    create(src, 0, 0, signs_only=True)
        for remaining in (all_people, all_reactions, all_signs, pole_data):
            require(next(remaining, None) is None, 'unused authored positions')
    else:
        for site, (src, s, side) in enumerate(((start, green+8, -1), (end, min(finish+11, length-4), 1)), 1):
            if not attempt(src, s, side, 5.4):
                if attempt(ordinary[-1], s, side, 4.4):
                    compact_groups += 1
                else:
                    skipped['timing_areas'] += 1

        pending_signs = False
        for site, (kind, goal, side, lead) in enumerate(reactions(green, finish, density, options['officials']), 1):
            # A full set of paired distance boards needs usable ground on both
            # banks at all three offsets. Try another bend if that set won't fit.
            if pending_signs and side < 0 and goal + 440 < finish:
                kind = 'signs'
            src = {'pair': left, 'group': free, 'marshals': right, 'signs': slip}[kind]

            def rank(s):
                lane = np.array([xy(a, side * (edge(a)+x))
                                 for a in np.arange(s-1, s+14, 3) for x in (.5, 1.6, 2.7, 3.8)])
                open_space = np.clip(clearance(lane), -1, 1).mean()
                return open_space - .013*abs(turn(s)) - .006*abs(goal-s) - .01*abs(turn(s-25))

            sites = np.arange(max(goal-32, green+lead+2), goal+33, 3)
            for s in sorted(sites, key=rank, reverse=True)[:5]:
                if src != slip:
                    if attempt(src, s, side, 5.7, lead):
                        break
                    continue
                curves = sorted(np.arange(s+215, s+405, 5), key=lambda st: abs(turn(st, 20)), reverse=True)
                if any(attempt(src, s, side, 5.7, lead, curve) for curve in curves[:5]):
                    pending_signs = False
                    break
            else:
                if src == slip:
                    pending_signs = True
                skipped['reaction_sites'] += 1

        setbacks = [5.2, 5.8, 6.3, 7.5, 8.1]
        if paved:
            candidates = paved_banks(green, finish, turn, profile, excluded, reservations)
        elif desert_clear is not None:
            from desert_audience import banks as desert_banks
            candidates = desert_banks(green, finish, length, turn, rng, density)
            setbacks = [5.8, 6.2, 7.3, 8.4, 9.1]
        else:
            candidates = viewing_banks(green, finish, length, turn, rng, density)
        for i, (s, side) in enumerate(candidates):
            if paved:
                spacing = {'sparse': 200., 'auto': 125., 'dense': 75.}[density]
                if any(abs(s-at) < spacing for at in crowd_sites):
                    continue
            site = i + 3
            if i and i % 50 == 0:
                progress(f'Fitted {len(log):,} spectators.')
            src = ordinary[int(rng.choice([0, 1, 2, 3, 0, 1, 2, 3, 4, 5]))]
            near = float(rng.choice(setbacks))
            if i % 4 == 0 and finish-green > 180 and not options['tape']:
                near = 4.48
            if paved:
                near = 4.4
            if any(side == r["side"] and abs(s - r["s"]) < 20 for r in runs):
                near = max(near, 7.3)
            if paved:
                # Fit the 10-person cell before falling back to one of the
                # smaller four-person cells. Keep clear space between sites.
                large = src if src in ordinary[:4] else ordinary[3]
                small = ordinary[4 + i % 2]
                if attempt(large, s, side, near):
                    continue
                if large != ordinary[3] and attempt(ordinary[3], s, side, near):
                    continue
                if attempt(small, s, side, near):
                    compact_groups += 1
                else:
                    skipped['banks'] += 1
            elif not attempt(src, s, side, near):
                if src in ordinary[-2:] or not attempt(ordinary[-1], s, side, 4.4):
                    skipped['banks'] += 1
                    continue
                compact_groups += 1
        if options['tape']:
            progress('Fitting tape to crowds, technical bends and gaps along the stage.')
            # Keep tripods clear. Low ribbons can pass under a replay ray:
            # line() tests their 3D heights against the actual sampled cuts.
            tripods = np.array([[*shot.eye[:2], 1.55] for shot in shots]).reshape(-1, 3)
            tape_clearance = clearance_index(np.vstack((props, tripods)))
            occupied_index = cKDTree(np.asarray(used).reshape(-1, 3)[:, :2])
            along = np.asarray([v['s'] for v in log])
            lateral = np.asarray([v['offset'] for v in log])

            def fit(s, side, spacing):
                nonlocal site
                site = len(poles) + 1
                return line(s, side, spacing=spacing)

            missed = plan_tape(green, finish, turn, density, viewing_groups, fit, profile,
                               paved=crowd_tape is not None, existing=crowd_nets)
            if missed:
                skipped['tape_sites'] = missed

    # The three community installers can add standing groups after every
    # authored or automatic cell is final. Leave the editor plan untouched.
    original = len(log)
    if crowd_plan is not None:
        progress('Finding clear viewing spots at bends and crests.')
        sizes = []
        for src in ordinary:
            p = donor(src)
            sizes.append(sum(len(Decode(p).group(e)['Elements']) for e in groups(p)))
        additions = crowd_plan(track, green, finish, sizes, log, runs, poles, volumes, ribbons,
                               views, clearance, excluded, pavement)
        for site, (index, group) in enumerate(additions, 1000000):
            create(ordinary[index], 0, 0, extra=group)

    summary = dict(
        version=VERSION, settings=dict(options), seed=layout["seed"] if layout else SEED, people=len(log),
        groups=sum(len(groups(donor(r['source']))) for r in rows if not r.get('signs_only')),
        setup=dict(Counter(v['setup'] for v in log)), audio=sound_count,
        relocated_runners=moved_runners, spectator_boxes=len(log), runner_boxes=len(runs),
        escapes=len(runs), runners_by_type=dict(Counter(v['sequence'] for v in runs)),
        added_marshals=sum(3 if r['source'] == right else 2 if r['source'] == slip else 0 for r in rows if not r.get('signs_only')),
        signs=len(signposts), tapes=len(ribbons), poles=len(ribbons)+len(poles), tape_length_m=round(tape_metres, 2),
        added_cells=sum(not r['override'] for r in rows), overrides=sum(r['override'] for r in rows),
        smaller_groups=compact_groups, skipped=dict(skipped), cells=rows)
    if crowd_plan is not None:
        summary['added_spectators'] = len(log) - original
    progress(f"Checked {len(log):,} spectators, {len(runs)} reactions and {len(ribbons):,} tape spans.")
    return cells, summary, volumes, ribbons
