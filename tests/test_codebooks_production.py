"""Checks for Codebooks production routing, allowlist and retained seed gate."""
import importlib
import json
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "backend"))
from fusion_codebooks import resolve_pair, ALLOWED_ALPHA
import server


class Response:
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False


class Contract(unittest.TestCase):
    def test_reference_pair_and_allowlist(self):
        a, b = resolve_pair(ROOT, "celia-blondie")
        self.assertTrue(a.is_file() and b.is_file())
        self.assertEqual(len(ALLOWED_ALPHA), 2)
        with self.assertRaisesRegex(ValueError, "not_authorized"):
            resolve_pair(ROOT, "../../arbitrary")

    def test_celia_enforces_codebooks_and_removes_seed(self):
        requests = []
        class FakeResponse(Response):
            def read(self):
                return b'{"status":"NO_APPROVED_AUDIO"}'
        def urlopen(req, timeout):
            requests.append(json.loads(req.data.decode()))
            return FakeResponse()
        status = {"state": "Ligado", "owner": "central", "port": 8002}
        with patch.object(server.MANAGER, "status", return_value=status), patch.object(server.urllib.request, "urlopen", side_effect=urlopen):
            out = server.synthesize({"channel":"celia", "language":"pt", "text":"Oi, turma!", "seed":42})
        self.assertEqual(out["status"], "NO_APPROVED_AUDIO")
        self.assertEqual(requests[0]["fusion_pair"], "celia-blondie")
        self.assertEqual(requests[0]["fusion_alpha"], .75)
        self.assertNotIn("seed", requests[0])

    def test_other_channels_are_not_fused(self):
        requests = []
        class FakeResponse(Response):
            def read(self):
                return b'{"status":"NO_APPROVED_AUDIO"}'
        def urlopen(req, timeout):
            requests.append(json.loads(req.data.decode()))
            return FakeResponse()
        status = {"state": "Ligado", "owner": "central", "port": 8002}
        with patch.object(server.MANAGER, "status", return_value=status), patch.object(server.urllib.request, "urlopen", side_effect=urlopen):
            server.synthesize({"channel":"kena", "language":"pt", "text":"Teste"})
        self.assertNotIn("fusion_pair", requests[0])


if __name__ == "__main__":
    unittest.main()
