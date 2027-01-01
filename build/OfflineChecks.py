"""Run development checks on a local SSD without Steam, ACR or a desktop profile."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

APP = Path(__file__).resolve().parents[1] / 'app'
SUITES = (
    'test_lidar_import', 'test_fence_orientation', 'test_grass_alignment',
    'test_wildshift', 'test_greece_soft_fill', 'test_forest_fill', 'test_forest_banks', 'test_forest_autofill', 'test_forest_skyline', 'test_forest_roadside', 'test_dune_fade', 'test_ground_contact', 'test_ground_sampling', 'test_horizon',
    'test_forest_shade', 'test_canopy_material', 'test_forest_pavement', 'test_forest_rails', 'test_forest_posts',
    'test_landmarks', 'test_landmark_probe', 'test_power_lines',
    'test_driver_preview', 'test_desert_audience', 'test_desert_banks', 'test_desert_cells', 'test_desert_cuttings',
    'test_desert_folds', 'test_desert_foothill', 'test_desert_relief', 'test_desert_stands', 'test_gravel_banks',
    'test_ecosystem', 'test_dressing_munster', 'test_munster_banks', 'test_munster_forest', 'test_paved_woodland', 'test_pavement_ui', 'test_paved_build',
    'test_munster_canopy', 'test_munster_groundcover', 'test_munster_understory', 'test_pavement_contact', 'test_pavement_relief',
    'test_incremental_paint', 'test_instance_bounds', 'test_mesh_bounds', 'test_native_grass_material', 'test_new_stage_cook',
    'test_scene_roots', 'test_preview_cache', 'test_thumbnail', 'test_stock_reader', 'test_replay_cameras', 'test_replay_visibility', 'test_scenery_policy',
    'test_showcases', 'test_spectator_preview', 'test_continuous_ground', 'test_stage_dressing',
    'test_draft_listing', 'test_new_stage_install', 'test_survey_review', 'test_survey_assist',
    'test_survey_browser', 'test_survey_trace', 'test_wizard_memory', 'test_pace_note_edits',
    'test_free_draw_import', 'test_contour_helper', 'test_camber', 'test_stage_protection', 'test_stage_releases',
)


def editor_tests():
    node = shutil.which('node')
    if not node:
        raise SystemExit('Use Node.js 24 on PATH to run the editor checks.')
    tests = sorted(APP.glob('test_*.mjs'))
    if not tests:
        raise SystemExit('No editor tests found.')
    for test in tests:
        subprocess.run([node, test.name], cwd=APP, check=True)
    subprocess.run([node, '--test', 'test.mjs'], cwd=APP.parent/'experiments/free-draw', check=True)
    print(f'Passed {len(tests)} editor suites.', flush=True)


def survey_check(identity):
    import imported_track
    import project
    import replay_cameras
    start = time.perf_counter()
    stage = imported_track.create_starter(identity)['stage']
    track = project.track(stage)
    loaded = time.perf_counter()
    shots = replay_cameras.plan(track)
    if (not shots or shots[0].start != 0 or shots[-1].end != track.station[-1]
            or any(a.end != b.start for a, b in zip(shots, shots[1:]))
            or any(s.start >= s.end for s in shots)):
        raise RuntimeError('Incomplete replay coverage')
    print(f'{identity} | {track.station[-1]:.1f} m | {len(shots)} shots | '
          f'{loaded-start:.2f} s survey | {time.perf_counter()-loaded:.2f} s planning')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--ui-only', action='store_true', help='Skip scientific Python dependencies')
    group.add_argument('--survey', metavar='STARTER', help='Also plan camera cuts for one built-in survey')
    args = parser.parse_args()
    # Do this before importing Contour. Use a disposable profile and fail closed
    # if any test accidentally tries to discover a real game.
    with tempfile.TemporaryDirectory(prefix='contour-offline-') as scratch:
        root = Path(scratch).resolve()
        for name in list(os.environ):
            if name.startswith(('ACR_', 'CONTOUR_')):
                del os.environ[name]
        os.environ.update(LOCALAPPDATA=str(root / 'profile'), CONTOUR_DATA=str(root / 'work'),
                          CONTOUR_GAME_ROOT=str(root / 'no-game'),
                          TMPDIR=str(root), TMP=str(root), TEMP=str(root))
        tempfile.tempdir = str(root)
        editor_tests()
        if args.ui_only:
            return
        subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', '-s',
                        str(APP.parent/'build/StageInspection')], check=True)
        subprocess.run([sys.executable, '-I', '-B', str(APP.parent/'driver/test_driver.py')], check=True)
        if os.name == 'nt':
            subprocess.run([sys.executable, '-I', '-B', str(APP.parent/'driver/preview_doctor.py'),
                            str(root/'doctor-screens')], check=True)
        sys.path.insert(0, str(APP))
        sys.path.insert(1, str(APP.parent/'build'))
        import project  # Configure the bundled engine before loading the tests.
        if project.LAB != APP / 'engine':
            raise RuntimeError('Expected the bundled engine.')
        suites = SUITES + ('test_gold_hill_gravel',) + (('test_stage_management',) if os.name == 'nt' else ())
        suite = unittest.defaultTestLoader.loadTestsFromNames(suites)
        if not unittest.TextTestRunner().run(suite).wasSuccessful():
            raise SystemExit(1)
        if args.survey:
            survey_check(args.survey)


if __name__ == '__main__':
    main()
