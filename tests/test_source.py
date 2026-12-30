"""Source-distribution smoke checks use an ephemeral directory and no live services."""
import tempfile
import unittest
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from threading import Thread

from talent.mac_vault import Vault
from talent.server import Server


class SourceChecks(unittest.TestCase):
    def test_mac_storage_round_trip_and_wrong_password(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'fake.vault'
            value = 'fictional-only-value'
            good = Vault(path, 'example', 'testing-password-only')
            good.save(value)
            self.assertNotIn(value.encode(), path.read_bytes())
            self.assertEqual(good.load(), value)
            other = Vault(path, 'example', 'different-test-password')
            self.assertEqual(other.load(), '')
            self.assertTrue(other.error)
            self.assertEqual(good.load(), value)

    def test_local_service_and_origin_guard(self):
        with tempfile.TemporaryDirectory() as d:
            server = Server(Path(d) / 'test.sqlite3', 0)
            worker = Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                self.assertEqual(server.server_address[0], '127.0.0.1')
                url = 'http://' + server.host
                with urlopen(url + '/', timeout=5) as response:
                    self.assertIn(server.token.encode(), response.read())
                req = Request(url + '/api/me', data=b'{}', headers={
                    'Content-Type': 'application/json',
                    'Origin': 'https://example.invalid',
                    'X-TS-Session': server.token,
                })
                with self.assertRaises(HTTPError) as error:
                    urlopen(req, timeout=5)
                self.assertEqual(error.exception.code, 403)
            finally:
                server.shutdown()
                worker.join(timeout=5)
                server.server_close()
                server.app.close()
