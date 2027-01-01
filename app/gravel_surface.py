"""Elatia and Hafren profiles for the continuous dirt Forward overlay.

Use on a fresh, lane-localized painting, before fitting camber. Never run
against a world package, collision, or an already remapped painting.
"""
from hashlib import sha256
import struct

import numpy as np

from gravel_uv import PERIOD, local_section

VERSION = 'gravel-study-12'
BLEND_PROFILE = 'elatia-blend-v1'
BLEND_LABEL = 'Elatia Blend 1.0'
PRIOR_WEAR = 'elatia-wear-v2'
SUSTAINED_WEAR = 'elatia-wear-v3'
BRAKING_WEAR = 'elatia-wear-v4'
PROFILE_ID = 'elatia-wear-v5'
WEAR_PROFILES = (PRIOR_WEAR, SUSTAINED_WEAR, BRAKING_WEAR, PROFILE_ID)
PROFILE_NAME = 'Elatia gravel and wheel tracks'
FOREST_PROFILE = 'hafren-gravel-v4'
FOREST_LABEL = 'Welsh forest gravel'
PITCH_M = 4.05
DRY_GRAVEL = 0x00008000
# One lateral repeat in the source writer's mirrored channels.
TILE_M = 5.5


def _bend_wear(lane, distances):
    """Signed heading change on a 24 m baseline along the actual road."""
    from elatia_road_shoulder import attrs
    rows = attrs(lane)
    middle = np.isclose(rows['uv'][:, 2], .5)
    s, ix = np.unique(distances[middle], return_index=True)
    xy = rows['position'][middle][ix, :2] / 100.
    if len(s) < 3:
        raise ValueError('Gravel wear needs a sampled centre line.')

    def chord(offset):
        return np.column_stack([np.interp(s+offset, s, a) for a in xy.T]) - xy

    a, b = -chord(-12.), chord(12.)
    turn = np.arctan2(a[:, 0]*b[:, 1]-a[:, 1]*b[:, 0], (a*b).sum(axis=1))
    return s, np.tanh(turn*2.8)


def _forest_tracks(station, bend, fraction):
    """Vary the tyre mask along the route. Ease it out before the verge."""
    from habitat import smooth
    brake = np.abs(bend)
    patch = (.5 + .27*np.sin(.031*station+.5*np.sin(.073*station))
             + .16*np.cos(.047*station+1.4) + .07*np.sin(.14*station))
    ruts = smooth((.52*brake+.64*patch-.25)/.86)
    edge = 1.-smooth((abs(fraction-.5)-.31)/.21)
    # This layer reaches a dark, nearly saturated track at very low alpha.
    # Leave pale stretches between the more heavily worked corners.
    wear = np.rint((.65+10.4*ruts**1.55)*edge).astype('<u4')
    return DRY_GRAVEL | (wear << 24)


def _elatia_tracks(uv, station, bends, fraction, *, wear_profile=PROFILE_ID):
    """Sample continuous wear in metres across the lane and both shoulders."""
    from habitat import smooth
    s, turn = bends
    bend = np.interp(station, s, turn)
    approach = np.interp(station+17., s, turn)
    exit_turn = np.interp(station-10., s, turn)
    # The wear texture covers about 5.5 m in the shipping road meshes. Use
    # measured lateral metres from the original row, including narrow turns.
    offset = uv[:, 6]-.5
    drift = (.049*np.sin(.067*station)+.027*np.sin(.146*station+.43)
             + .084*bend-.049*approach-.022*exit_turn)
    uv[:, 4] = .5-np.clip(offset, -1.65, 1.65)
    if wear_profile != PROFILE_ID:
        uv[:, 4] += drift

    # Long stretches of relatively pale dirt, with sharper changes in the
    # tyre mask around braking zones. All samples use unwrapped station so
    # the same corner has the same appearance across render section splits.
    patch = (.47+.28*np.sin(.023*station+1.4*np.sin(.009*station))
             +.19*np.cos(.069*station+.9)+.11*np.sin(.17*station+2.))
    load = .42*abs(approach)+.45*abs(bend)+.13*abs(exit_turn)
    lateral = np.abs(fraction-.5)
    edge = 1.-smooth((lateral-.29)/.33)
    if wear_profile == PROFILE_ID:
        # Move the pressure with the grooves. A symmetric mask clips
        # the loaded side of the line and exposes the opposite repeat.
        inside = _racing_line(uv, station, bends)
        radius = np.abs(fraction-.5-.123*inside)
        wheel = 1.-smooth((radius-.223)/.253)
        edge += (wheel-edge)*smooth((np.abs(inside)-.12)/.68)
    # This overlay reaches dark grooves well before the alpha values of
    # the five-UV static road. Break up the two sides independently so a
    # braking patch never starts or ends as one stripe across the lane.
    pressure = (.11*np.cos(.051*station+4.1*fraction)
                + .064*np.sin(.127*station-5.4*fraction+1.3))
    mask = smooth((.69*patch+.58*load+pressure-.19)/.77)
    # Reserve the heavier grooves for approaches that stay loaded through
    # a tight bend. Fade both factors before rounding to the material mask.
    brake = smooth((load-.50)/.37)*smooth((mask-.42)/.52)
    ordinary = .40+4.85*mask**1.21+3.05*brake
    if wear_profile in (SUSTAINED_WEAR, BRAKING_WEAR, PROFILE_ID):
        # Signed curvature distinguishes a sustained turn from two quick
        # changes of direction. Keep v3 intact on already banked roads.
        sustained = np.abs(.24*approach+.58*bend+.18*exit_turn)
        grooves = 9.85*smooth((sustained-.44)/.35)
        if wear_profile in (BRAKING_WEAR, PROFILE_ID):
            # A second sample between the entry and the apex extends the
            # braking line on the way in. On exit the peak falls by one
            # level before both wheel paths fade out into the base gravel.
            entry = np.interp(station+8., s, turn)
            braking = np.abs(.22*approach+.30*entry+.36*bend+.12*exit_turn)
            ease = smooth((abs(exit_turn)-abs(approach)-.03)/.32)
            peak = (11.95-.98*ease)*smooth((np.maximum(braking, sustained)-.5)/.30)
            grooves = np.maximum(grooves, peak)
        ordinary = np.maximum(ordinary, grooves)
    wear = np.rint(ordinary*edge).astype('<u4')
    loose = np.rint(1.2*mask*(1.-smooth(lateral/.58))).astype('<u4')
    return DRY_GRAVEL | (wear << 24) | (loose << 16)


