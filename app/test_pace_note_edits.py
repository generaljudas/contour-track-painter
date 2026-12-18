"""Draft pace-note edits must preserve every call outside the edit list."""

import struct
from types import SimpleNamespace
import unittest

import project  # Set up the bundled native writer.
from collaboration import merge
from pace_note_edits import apply, for_project
from stagegen.build.writers import NoteOut, _hdr, pacenote_payload
from stagegen.extract.pacenote_table import read_pacenote_table


class PaceNoteTests(unittest.TestCase):
    def setUp(self):
        self.notes = [
            NoteOut(121.12501, 16., ['Into', 'Right5']),
            NoteOut(148.0, 30., ['Left6']),
            NoteOut(193.5, 20., ['Into', 'Right2'], 1, 'ExitCue'),
        ]
        self.edits = [
            {'station_m': 121.12500762939453, 'expected': ['Into', 'Right5'], 'cue': 'KinksStartingRight'},
            {'station_m': 148, 'expected': ['Left6'], 'cue': None},
        ]

    def test_group_and_remove_keep_the_exit_identity_and_timing(self):
        def table(data, names):
            return SimpleNamespace(d=data, names=names,
                                   exports=[SimpleNamespace(data_offset=0, serial_size=len(data))])

        empty = table(_hdr(1) + struct.pack('<iii', 0, 0, 0), [])
        baseline, names = pacenote_payload(empty, self.notes)
        original = read_pacenote_table(table(baseline, names))
        edits, expected = apply(self.notes, self.edits, 100, 300)
        payload, names = pacenote_payload(empty, self.notes, overrides=edits)
        actual = read_pacenote_table(table(payload, names))
        self.assertEqual(actual[0].tokens, ['KinksStartingRight'])
        self.assertEqual(actual[0].distance, original[0].distance)
        self.assertEqual(actual[0].length, original[0].length)
        self.assertEqual(actual[1], original[2])
        self.assertIs(expected[-1], self.notes[-1])
        self.assertEqual(self.notes[0].tokens, ['Into', 'Right5'])

    def test_retime_and_regrade_preserve_native_identity_and_modifiers(self):
        self.notes[1].tokens = ['Into', 'Left6', 'VeryLong']
        self.notes[0].length = self.notes[1].distance - self.notes[0].distance
        edit = dict(station_m=148, expected=self.notes[1].tokens, cue='RightHP', offset_m=-5)
        overrides, result = apply(self.notes, [edit], 100, 300)
        self.assertEqual((result[1].distance, result[1].tokens), (143, ['Into', 'RightHP', 'VeryLong']))
        self.assertAlmostEqual(result[0].length, 143 - self.notes[0].distance)
        self.assertIs(result[2], self.notes[2])
        empty = SimpleNamespace(d=_hdr(1) + struct.pack('<iii', 0, 0, 0), names=[])
        empty.exports = [SimpleNamespace(data_offset=0, serial_size=len(empty.d))]
        payload, names = pacenote_payload(empty, self.notes, overrides=overrides)
        rows = read_pacenote_table(SimpleNamespace(d=payload, names=names, exports=[
            SimpleNamespace(data_offset=0, serial_size=len(payload))]))
        self.assertEqual((rows[1].row, rows[1].distance, rows[1].tokens),
                         ('R0001', 143, result[1].tokens))
        self.assertEqual((rows[2].flag, rows[2].line_id), (1, 'ExitCue'))

    def test_keep_adjacent_timing_edits_independently_reversible(self):
        edit = dict(station_m=148, expected=['Left6'], cue='Left6', offset_m=22)
        after = dict(station_m=193.5, expected=['Into', 'Right2'], cue='Right2', offset_m=-22)
        for edits in ([edit, after], [edit], [after]):
            _, notes = apply(self.notes, edits, 100, 300)
            self.assertLessEqual(notes[1].distance + notes[1].length, notes[2].distance)
        for offset in (-14, 23, 1.5, True):
            with self.assertRaises(ValueError):
                apply(self.notes, [dict(edit, offset_m=offset)], 100, 300)
        with self.assertRaises(ValueError):
            apply(self.notes, [dict(edit, cue=None)], 100, 300)

    def test_rejects_a_shifted_or_different_baseline_cue(self):
        for changes in ({'station_m': 121.25}, {'expected': ['Right4']}):
            with self.assertRaisesRegex(ValueError, 'no longer matches'):
                apply(self.notes, [dict(self.edits[0], **changes)], 100, 300)
        with self.assertRaisesRegex(ValueError, 'no longer matches'):
            apply(self.notes, self.edits, 130, 300)

    def test_duplicate_approach_stations_do_not_block_a_unique_timed_call(self):
        approach = [NoteOut(0., 30., ['Left4']), NoteOut(0., 30., ['Crest'])]
        _, edited = apply(approach + self.notes, self.edits, 100, 300)
        self.assertEqual(edited[:2], approach)
        self.assertEqual(edited[2].tokens, ['KinksStartingRight'])
        with self.assertRaisesRegex(ValueError, 'share the selected station'):
            apply([self.notes[0], *self.notes], self.edits, 100, 300)

    def test_legacy_and_protected_projects(self):
        track = SimpleNamespace(key='lidar-0123456789ab', info={'supports_dressing': True})
        self.assertIsNone(for_project({}, track))
        self.assertEqual(for_project({'pace_note_edits': self.edits}, track), self.edits)
        track.info['official'] = True
        with self.assertRaisesRegex(ValueError, 'editable copy'):
            for_project({'pace_note_edits': self.edits}, track)

    def test_panuco_accepts_only_the_release_notes(self):
        import showcases
        row = showcases.catalog()[1]
        track = SimpleNamespace(key=row['key'], info={'supports_dressing': True, 'official': True})
        edits = showcases.layout(row['id'])['pace_note_edits']
        self.assertEqual(for_project({'pace_note_edits': edits}, track), edits)
        with self.assertRaisesRegex(ValueError, 'editable copy'):
            for_project({'pace_note_edits': edits[:-1]}, track)

    def test_shared_painting_keeps_target_pace_notes(self):
        base = dict(format='elatia-painter/1', stage='lidar-0123456789ab',
                    revision='fixture', added=[], removed=[])
        target = dict(base, pace_note_edits=self.edits)
        blended = merge(base, target, base)
        self.assertEqual(blended['project'], target)
        self.assertEqual(blended['summary']['kept_settings'], ['pace_note_edits'])


if __name__ == '__main__':
    unittest.main()
