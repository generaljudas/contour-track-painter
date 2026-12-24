import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import painter
import project
import stage_protection as guard
from scene import fingerprint


class ProtectionTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for mod, attr, path in ((painter, 'DATA', self.root), (project, 'APP', self.root/'app')):
            p = patch.object(mod, attr, path)
            p.start()
            self.addCleanup(p.stop)
        self.key = 'lidar-000000000001'
        self.source = 'lidar-000000000002'
        self.version = dict(content='a'*64, files='b'*64, camber='c'*64, recipe='d'*64, edit_count=5)
        self.plan = dict(stage=self.key, stage_version=self.version)
        self.plan['plan_id'] = fingerprint(self.plan)[:16]
        self.pin = dict(self.version, plan_id=self.plan['plan_id'], menu_provider='m.utoc',
                        baseline='e'*64, editor_stage=self.source, draft_id='1'*32)
        self.cfg = dict(format='contour-stage-protection/1', stages={self.key:self.pin})
        (self.root/guard.NAME).write_text(json.dumps(self.cfg))

    def test_only_the_working_draft_targets_the_drive(self):
        self.assertEqual(guard.target(self.source, '1'*32), self.key)
        self.assertEqual(guard.target('other', '2'*32), 'other')
        for stage, draft in ((self.key, '1'*32), (self.source, '2'*32)):
            with self.assertRaises(ValueError):
                guard.target(stage, draft)
        with self.assertRaises(ValueError):
            guard.block_restore(self.key)
        with self.assertRaises(ValueError):
            guard.review(dict(stage=self.source))

    def test_workspace_protection_is_independent_of_the_editor(self):
        project.APP.mkdir()
        (project.APP/guard.NAME).write_text('stale package data')
        self.assertEqual(guard.policies(), self.cfg['stages'])
        with patch.object(project, 'APP', self.root/'updated'):
            self.assertEqual(guard.target(self.source, '1'*32), self.key)
        with patch.object(painter, 'DATA', self.root/'other-workspace'):
            self.assertEqual(guard.policies(), {})

    def test_workspace_checksum_rejects_changed_or_missing_pins(self):
        pins = self.root/guard.NAME
        (self.root/(guard.NAME+'.sha256')).write_text(hashlib.sha256(pins.read_bytes()).hexdigest()+'\n')
        self.assertEqual(guard.policies(), self.cfg['stages'])
        self.pin['draft_id'] = '2'*32
        pins.write_text(json.dumps(self.cfg))
        with self.assertRaisesRegex(ValueError, 'pins changed'):
            guard.policies()
        pins.unlink()
        with self.assertRaises(FileNotFoundError):
            guard.policies()

    def test_only_an_unbroken_install_history_reaches_the_pin(self):
        active = dict(plan_id=self.plan['plan_id'], version=self.version, verified=True, menu_provider='m.utoc')
        guard.validate_lineage(self.key, self.pin, active, self.plan)
        prior = self.root/'builds'/'prior'
        prior.mkdir(parents=True)
        file = prior/'install-plan.json'
        file.write_text(json.dumps(self.plan))
        link = dict(baseline=self.pin['plan_id'], plan_id=self.pin['plan_id'],
                    content=self.pin['content'], camber=self.pin['camber'])
        plan = dict(stage=self.key, protected_parent=link, stage_version=dict(self.version, content='f'*64),
                    previous_metadata=dict(registration=dict(source=str(prior))))
        plan['plan_id'] = fingerprint(plan)[:16]
        now = dict(active, plan_id=plan['plan_id'], version=plan['stage_version'])
        guard.validate_lineage(self.key, self.pin, now, plan)
        file.write_text(json.dumps(dict(self.plan, stage='another')))
        with self.assertRaises(ValueError):
            guard.validate_lineage(self.key, self.pin, now, plan)
        with self.assertRaises(ValueError):
            guard.validate_lineage(self.key, self.pin, dict(active, menu_provider='other'), self.plan)

    def test_changed_plan_and_missing_or_wrong_confirmation_stop_install(self):
        link = dict(content='a'*64)
        plan = dict(protected_parent=link)
        with patch.object(guard, 'review', return_value=link):
            for code in (None, '', 'f'*12):
                with self.assertRaises(ValueError):
                    guard.check_apply(plan, {}, code)
            with self.assertRaises(ValueError):
                guard.check_apply({}, {}, 'a'*12)
            guard.check_apply(plan, {}, 'a'*12)

    def test_reject_lost_fixes(self):
        old = dict(route='forward', road='road', writers=dict(gravel_uv=2), extension_m=5.5,
                   survey='survey', surround='imperial_360', sand_lighting=2, dune_fade=1,
                   gravel_sections=[0], edit_count=2, scenery=True, verge_fit=True, bank_contact=2,
                   contact=2, placements=12, lighting=dict(precomputed_sun=False, sky_isolated=True))
        guard.validate_features(old, dict(old, placements=13))
        for field in ('surface_profile', 'surface_trial'):
            parent = dict(old, inputs={field:'installed'})
            with self.assertRaisesRegex(ValueError, 'gravel recipe'):
                guard.validate_features(parent, dict(parent, inputs={}))
        for k,v in dict(gravel_sections=[0,1], extension_m=8, lighting={}, placements=11,
                        survey='old', contact=1, bank_contact=None, edit_count=0, scenery=False,
                        sand_lighting=1, verge_fit=False, road='new').items():
            with self.subTest(field=k), self.assertRaises(ValueError):
                guard.validate_features(old, dict(old, **{k:v}))

    def test_repaint_must_still_match_the_saved_working_draft(self):
        with (patch('drafts.path', return_value=self.root/'draft.json'),
              patch('drafts._read_verified', return_value=dict(revision='latest'))):
            guard.check_saved_painting(self.pin, dict(source=self.source, painting='latest'))
            for source,revision in ((self.source, 'old'), (self.key, 'latest')):
                with self.assertRaises(ValueError):
                    guard.check_saved_painting(self.pin, dict(source=source, painting=revision))

    def test_mapped_draft_cannot_replace_generated_foliage_under_old_ids(self):
        from banked_paint import validate_refresh
        from greece_soft_fill import PREFIX
        previous = dict(stage=self.key, revision='original', added=[dict(id=PREFIX+'01', x=1)])
        source = dict(stage=self.source, revision='copy')
        doc = dict(previous, **source)
        validate_refresh(previous, doc, fingerprint(previous), source=source)
        with self.assertRaises(ValueError):
            validate_refresh(previous, dict(doc, added=[dict(id=PREFIX+'01', x=2)]),
                             fingerprint(previous), source=source)
