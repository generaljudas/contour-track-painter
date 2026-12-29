"""Synthetic, unversioned component layouts. These tests never open an installed game."""

import struct
import unittest
from types import SimpleNamespace

import numpy as np
import project  # noqa: F401 - select the configured engine
from stagegen.build.level import RULES, TAILS, decode_components, patched_payload
from stagegen.build.wp import _placement_components
from stagegen.build.writers import _hdr_for
from stagegen.extract.scene import scene_transforms


def package(rule, fields=(), zeros=(), owner="StaticMeshActor", loc=(215., 410., 960.)):
    index = rule.L
    ids = [index + i for i in (*fields, 0, 1)]
    prefix = _hdr_for(ids, [index + i for i in zeros]) + struct.pack("<i", 1) * len(fields)
    raw = prefix + struct.pack("<6d", *loc, 14., -12., 9.) + TAILS.get(index, bytes(rule.trailer))
    export = SimpleNamespace(name="Test", class_index=7, outer=1, data_offset=0, serial_size=len(raw))
    actor = SimpleNamespace(name=owner, class_index=8, outer=-1, data_offset=len(raw), serial_size=0)
    return SimpleNamespace(exports=[export, actor], d=raw)


class ComponentRootTests(unittest.TestCase):
    def test_attach_parent_is_four_fields_before_location(self):
        for name, rule in RULES.items():
            for fields, zeros, expected in (((), (), True), ((-5,), (), True), ((-4,), (), False),
                                             ((-5, -4), (), False), ((), (-4,), True),
                                             ((-5,), (-4,), True), ((-4,), (-5,), False)):
                with self.subTest(name=name, fields=fields, zeros=zeros):
                    pk = package(rule, fields, zeros)
                    comp, = decode_components(pk, {7: rule})
                    self.assertEqual(comp.root, expected)
                    self.assertEqual(comp.zeros, tuple(rule.L + i for i in zeros))
                    self.assertEqual(patched_payload(pk, comp, comp.loc, comp.rot), pk.d)

    def test_inferred_layout_uses_same_parent_rule(self):
        rule = RULES["SceneComponent"]
        for fields, zeros, expected in (((-4,), (), False), ((-5,), (), True), ((), (-4,), True)):
            pk = package(rule, fields, zeros)
            transforms, indices = scene_transforms(pk)
            self.assertEqual(indices[7], rule.L)
            self.assertEqual(len(transforms), 1)
            self.assertEqual(transforms[0].root, expected)

    def test_legacy_tape_hiding_still_sees_attached_tape(self):
        rule = RULES["StaticMeshComponent"]
        for owner in ("TapePoleActor_0", "BC_TapeHandleActor_C_0", "StaticMeshActor_0"):
            with self.subTest(owner=owner):
                pk = package(rule, (-4,), owner=owner)
                self.assertFalse(list(_placement_components(pk, {7: rule}, "keep")))
                self.assertEqual(bool(list(_placement_components(pk, {7: rule}, "hide"))),
                                 owner != "StaticMeshActor_0")
                root = package(rule, owner=owner)
                self.assertEqual(len(list(_placement_components(root, {7: rule}, "keep"))), 1)

    def test_reject_signalling_nan_before_reductions(self):
        bad = struct.unpack("<d", struct.pack("<Q", 0x7ff0000000000001))[0]
        rule = RULES["SceneComponent"]
        pk = package(rule, loc=(bad, 1., 2.))
        with np.errstate(invalid="raise"):
            self.assertEqual(decode_components(pk, {7: rule}), [])


if __name__ == "__main__":
    unittest.main()
