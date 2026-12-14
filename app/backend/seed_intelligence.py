"""Seed intelligence: private per-voice ranking, feedback and fail-closed ECAPA gate.

No TTS/torch import at module import time. Historical 32-step data are hints, not approvals.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import secrets
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path

THRESHOLD = 0.60
# Corte proprio por voz (ordem do dono em 26/11/2026: passou uma voz masculina bugada na Celia a 60%; 65% deixava falas mudas, dono escolheu 62%).
VOICE_THRESHOLDS = {"celia-oficial-v2": 0.62, "celia-oficial-v1-shorts": 0.62}


def threshold_for(voice_id: str) -> float:
    return VOICE_THRESHOLDS.get(voice_id, THRESHOLD)
MAX_ATTEMPTS = 4
WRITE_LOCK = threading.RLock()
BLOCK_MIN = 8
BLOCK_RATE = 0.50
HISTORY = Path(__file__).resolve().parents[2] / "data" / "experimentos" / "datasets" / "celia" / "piper-expressivo-v1-v2" / "auto-omni" / "corpus-4k" / "seed-stats" / "seed-ranking.json"

def fingerprint(reference: Path, config: str, voice_id: str) -> str:
    return hashlib.sha256((str(voice_id) + "|" + file_hash(reference) + "|" + config).encode()).hexdigest()[:24]

def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def _observations(path: Path):
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

def _historical(language: str, tag: str):
    if not HISTORY.is_file():
        return []
    data = json.loads(HISTORY.read_text(encoding="utf-8"))
    prefix = language.lower() + "|" + tag.lower() + "|"
    rows = []
    for key, items in data.get("groups", {}).items():
        if key.lower().startswith(prefix):
            rows.extend((int(r["seed"]), int(r["evaluations"]), float(r["approval_rate"]),r["state"]) for r in items)
    return rows

class SeedMap:
    def __init__(self, root: Path, reference: Path, voice_id: str, config: str, language: str, tag: str):
        self.reference_hash = file_hash(reference)
        self.voice_id = voice_id
        self.config = config
        self.language = language.lower()
        self.tag = re.sub(r"[^a-z0-9_-]", "-", tag.lower())[:60] or "neutral"
        self.root = Path(root) / fingerprint(reference, config, voice_id) / self.language / self.tag.replace("/", "_")
        self.log = self.root / "observations.jsonl"

    def proposals(self, text: str):
        """First guided NEW, second best known, third alternative, fourth NEW.
        Numeric neighbor seeds do not imply similar audio. The guide uses prior
        success/negative outcomes as candidate source and eligibility only.
        """
        key = hashlib.sha256(text.encode()).hexdigest()
        with WRITE_LOCK:
            rows = _observations(self.log)
        by_seed = {}
        seen_for_text = set()
        for row in rows:
            seed = int(row["seed"])
            if row.get("text_sha256") == key:
                seen_for_text.add(seed)
            by_seed.setdefault(seed, []).append(bool(row.get("approved")))
        stats = {}
        for seed, values in by_seed.items():
            count = len(values)
            rate = sum(values)/count
            stats[seed] = (count, rate)
        blocked = {s for s, (count, rate) in stats.items() if count >= BLOCK_MIN and rate < BLOCK_RATE}
        good = sorted((s for s in stats if s not in blocked and s not in seen_for_text),
                      key=lambda s: (-(sum(by_seed[s])+1)/(len(by_seed[s])+2),-len(by_seed[s]),s))
        # Historical knowledge is a weak prior, especially because it used 32 steps.
        old_all = _historical(self.language, self.tag) if self.voice_id == "celia-oficial-v2" else []
        old_blocked = {s for s,n,rate,state in old_all if state == "BLOCKED"}
        blocked |= old_blocked
        old = sorted((r for r in old_all if r[3] != "BLOCKED"),
                     key=lambda x:(x[3] != "RANKED", -(x[1]*x[2]+1)/(x[1]+2), -x[1]))
        for seed,n,rate,_ in old:
            if seed not in stats and seed not in blocked and seed not in seen_for_text:
                good.append(seed)
        unique_good=list(dict.fromkeys(good))
        used=set(seen_for_text) | blocked
        # Experimental contextual selector: learn weak seed-bit associations
        # from past PASS/FAIL outcomes. Seeds are PRNG states and have no
        # guaranteed geometric or acoustic neighborhood. Shrink to 0.5 when
        # history is sparse, do not claim the predictor is a trained TTS model.
        counts = {}
        def observe_features(seed, positives, negatives, weight):
            for index in range(8):
                feature = (index, (seed >> (index * 4)) & 15)
                found = counts.setdefault(feature, [0.0, 0.0])
                found[0] += positives * weight
                found[1] += negatives * weight
        for seed, values in by_seed.items():
            observe_features(seed, sum(values), len(values)-sum(values), 1.0)
        for seed, n, rate, state in old_all:
            observe_features(seed, min(n, 8)*rate, min(n, 8)*(1-rate), 0.10)
        def predicted_success(seed):
            signal = 0.0
            for index in range(8):
                positive, negative = counts.get((index, (seed >> (index*4)) & 15), (0.0, 0.0))
                # Smoothed posterior, modest strength to avoid spurious patterns.
                signal += ((positive+5)/(positive+negative+10)-.5)
            return signal/8
        def novel():
            # Compare multiple distinct unseen candidates with the learned
            # positive/negative features rather than returning a blind random.
            pool = set()
            for _ in range(192):
                value = secrets.randbits(31)
                if value not in used and value not in unique_good:
                    pool.add(value)
                if len(pool) >= 64:
                    break
            if not pool:
                raise RuntimeError("seed_exploration_exhausted")
            best = max(pool, key=lambda s:(predicted_success(s),s))
            used.add(best)
            return best
        first=novel()
        if unique_good:
            second=next((x for x in unique_good if x not in used),None)
        else:
            second=None
        if second is None: second=novel()
        used.add(second)
        third=next((x for x in unique_good if x not in used),None)
        if third is None: third=novel()
        used.add(third)
        fourth=novel()
        legacy = [(first,"explore_guided"),(second,"top1" if unique_good else "calibrating"),
                (third,"top2" if len(unique_good)>1 else "explore_guided"),(fourth,"explore_guided")]
        if self.voice_id == "celia-oficial-v1-shorts" and "-10steps-" in self.config and os.getenv("CELIA_SEED_RANKER_V044","0") == "1":
            from seed_ranking_v044 import reorder
            return reorder(legacy, rows, text, key)
        return legacy

    def record(self, *, seed, role, text, score, approved, reason, steps, generation_ms, biometric_ms, quality=None):
        self.root.mkdir(parents=True, exist_ok=True)
        entry={"at":datetime.now(timezone.utc).isoformat(),"voice_id":self.voice_id,
               "reference_sha256":self.reference_hash,"config":self.config,"language":self.language,
               "tag":self.tag,"text_sha256":hashlib.sha256(text.encode()).hexdigest(),
               "seed":int(seed),"role":role,"steps":steps,"similarity_ecapa":float(score) if score is not None and quality is None else None,
               "quality":quality,"threshold":quality.get("threshold") if quality is not None else threshold_for(self.voice_id),"approved":bool(approved),"reason":reason,
               "generation_ms":round(generation_ms,2),"biometric_ms":round(biometric_ms,2)}
        from seed_ranking_v044 import features
        entry["text_features"] = features(text)
        with WRITE_LOCK:
            # Keep a recoverable snapshot of the previous event log per day.
            if self.log.is_file():
                backup = self.root / "backups" / ("observations-before-" + datetime.now(timezone.utc).strftime("%Y%m%d") + ".jsonl")
                if not backup.exists():
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(self.log, backup)
            with self.log.open("a",encoding="utf-8") as out:
                out.write(json.dumps(entry,ensure_ascii=False)+"\n")
                out.flush()
                os.fsync(out.fileno())
            # Derived files are disposable; observations.jsonl is append-only.
            rows = _observations(self.log)
            grouped = {}
            for row in rows:
                grouped.setdefault(int(row["seed"]),[]).append(row)
            ranking = []
            blocked = []
            for candidate, values in grouped.items():
                distinct = {r["text_sha256"]:r for r in values}
                values = list(distinct.values())
                n, passed = len(values), sum(bool(v["approved"]) for v in values)
                vals=[v["quality"]["score"] if v.get("quality") else v.get("similarity_ecapa") for v in values]
                vals=[float(s) for s in vals if s is not None]
                mean=sum(vals)/max(1,len(vals))
                record = dict(seed=candidate, evaluations=n, approved=passed,
                              approval_rate=passed/max(1,n), similarity_mean=mean,
                              state="BLOCKED" if n>=BLOCK_MIN and passed/n<BLOCK_RATE else
                                    "RANKED" if n>=BLOCK_MIN else "CALIBRATING")
                ranking.append(record)
                if record["state"]=="BLOCKED":
                    blocked.append(record)
            ranking.sort(key=lambda r:(r["state"]=="BLOCKED",
                         -((r["approved"]+1)/(r["evaluations"]+2)), -r["evaluations"]))
            for filename, data in (("seed-ranking.json",ranking),("seed-blocklist.json",blocked)):
                destination=self.root/filename
                temporary=self.root/(filename+".tmp")
                temporary.write_text(json.dumps({"schema_version":2,"voice_id":self.voice_id,
                    "config":self.config,"items":data},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
                os.replace(temporary,destination)
        return entry

class SimilarityGate:
    """Lazy CPU ECAPA; failures cannot be interpreted as approval."""
    def __init__(self):
        self.embedder=None
        self.references={}
        self.lock=threading.RLock()

    def evaluate(self, reference: Path, audio, sample_rate: int=24000):
        import numpy as np
        import soundfile as sf
        from speakeronnx import SpeakerEmbedder
        from speakeronnx.embedder import _resample_numpy
        with self.lock:
            if self.embedder is None:
                self.embedder=SpeakerEmbedder("wespeaker-ecapa512")
            ref_hash=file_hash(reference)
            if ref_hash not in self.references:
                self.references[ref_hash]=self.embedder.embed(str(reference))
            # Input is float32 mono at 24k from OmniVoice. Convert to ECAPA's sample rate.
            target=self.embedder.sample_rate
            array=np.asarray(audio,dtype=np.float32).reshape(-1)
            if not np.isfinite(array).all() or len(array)<sample_rate//3:
                raise ValueError("invalid_audio")
            if sample_rate!=target:
                array=_resample_numpy(array,sample_rate,target)
            embedding=self.embedder.embed(array)
            score=float(np.dot(embedding,self.references[ref_hash]))
            if not math.isfinite(score):
                raise ValueError("non_finite_similarity")
            return score