def _racing_line(uv, station, bends):
    """Keep the two layers of wheel wear mobile across the lane.

    The static Elatia roads have two mirrored pairs of surface coordinates
    with a separate lateral control between them. The procedural component
    has only four pairs. Its last slot needs the second full surface sample.
    """
    s, turn = bends
    # Average heading through approach, apex and exit. Opposite signs on
    # a quick change of direction let the path cross the crown of the road.
    arc = sum(w*np.interp(s+d, s, turn)
              for d, w in ((-36., .06), (-24., .12), (-12., .19), (0., .24),
                           (12., .20), (24., .13), (36., .06)))
    inside = np.interp(station, s, np.tanh(arc*2.85))
    line = .166*inside+.043*np.sin(.044*station+1.6)+.022*np.sin(.086*station+.41)
    uv[:, 4] += line
    # Small changes in offset keep both layers from tracing identical grooves.
    uv[:, 6] = 1.-uv[:, 4]+.060*np.sin(.039*station+2.3)+.039*np.cos(.078*station)
    return inside


def _map(section, lane, station, *, short_control=False, trim=False, forest=False, bends=None,
         joined=False, wear=False, wear_profile=PROFILE_ID, banks=None):
    from cook import arrays
    from elatia_road_shoulder import attrs

    buf = bytearray(section)
    records = attrs(buf)
    uv = records['uv']
    faces = arrays(section)[1]
    if (not len(faces) or faces.max() >= len(records) or uv.shape[1] != 8
            or not np.isfinite(uv).all() or not np.isfinite(records['position']).all()
            or not np.allclose(uv[:, 4]+uv[:, 6], 1, rtol=0, atol=1e-7)):
        raise ValueError('Unsupported continuous gravel coordinates.')

    fraction = uv[:, 2].copy()
    if short_control:
        fraction = (fraction-.25)*2
    if lane:
        if not np.allclose([fraction.min(), fraction.max()], [0, 1], rtol=0, atol=1e-7):
            raise ValueError('Expected the full unmodified driving band.')
        uv[:, 0] = np.clip(fraction, 0, 1)
        uv[:, 2] = .25 + .5*uv[:, 0]
        offset_m = TILE_M*(1.10*(fraction-.5))
    else:
        # _profile extrapolates U1 (lane fraction) and U3 (lateral metres
        # divided by 5.5) from the same measured row. Recover local width
        # without searching for the nearest road on the other side of a bend.
        span = abs(fraction-.5)
        if span.min() < .5-1e-7:
            raise ValueError('Roadside overlaps the driving band.')
        side = np.sign(fraction-.5)
        width = abs((uv[:, 6]-.5)*TILE_M)/span
        if width.min() <= 0:
            raise ValueError('Invalid roadside width.')
        distance = np.maximum(span-.5, 0)*width
        if short_control:
            distance = np.maximum(span-.5, 0)*18.2
        x, y = records['position'][:, :2].T
        scale = 3.35 + .26*np.sin(.32*x/100+.27*y/100+side) + .14*np.sin(.8*x/100-.58*y/100)
        if forest:
            scale = 2.30 + .62*np.sin(.26*x/100+.18*y/100+side) + .38*np.cos(.73*x/100-.61*y/100)
        phase = np.minimum(distance/scale, 1.)
        if forest and banks is not None and not joined:
            from forest_banks import transition
            phase = transition(phase, distance, scale, station, side, banks)
        if joined:
            # The same clearance mask continues onto the visual surround.
            phase = uv[:, 0].copy()
        elif trim:
            # On a narrow survey the soil can start inside the normal fade.
            # Reach its endpoint without moving any faces or widening the lane.
            phase = np.maximum(phase, uv[:, 0])
        uv[:, 0] = phase
        uv[:, 2] = .5 + side*(.25+.25*phase)
        offset_m = TILE_M*(side*(.55+distance*.23))

    # A constant sample at +/-0.5 produces transverse stripes. Continue
    # through the shoulder into the outer band before stopping the repeat.
    uv[:, 4] = .5-np.clip(offset_m/TILE_M, -.76, .76)
    # Elatia's common longitudinal pitch. These binary fractions remain
    # representable on BOTH sides of an origin shift in half precision.
    fine = np.rint(station/PITCH_M*128)/128
    uv[:, 1] = fine
    uv[:, 3] = .5 + fine*.5
    uv[:, 5] = uv[:, 7] = np.rint(station/100*2048)/2048
    # Offset wear smoothly in route metres, independent of render tiles.
    uv[:, 4] += .045*np.sin(station*.108) + .038*np.sin(station*.24 + .7)
    if forest:
        # Forest tracks occupy a narrower range of the coarse wear map.
        bend = np.interp(station, *bends) if bends is not None else np.zeros_like(station)
        uv[:, 4] = .5 + .76*(uv[:, 4]-.5) + .009*np.sin(station*.53 + 1.6*np.sin(.124*station))
        uv[:, 4] += .045*bend
        records['color'] = _forest_tracks(station, bend, fraction)
    elif wear:
        records['color'] = _elatia_tracks(uv, station, bends, fraction, wear_profile=wear_profile)
    else:
        records['color'] = DRY_GRAVEL
    mirrored = wear and wear_profile == PROFILE_ID
    if not mirrored:
        uv[:, 6] = 1-uv[:, 4]
    out = local_section(bytes(buf), metres_per_tile=PITCH_M)[0]
    if mirrored:
        # Each render tile has its own integer origin. Reverse the first
        # three longitudinal coordinates after localizing the four layers.
        local = bytearray(out)
        attrs(local)['uv'][:, 1:6:2] *= -1.
        out = bytes(local)
    after = attrs(out)[arrays(out)[1]]
    before = attrs(section)[faces]
    for field in ('position', 'normal', 'tangent'):
        if not np.array_equal(after[field], before[field]):
            raise ValueError('Gravel changed '+field)
    v = after['uv'][:, :, 1].astype('<f2')
    # The survey end caps can have a constant station by construction.
    if (not np.isfinite(after['uv']).all() or not np.isfinite(v).all()
            or np.any((np.ptp(v, axis=1) == 0) & (np.ptp(before['uv'][:, :, 1], axis=1) > 0))):
        raise ValueError('Lost longitudinal detail on the gravel surface.')
    return out


