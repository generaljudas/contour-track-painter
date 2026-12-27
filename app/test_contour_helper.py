"""Host directory recovery with no external requests."""
import unittest
from unittest.mock import Mock, patch

import contour_helper


class DirectoryTests(unittest.TestCase):
    def test_retry_transient_outage_and_cache_only_checked_origins(self):
        origin = 'https://test.ngrok-free.dev'
        unavailable = Mock(status=503)
        ok = Mock(status=200)
        ok.read.return_value = b'{"origin":"https://test.ngrok-free.dev"}'
        with patch.object(contour_helper, '_directory', ('', 0)), patch('http.client.HTTPSConnection') as connect:
            connect.return_value.getresponse.side_effect = [unavailable, ok]
            self.assertEqual(contour_helper.sponsored_origin(), origin)
            self.assertEqual(contour_helper.sponsored_origin(), origin)
            self.assertEqual(connect.call_count, 2)
            self.assertEqual(connect.return_value.close.call_count, 2)

    def test_reject_redirect_and_unknown_origin(self):
        for status in (302, 200):
            with patch.object(contour_helper, '_directory', ('', 0)), patch('http.client.HTTPSConnection') as connect:
                response = Mock(status=status)
                response.read.return_value = b'{"origin":"https://example.invalid"}'
                connect.return_value.getresponse.return_value = response
                with self.assertRaises(ValueError):
                    contour_helper.sponsored_origin()
                self.assertEqual(connect.call_count, 1)
