"""Saved edits to generated turn calls on an editable LiDAR route."""

from dataclasses import replace
import re
import struct


KINK_CALLS = {'KinksStartingLeft', 'KinksStartingRight'}
TURN = re.compile(r'(?:Left|Right)[1-6]')


def _station_key(metres):
    # Native cue stations are stored as float32. Match what the game reads.
    return struct.pack('<f', metres)


def validate(edits):
    if not isinstance(edits, list) or not 1 <= len(edits) <= 256:
        raise ValueError('Save between one and 256 pace note edits, or omit the field.')
    seen = set()
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) != {'station_m', 'expected', 'cue'}:
            raise ValueError('A pace note edit needs a station, expected turn and replacement cue.')
        station, expected, cue = edit['station_m'], edit['expected'], edit['cue']
        if (type(station) not in (int, float) or not 0 <= station <= 100_000
                or not isinstance(expected, list)
                or not all(isinstance(token, str) for token in expected)):
            raise ValueError('Invalid pace note station or expected turn.')
        tokens = expected[1:] if expected[:1] == ['Into'] else expected
        if len(tokens) != 1 or not TURN.fullmatch(tokens[0]):
            raise ValueError('Only individual turn calls can be grouped into kinks.')
        if cue is not None and (not isinstance(cue, str) or cue not in KINK_CALLS):
            raise ValueError('Replace a turn call with a kinks cue or omit that call.')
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


def apply(notes, edits, start, finish):
    """Resolve each edit against its exact original cue before encoding."""
    validate(edits)
    by_station = {_station_key(note.distance): i for i, note in enumerate(notes)}
    if len(by_station) != len(notes):
        raise ValueError('Generated pace notes share a station.')
    selected = {}
    for edit in edits:
        station = edit['station_m']
        index = by_station.get(_station_key(station))
        if (not start <= station < finish or index is None
                or notes[index].tokens != edit['expected']):
            raise ValueError(f'The saved pace note no longer matches at survey station {station:.2f} m.')
        selected[index] = edit['cue']
    result = []
    for i, note in enumerate(notes):
        if i not in selected:
            result.append(note)
        elif selected[i] is not None:
            result.append(replace(note, tokens=[selected[i]]))
    return selected, result
