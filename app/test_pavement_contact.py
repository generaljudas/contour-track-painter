"""Tyre contact on synthetic asphalt, earth and cut banks. No game or draft required."""
from types import SimpleNamespace
import unittest

import numpy as np
from scipy.spatial import cKDTree

import project  # Initialise the portable engine paths.
from cook import arrays
from forest_pavement import _sections
from lidar_audit import Contact
from lidar_native import PHYS, _contact_error, collision_meshes, fit_world, ground_meshes
from lidar_scene import build_scene
from new_stage_cook import paved_track
from procmesh import ORIGIN
from test_forest_pavement import _survey


def _faces(mesh):
    return np.asarray(mesh['vertices'])[np.asarray(mesh['triangles'])]


def _flat_survey(x, width):
    offsets = np.arange(-12., 13.)
    sample = dict(center=np.column_stack((x, np.zeros((len(x), 2)))), offsets=offsets,
                  heights=np.zeros((len(x), len(offsets))), width_m=width, surface='gravel')
    return build_scene(sample, decorate=False)[0]


class PavementContact(unittest.TestCase):
    def test_flat_survey_recomputes_only_the_paved_fit_and_rejects_stale_coordinates(self):
        road = _flat_survey(np.arange(601)*.8, 4.5)
        origin = fit_world(road, [])[2]
        track = SimpleNamespace(road=road, fit=dict(rotation=np.eye(3).tolist(), origin_ue_m=origin.tolist()))
        paved = paved_track(track)
        cooked = fit_world(paved.road, [])[2]
        self.assertGreater(abs(cooked[2]-origin[2]), .001)
        np.testing.assert_array_equal(paved.fit['origin_ue_m'], cooked)
        np.testing.assert_array_equal(track.fit['origin_ue_m'], origin)
        self.assertNotIn('forest_pavement_contact', track.road)
        self.assertEqual(paved_track(paved).road, paved.road)
        self.assertEqual(paved_track(track).fit, paved.fit)
        track.fit['origin_ue_m'][0] += .1
        with self.assertRaisesRegex(ValueError, 'different coordinates'):
            paved_track(track)

    def test_long_narrow_route_requires_nearest_native_contact_vertices(self):
        road = _flat_survey(np.arange(12001)*.5, 2.)
        paved = paved_track(SimpleNamespace(road=road))
        cooked = fit_world(paved.road, [])[0]
        worst = 0.
        for name, mesh, _ in collision_meshes(cooked):
            vertices = np.asarray(mesh['vertices'])
            self.assertLessEqual(len(vertices), 60000)
            native = (vertices+ORIGIN)[:, [0, 2, 1]].astype('<f4')
            error = _contact_error(name, vertices, native, pavement=True)
            worst = max(worst, error)
            if error > .0002:
                with self.assertRaisesRegex(ValueError, 'Ground readback discrepancy'):
                    _contact_error(name, vertices, native, pavement=False)
            xyz = native[np.asarray(mesh['triangles'])][:, :, [0, 2, 1]]
            self.assertGreater(np.cross(xyz[:, 1]-xyz[:, 0], xyz[:, 2]-xyz[:, 0])[:, 2].min(), 0.)
            native[0, 1] = np.nextafter(native[0, 1], np.float32(np.inf))
            with self.assertRaisesRegex(ValueError, 'Unexpected native tyre-contact vertex'):
                _contact_error(name, vertices, native, pavement=True)
        self.assertGreater(worst, .0002)
        self.assertLess(worst, .0005)
        coarse = np.array([[16384., 300., 0.]], dtype='<f4')
        with self.assertRaisesRegex(ValueError, 'Insufficient native tyre-contact precision'):
            _contact_error('road', coarse[:, [0, 2, 1]]-ORIGIN, coarse, pavement=True)

    def topology(self, meshes):
        xyz = np.vstack([_faces(mesh) for mesh in meshes])
        native = (xyz+ORIGIN).astype('<f4')
        for triangles in (xyz, native):
            areas = np.cross(triangles[:, 1]-triangles[:, 0], triangles[:, 2]-triangles[:, 0])
            self.assertGreater(areas[:, 2].min(), 0.)
        points, mapping = np.unique(xyz.reshape(-1, 3), axis=0, return_inverse=True)
        ids = mapping.reshape(-1, 3)
        edges = np.stack([ids, np.roll(ids, -1, axis=1)], axis=-1).reshape(-1, 2)
        _, start, count = np.unique(np.sort(edges, axis=1), axis=0,
                                    return_index=True, return_counts=True)
        self.assertEqual(count.max(), 2)
        self.assertEqual(len(np.unique(edges, axis=0)), len(edges))
        # Including the original outward orientation detects reversed survey edges.
        border = points[edges[start[count == 1]]]
        cross = np.cross(xyz[:, 1]-xyz[:, 0], xyz[:, 2]-xyz[:, 0])
        return border, np.linalg.norm(cross, axis=1).sum()

    def test_original_surface_and_visible_lane_match_including_both_caps(self):
        for cut in (False, True):
            with self.subTest(cut=cut):
                track, parts = _survey(cut=cut, dense=True)
                original = list(ground_meshes(track.road))
                road = dict(track.road, forest_pavement_contact=True)
                contacts = list(collision_meshes(road))
                before, area = self.topology(m for _, m, _ in original)
                after, divided = self.topology(m for _, m, _ in contacts)
                np.testing.assert_array_equal(after, before)
                np.testing.assert_allclose(divided, area, rtol=1.e-12)
                lane = np.asarray(contacts[0][1]['vertices'])
                section = _sections(parts, track)[0][0]
                visual = arrays(section)[0]/100.-ORIGIN
                # Visual UV resets duplicate some seam vertices. Test both directions.
                self.assertLess(cKDTree(lane).query(visual)[0].max(), 1.e-9)
                self.assertLess(cKDTree(visual).query(lane)[0].max(), 1.e-9)

    def test_contact_preserves_relief_inside_and_across_the_seam(self):
        from pavement_relief import apply

        track, _ = _survey()
        road = apply(track.road)
        original = _faces(road['driving_mesh'])
        split = np.vstack([_faces(mesh) for name, mesh, _ in collision_meshes(road)
                           if name in ('road', 'road-margin')])
        # Independent wheel ray at every child face centroid against the
        # original cambers, hollows and diagonals, including both caps.
        contact = Contact(original.reshape(-1, 3), np.arange(len(original)*3).reshape(-1, 3))
        probe = split.mean(axis=1)
        height = [contact.elevation(xy) for xy in probe[:, :2]]
        np.testing.assert_allclose(height, probe[:, 2], atol=1.e-9, rtol=0)

    def test_wheel_contact_across_both_edges_and_up_cut_banks(self):
        track, _ = _survey(cut=True)
        road = dict(track.road, forest_pavement_contact=True)
        contacts = {}
        for name, mesh, material in collision_meshes(road):
            xyz = (np.asarray(mesh['vertices'])+ORIGIN).astype('<f4').astype(float)-ORIGIN
            contacts[name] = (Contact(xyz, np.asarray(mesh['triangles'])), material)
        lane = np.asarray(road['driving_mesh']['vertices']).reshape(-1, 7, 3)
        centre = lane[120, 3, :2]
        right = (lane[120, -1, :2]-centre)/2.
        for sign, label in ((-1, 'left'), (1, 'right')):
            for offset, key, surface in ((.85, 'road', 'TarmacSmooth'),
                                         (1.94, 'road-margin', 'GravelFine'),
                                         (2.03, label+'-shoulder', 'GravelFine'),
                                         (2.5, label+'-bank', 'Grass'),
                                         (3.5, label+'-verge', 'Grass')):
                xy = centre+sign*offset*right
                found = []
                for name, (contact, material) in contacts.items():
                    try:
                        contact.elevation(xy)
                    except ValueError as exc:
                        self.assertIn('Missing tyre contact', str(exc))
                    else:
                        found.append((name, material))
                self.assertEqual(found, [(key, PHYS+'PM_Surface'+surface)])

    def test_existing_asphalt_and_gravel_bindings_are_preserved(self):
        track, _ = _survey()
        for surface, first in (('asphalt', 'TarmacSmooth'), ('fine_gravel', 'GravelFine')):
            road = dict(track.road, surface=surface)
            old = list(ground_meshes(road))
            self.assertEqual(old[0][2], PHYS+'PM_Surface'+first)
            self.assertIs(old[0][1], road['driving_mesh'])
            for name, mesh, material in old[1:]:
                self.assertIs(mesh, road['terrain'][name])
                self.assertEqual(material, PHYS+'PM_Surface'+(
                    'GravelHard' if name.endswith('-shoulder') else 'GrassWales'))
        with self.assertRaisesRegex(ValueError, 'asphalt'):
            list(ground_meshes(dict(road, forest_pavement_contact=True)))


if __name__ == '__main__':
    unittest.main()
