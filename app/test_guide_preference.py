import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import application
from automation import dispatch


class GuidePreferenceTests(unittest.TestCase):
    def test_dismissal_survives_workspace_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(application, 'PROFILE', Path(folder) / 'profile'):
                self.assertEqual(dispatch('guide.status'), {'dismissed': False})
                self.assertEqual(dispatch('guide.dismiss'), {'dismissed': True})
                self.assertEqual(dispatch('guide.status'), {'dismissed': True})
                self.assertEqual(dispatch('guide.dismiss'), {'dismissed': True})


if __name__ == '__main__':
    unittest.main()