def stations(parts):
    """Use the unwrapped shoulder only to recover the lane's whole origin.

    Verify against the independent 100 m layer before sharing these values
    across a bank, hairpin or precision split.
    """
    from elatia_road_shoulder import attrs
    from scipy.spatial import cKDTree
    lane, strip, *rest = map(attrs, parts[:3])
    _, near = cKDTree(strip['position']).query(lane['position'])
    fine = lane['uv'][:, 1]
    distance = (fine + PERIOD*np.rint((strip['uv'][near, 1]-fine)/PERIOD))*3.6
    delta = distance/100 - lane['uv'][:, 5]
    if np.max(abs(delta-np.rint(delta))) > 1e-7:
        raise ValueError('Unexpected lane origin.')
    return [np.round(distance, 6)] + [np.round(a['uv'][:, 1]*3.6, 6) for a in (strip, *rest)]


def _join(parts):
    """The end caps can meet an interior lane vertex at either end of the survey."""
    from elatia_road_shoulder import attrs
    from scipy.spatial import cKDTree
    lane = attrs(parts[0])
    tree = cKDTree(lane['position'])
    for n in range(1, min(3, len(parts))):
        buf = bytearray(parts[n])
        side = attrs(buf)
        d, ix = tree.query(side['position'])
        cap = (d == 0) & (abs(lane['uv'][ix, 2]-.5) < .25-1e-7)
        side['uv'][cap, ::2] = lane['uv'][ix[cap], ::2]
        side['color'][cap] = lane['color'][ix[cap]]
        parts[n] = bytes(buf)

    vertices = np.concatenate([attrs(b) for b in parts[:3]])
    _, groups = np.unique(vertices['position'], axis=0, return_inverse=True)
    groups = groups.ravel()
    order = groups.argsort()
    shared = np.diff(groups[order]) == 0
    a, b = order[:-1][shared], order[1:][shared]
    uv = vertices['uv'].astype('<f2').astype(float)
    delta = uv[a]-uv[b]
    if (not shared.any() or not np.array_equal(delta, np.rint(delta))
            or not np.array_equal(vertices['color'][a], vertices['color'][b])):
        raise ValueError('Gravel coordinates or masks split at a shared vertex.')


