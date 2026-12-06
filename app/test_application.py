import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class BundledEngineTests(unittest.TestCase):
    def test_bundled_engine_boots_without_development_configuration(self):
        with tempfile.TemporaryDirectory(prefix='contour-empty-profile-') as profile:
            env=dict(os.environ,LOCALAPPDATA=profile)
            for name in ('ACR_STAGE_LAB','CONTOUR_PYTHON','CONTOUR_DATA','PYTHONPATH','PYTHONHOME','CONTOUR_GAME_ROOT'):
                env.pop(name,None)
            result=subprocess.run([sys.executable,'-B','-c',
                'from automation import dispatch; import project; from lidar_native import fit_world; import new_stage_cook,new_stage_menu,new_stage_install; assert project.LAB.name=="engine"; assert dispatch("stage.list")==[]; assert "collaboration.apply" in dispatch("api.describe")["methods"]'],
                cwd=Path(__file__).parent,env=env,capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
