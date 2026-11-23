"""Regressão: XTTS não pode iniciar pela Central IA."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "backend"))
from runtime import EngineManager

class Retirement(unittest.TestCase):
    def test_xtts_disabled_and_omni_active(self):
        manager = EngineManager()
        self.assertEqual(manager.engines["xtts"]["kind"], "retired")
        self.assertFalse(manager.status("xtts")["configured"])
        self.assertEqual(manager.engines["omni"]["kind"], "omni")
        with self.assertRaisesRegex(ValueError, "Motor aposentado"):
            manager.start("xtts")

if __name__ == "__main__":
    unittest.main()