def apply(raw, report, *, version=VERSION, short_control=False, forest=False, wear=False,
          wear_profile=PROFILE_ID, banks=None):
    """Return the new overlay and lane digest. Leave the input report intact."""
    from cook import component
    from native import import_path
    from stagegen.build.zen_write import rewrite_package
    from stagegen.extract.zen import Package

    from ground_masks import forest_road
    pk = Package(raw)
    index, head, parts, border, box, refs, tail = component(pk, True)
    # Where there is no solid shoulder, the blend starts right at the lane.
    # The outer soil layer is optional on narrow surveys.
    trim = 1 if report.get('transition', {}).get('triangles', {}).get('road', 1) == 0 else 2
    if (report.get('style') != 'continuous-dirt-v1' or 'surface_trial' in report
            or len(parts) <= trim or len(refs) != len(parts)
            or sha256(parts[0]).hexdigest() != report['road_section_sha256']
            or (trim == 2 and refs[0] != refs[1]) or refs[0] == refs[trim]
            or (import_path(pk, refs[0]) != forest_road(report['material']) if forest else not import_path(pk, refs[0]).endswith('/MI_ElatiaGravel1'))
            or import_path(pk, refs[trim]) != report['roadside_material']
            or not report['roadside_material'].endswith('/ContinuousGround/MI_RoadEdge')):
        raise ValueError('Expected a fresh continuous dirt lane, shoulder and blend.')
    # The old solid shoulder can also contain irregular survey triangles.
    # Draw both sets with one material and one distance rule.
    if version != VERSION or (wear and (forest or short_control or wear_profile not in WEAR_PROFILES)):
        raise ValueError('Unknown gravel trial.')
    if short_control:
        # Only the archived Gold Hill trial 3 has a prepacked lateral
        # coordinate, 9.1 m verges and unshifted coarse coordinates.
        from elatia_road_shoulder import attrs
        if report['gravel_uv']['version'] != 'gold-hill-edge-3':
            raise ValueError('Expected the short control painting.')
        distances = [np.round(attrs(b)['uv'][:, 5]*100, 6) for b in parts[:3]]
    else:
        distances = stations(parts[:trim+1])
    bends = _bend_wear(parts[0], distances[0]) if forest or wear else None
    joined = bool(report.get('joined_gravel_m'))
    mapped = [_map(part, i == 0, distances[i], short_control=short_control, bends=bends,
                   forest=forest, wear=wear, joined=joined, wear_profile=wear_profile, banks=banks,
                   trim=i == trim and not short_control and
                   report['transition']['nominal_blend_m'] < 4)
              for i, part in enumerate(parts[:trim+1])]
    _join(mapped)
    parts[:trim+1] = mapped
    refs[1] = refs[trim]
    body = (head + struct.pack('<I', len(parts)) + b''.join(parts) + border
            + box.astype('<f8').tobytes() + struct.pack(f'<I{len(refs)}i', len(refs), *refs) + tail)
    result = rewrite_package(pk, {index: body})
    saved = Package(result)
    _, _, readback, _, bounds, materials, _ = component(saved, True)
    if (readback != parts or materials != refs or not np.array_equal(bounds, box)
            or len(pk.exports) != len(saved.exports)
            or any(pk.export_bytes(e) != saved.export_bytes(saved.exports[i])
                   for i, e in enumerate(pk.exports) if i != index)):
        raise ValueError('Gravel mapping changed an unrelated export.')
    return result, sha256(parts[0]).hexdigest()


def profile(forest, wear):
    if forest:
        return FOREST_PROFILE, FOREST_LABEL
    return (PROFILE_ID, PROFILE_NAME) if wear else (BLEND_PROFILE, BLEND_LABEL)


def generate(raw, report, *, forest=False, wear=False, banks=None):
    """Map one fresh editor overlay and attach its reproducible recipe."""
    raw, lane = apply(raw, report, forest=forest, wear=wear, banks=banks)
    choice, name = profile(forest, wear)
    sections = [0, 1, 2] if report['transition']['triangles'].get('road') else [0, 1]
    report.update(road_section_sha256=lane, surface_trial=dict(
        version=VERSION, profile=choice, label=name, sections=sections))
    return raw
