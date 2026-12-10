"""Seed map and fail-closed speech policy tests; no live model/GPU needed."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "backend"))
import approved_omnivoice as approved
from seed_intelligence import SeedMap


class DummyOmniVoice:
    def __init__(self):
        self.calls = 0
    def generate(self, **kwargs):
        self.calls += 1
        assert kwargs["num_step"] == 10
        return [0.2*np.sin(np.linspace(0, 100, 24000, dtype=np.float32))]


class SeedMapTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.ref = self.root / "reference.wav"
        self.ref.write_bytes(b"synthetic-test-reference")

    def test_first_novel_second_previously_good_and_separate_voice(self):
        rank = SeedMap(self.root, self.ref, "voice-a", "10steps", "pt-br", "neutral")
        rank.record(seed=123456,role="top1",text="old phrase",score=0.81,
                    approved=True,reason="approved",steps=10,
                    generation_ms=900,biometric_ms=40)
        options = rank.proposals("new phrase")
        self.assertEqual(len({seed for seed, _ in options}), 4)
        self.assertEqual(options[0][1], "explore_guided")
        self.assertNotEqual(options[0][0],123456)
        self.assertEqual(options[1], (123456, "top1"))
        self.assertTrue((rank.root/"seed-ranking.json").is_file())
        self.assertNotEqual(rank.root, SeedMap(self.root,self.ref,"voice-b","10steps","pt-br","neutral").root)

    def test_block_bad_seed_after_eight_distinct_texts(self):
        rank = SeedMap(self.root,self.ref,"voice-a","10steps","pt-br","neutral")
        for i in range(8):
            rank.record(seed=77,role="top1",text=f"sample-{i}",score=0.2,
                        approved=False,reason="below_similarity",steps=10,
                        generation_ms=500,biometric_ms=40)
        self.assertNotIn(77,[seed for seed,_ in rank.proposals("another phrase")])
        blocklist=json.loads((rank.root/"seed-blocklist.json").read_text(encoding="utf-8"))
        self.assertEqual(blocklist["items"][0]["seed"],77)
        self.assertTrue((rank.root/"backups").is_dir())

    def test_four_failures_never_create_public_audio(self):
        policy=SeedMap(self.root,self.ref,"celia-oficial-v2","10steps-v1","pt-br","neutral")
        model=DummyOmniVoice()
        with patch.object(approved,"SeedMap",return_value=policy),\
             patch.object(policy,"proposals",return_value=[(91,"explore_guided"),(92,"top1"),
                                                            (93,"top2"),(94,"explore_guided")]),\
             patch.object(approved.gate,"evaluate",return_value=0.59),\
             patch("omnivoice.utils.common.fix_random_seed"):
            result=approved.synthesize_approved(model,self.ref,"reference","Olá","pt",.88,self.root,voice_id="celia-oficial-v2")
        self.assertEqual(result["status"],"NO_APPROVED_AUDIO")
        self.assertIsNone(result["path"])
        self.assertEqual(result["attempts"],4)
        self.assertEqual(model.calls,4)
        self.assertFalse((self.root/"saidas").exists())

    def test_second_candidate_passes_and_only_one_wav_is_published(self):
        policy=SeedMap(self.root,self.ref,"celia-oficial-v2","10steps-v1","pt-br","neutral")
        model=DummyOmniVoice()
        with patch.object(approved,"SeedMap",return_value=policy),\
             patch.object(policy,"proposals",return_value=[(91,"explore_guided"),(92,"top1"),
                                                            (93,"top2"),(94,"explore_guided")]),\
             patch.object(approved.gate,"evaluate",side_effect=[.59,.66]),\
             patch("omnivoice.utils.common.fix_random_seed"):
            result=approved.synthesize_approved(model,self.ref,"reference","Olá","pt",.88,self.root,voice_id="celia-oficial-v2")
        self.assertEqual(result["status"],"APPROVED")
        self.assertEqual(result["seed"],92)
        self.assertEqual(result["attempts"],2)
        self.assertEqual(result["steps"],10)
        self.assertGreater(result["similarity_ecapa"],.60)
        self.assertEqual(len(list((self.root/"saidas").glob("*.wav"))),1)
        self.assertEqual(len((policy.root/"observations.jsonl").read_text().splitlines()),2)

    def test_celia_oficial_usa_receita_shorts_v1_32_passos_seed_7319(self):
        """Ordem do dono 09/12/2026: voz oficial = receita Shorts V1 (32 passos, seed 7319, retentativas +101)."""
        class Dummy32(DummyOmniVoice):
            def generate(self, **kw):
                self.calls += 1; self.seen = getattr(self, "seen", []) + [kw["num_step"]]
                return [0.2*np.sin(np.linspace(0, 100, 24000, dtype=np.float32))]
        policy=SeedMap(self.root,self.ref,"celia-oficial-v1-shorts","32steps","pt-br","neutral")
        model=Dummy32(); seeds=[]
        with patch.object(approved,"mode_for",return_value="experimental"), patch.object(approved,"acoustic_load",return_value=(None,None,None,.413486620920887)), patch.object(approved,"SeedMap",return_value=policy),             patch.object(approved,"acoustic_evaluate",side_effect=[{"score":0.1,"threshold":.413486620920887,"decision":"reject","integrity_passed":True},{"score":0.9,"threshold":.413486620920887,"decision":"approve","integrity_passed":True}]),             patch("omnivoice.utils.common.fix_random_seed",side_effect=seeds.append):
            result=approved.synthesize_approved(model,self.ref,"reference","Olá","pt",.88,self.root)
        self.assertEqual(result["status"],"APPROVED")
        self.assertEqual(seeds,[7319,7420])
        self.assertEqual(model.seen,[32,32])
        self.assertEqual(result["steps"],32)


if __name__ == "__main__":
    unittest.main()
