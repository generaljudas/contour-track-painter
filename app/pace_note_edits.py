"""Saved edits to generated co-driver calls on an editable LiDAR route."""

from collections import Counter
from dataclasses import replace
import math
import re
import struct


KINK_CALLS = {'KinksStartingLeft', 'KinksStartingRight'}
TURN = re.compile(r'(?:Left|Right)(?:[1-6]|HP)')
CALLS = KINK_CALLS | {'Crest'}
TURN_SEQUENCE = re.compile(r'(?:Into )?(Left|Right)(?:[1-6]|HP)(?: (?:Long|VeryLong))?')


def _station_key(metres):
    # Native cue stations are stored as float32. Match what the game reads.
    return struct.pack('<f', metres)


def validate(edits):
    if not isinstance(edits, list) or not 1 <= len(edits) <= 256:
        raise ValueError('Save between one and 256 pace note edits, or omit the field.')
    seen = set()
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) - {'offset_m'} != {'station_m', 'expected', 'cue'}:
            raise ValueError('A pace note edit needs a station, expected turn and replacement cue.')
        station, expected, cue = edit['station_m'], edit['expected'], edit['cue']
        if (type(station) not in (int, float) or not 0 <= station <= 100_000
                or not isinstance(expected, list)
                or not all(isinstance(token, str) for token in expected)):
            raise ValueError('Invalid pace note station or expected turn.')
        if not (TURN_SEQUENCE.fullmatch(' '.join(expected)) and ' '.join(expected).split() == expected or
                len(expected) == 1 and expected[0] in CALLS):
            raise ValueError('Unknown generated pace note.')
        if cue is not None and (not isinstance(cue, str) or not (TURN.fullmatch(cue) or cue in CALLS)):
            raise ValueError('Unknown replacement pace note.')
        offset = edit.get('offset_m', 0)
        if type(offset) is not int or abs(offset) > 100_000 or (cue is None and offset):
            raise ValueError('Use a whole-metre timing change on a spoken call.')
        key = _station_key(station)
        if key in seen:
            raise ValueError('Two pace note edits use the same station.')
        seen.add(key)


def for_project(doc, track):
    edits = doc.get('pace_note_edits')
    if 'pace_note_edits' not in doc:
        return None
    from imported_track import is_imported
    if not is_imported(track.key) or not track.info.get('supports_dressing') or doc.get('test_window'):
        raise ValueError('Pace note edits require a full LiDAR route.')
    if track.info.get('official'):
        from showcases import catalog, layout
        row = next((item for item in catalog() if item['key'] == track.key), None)
        if not row or edits != layout(row['id']).get('pace_note_edits'):
            raise ValueError('Open an editable copy to change the official pace notes.')
    validate(edits)
    return edits


def timing_limits(notes, i, start, finish):
    # Leave a gap at the halfway point so adjacent edits can be reset independently.
    station = notes[i].distance
    low = max(start - station, (notes[i-1].distance - station) / 2 + 0.05 if i else start - station)
    high = finish - station - 0.05
    if i + 1 < len(notes):
        high = min(high, (notes[i+1].distance - station) / 2 - 0.05)
    return min(0, math.ceil(low)), max(0, math.floor(high))


def preview(track):
    from imported_track import is_imported
    from lidar_native import fit_world, generated_notes, NOTES
    from native import sector_stations
    from new_stage_cook import world_road
    from project import game
    from stagegen.extract.zen import Package

    if not is_imported(track.key) or not track.info.get('supports_dressing'):
        raise ValueError('Pace notes require a full LiDAR route.')
    road, _ = world_road(track)
    road, _, _ = fit_world(road, [])
    timings = sector_stations(road)
    notes, _ = generated_notes(road, timings, Package(game().read(NOTES)))
    start, finish = timings[0], timings[-1]
    counts = Counter(_station_key(n.distance) for n in notes)
    return dict(start_m=start, calls=[
        dict(station_m=n.distance, expected=n.tokens, limits=timing_limits(notes, i, start, finish))
        for i, n in enumerate(notes) if start <= n.distance < finish and counts[_station_key(n.distance)] == 1])


def apply(notes, edits, start, finish):
    """Resolve each edit against its exact original cue before encoding."""
    validate(edits)
    by_station = {_station_key(note.distance): i for i, note in enumerate(notes)}
    counts = Counter(_station_key(n.distance) for n in notes)
    selected = {}
    moved = set()
    for edit in edits:
        station = edit['station_m']
        key = _station_key(station)
        if counts[key] > 1:
            raise ValueError(f'Multiple generated calls share the selected station at {station:.2f} m.')
        index = by_station.get(key)
        note = notes[index] if index is not None else None
        if note is None or not start <= note.distance < finish or note.tokens != edit['expected']:
            raise ValueError(f'The saved pace note no longer matches at survey station {station:.2f} m.')
        cue, offset = edit['cue'], edit.get('offset_m', 0)
        if cue is None:
            selected[index] = None
            continue
        low, high = timing_limits(notes, index, start, finish)
        if not low <= offset <= high:
            raise ValueError(f'Timing change at {station:.2f} m must be between {low} and {high} m.')
        if offset:
            moved.add(index)
        tokens = [cue]
        if TURN.fullmatch(cue) and any(TURN.fullmatch(t) for t in note.tokens):
            tokens = [cue if TURN.fullmatch(t) else t for t in note.tokens]
        selected[index] = replace(note, tokens=tokens, distance=note.distance + offset)
    kept = [(i, selected.get(i, n)) for i, n in enumerate(notes) if selected.get(i, n) is not None]
    for pos, (i, note) in enumerate(kept):
        following = kept[pos + 1] if pos + 1 < len(kept) else (None, None)
        if i in moved or following[0] in moved:
            end = following[1].distance if following[1] else finish
            if note.length > end - note.distance:
                selected[i] = replace(note, length=end - note.distance)
    return selected, [selected.get(i, n) for i, n in kept]
