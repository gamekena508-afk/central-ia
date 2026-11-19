"""Testes isolados da curadoria Célia V2; não escrevem no acervo real."""
import importlib
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest.mock import patch
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
curadoria = importlib.import_module("curadoria_celia_v2")

class CuradoriaV2Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        a = patch.object(curadoria, "DECISIONS", root / "decisions.jsonl")
        b = patch.object(curadoria, "GATE_REPORT", root / "gate.json")
        a.start()
        b.start()
        self.addCleanup(a.stop)
        self.addCleanup(b.stop)

    def test_existing_data_loaded(self):
        data = curadoria.all_data()
        self.assertEqual(len(data["script"]), 907)
        self.assertEqual(len(data["benchmark"]), 23)
        self.assertEqual(len(data["candidate"]), 0)
        keys = curadoria.lookup(data)
        self.assertIn(("benchmark", "plain:01"), keys)
        self.assertIn(("benchmark", "inline_tag:laughter"), keys)

    def test_reviews_are_append_only_and_training_disabled(self):
        valid = curadoria.lookup(curadoria.all_data())
        first = next(k for k in valid if k[0] == "script")
        curadoria.save_review({"kind": first[0], "id": first[1], "status": "approved",
                              "emotion": "question", "event": "unknown",
                              "ratings": {"similarity": 5},
                              "notes": "Texto selecionado"}, valid)
        result = curadoria.current_reviews()[first]
        self.assertEqual(result["status"], "approved")
        self.assertIsNone(result["ratings"]["similarity"])
        self.assertFalse(result["training_approved"])
        curadoria.save_review({"kind": first[0], "id": first[1], "status": "review",
                              "notes": "Voltar a avaliar"}, valid)
        self.assertEqual(curadoria.current_reviews()[first]["status"], "review")
        self.assertEqual(len(curadoria.load_jsonl(curadoria.DECISIONS)), 2)

    def test_invalid_id_status_and_rating_rejected(self):
        valid = curadoria.lookup(curadoria.all_data())
        first = next(k for k in valid if k[0] == "benchmark")
        cases = [
            {"kind": "script", "id": "inexistente", "status": "approved"},
            {"kind": first[0], "id": first[1], "status": "erase"},
            {"kind": first[0], "id": first[1], "status": "approved",
             "ratings": {"diction": 9}},
            {"kind": first[0], "id": first[1], "status": "approved",
             "emotion": "onix"},
        ]
        for obj in cases:
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                curadoria.save_review(obj, valid)
        self.assertFalse(curadoria.DECISIONS.exists())

    def test_preflight_rejects_unreviewed_dataset(self):
        report = curadoria.preflight("N0")
        self.assertFalse(report["allowed"])
        self.assertEqual(report["verified_clips"], 0)
        self.assertTrue(any("direitos" in item.lower() or "licenca" in item.lower() for item in report["blockers"]))
        self.assertTrue(curadoria.GATE_REPORT.is_file())
        with self.assertRaises(RuntimeError):
            curadoria.export_dataset("N0")

    def test_http_get_post_media_and_origin_protection(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), curadoria.ReviewHTTP)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = "http://127.0.0.1:" + str(server.server_port)
            def get(route):
                with urllib.request.urlopen(base + route, timeout=8) as res:
                    return json.load(res)
            state = get("/api/state")
            self.assertEqual(state["summary"]["counts"]["script"], 907)
            self.assertFalse(state["preflight"]["allowed"])
            page = get("/api/items?kind=benchmark&limit=4")
            self.assertEqual(page["total"], 23)
            self.assertEqual(len(page["items"]), 4)
            item = page["items"][0]
            with urllib.request.urlopen(base + "/media/benchmark/" +
                                        urllib.parse.quote(item["id"]), timeout=8) as res:
                self.assertEqual(res.read(4), b"RIFF")
            payload = json.dumps({"kind": "benchmark", "id": item["id"],
                                  "status": "review", "ratings": {"diction": 4, "similarity": 3},
                                  "emotion": "unknown", "notes": "Ouvir novamente"}).encode()
            req = urllib.request.Request(base + "/api/review", payload,
                    {"Content-Type": "application/json", "Origin": base}, method="POST")
            with urllib.request.urlopen(req, timeout=8) as res:
                self.assertTrue(json.load(res)["ok"])
            self.assertEqual(curadoria.current_reviews()[("benchmark", item["id"])]["ratings"]["diction"], 4)
            evil_req = urllib.request.Request(base + "/api/review", payload,
                    {"Content-Type": "application/json", "Origin": "https://not-local.example"},
                    method="POST")
            with self.assertRaises(urllib.error.HTTPError) as err:
                urllib.request.urlopen(evil_req, timeout=8)
            self.assertEqual(err.exception.code, 403)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_frontend_javascript_parses(self):
        page = curadoria.UI.read_text(encoding="utf-8")
        self.assertIn("max-width:760px", page)
        self.assertIn("Treinamento bloqueado", page)
        self.assertIn("api/review", page)
        node = shutil.which("node")
        if node:
            script = page.split("<script>", 1)[1].split("</script>", 1)[0]
            temp = Path(self.tmp.name) / "check-ui.js"
            temp.write_text(script, encoding="utf-8")
            proc = subprocess.run([node, "--check", str(temp)], text=True, capture_output=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)

if __name__ == "__main__":
    unittest.main()
