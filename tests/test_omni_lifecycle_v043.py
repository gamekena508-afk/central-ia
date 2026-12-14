import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch
import numpy as np
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"/"backend"))
from omni_lifecycle import OmniLifecycle
import approved_omnivoice as approved

def test_one_resident_load_and_exclusive_ready_busy():
    lifecycle = OmniLifecycle()
    loading, release_load, warming, release_warm = Event(), Event(), Event(), Event()
    resident = object()
    def load():
        loading.set()
        assert release_load.wait(5)
        return resident
    def warm(model):
        assert model is resident
        warming.set()
        assert release_warm.wait(5)
        return {"status":"WARMED","attempts":2}
    with ThreadPoolExecutor(max_workers=2) as pool:
        f=pool.submit(lifecycle.initialize,load,warm)
        assert loading.wait(5)
        assert lifecycle.snapshot()["worker_state"]=="LOADING"
        assert not lifecycle.begin_job()
        other=pool.submit(lifecycle.initialize,load,warm)
        assert other.result(timeout=5)["load_count"]==1
        release_load.set()
        assert warming.wait(5)
        assert lifecycle.snapshot()["worker_state"]=="WARMING"
        assert lifecycle.snapshot()["engine_loaded"]
        assert not lifecycle.begin_job()
        release_warm.set()
        result=f.result(timeout=5)
    assert result["worker_state"]=="READY"
    assert result["warmup_attempts"]==2
    assert result["load_count"]==1
    assert lifecycle.model is resident
    for _ in range(5):
        assert lifecycle.begin_job()
        assert not lifecycle.begin_job()
        assert lifecycle.snapshot()["worker_state"]=="BUSY"
        lifecycle.end_job()
    assert lifecycle.snapshot()["load_count"]==1
    lifecycle.stop()
    assert lifecycle.model is None and lifecycle.snapshot()["worker_state"]=="STOPPED"

@pytest.mark.parametrize("fail_loading",[True,False])
def test_error_not_ready_and_no_automatic_reload(fail_loading):
    l=OmniLifecycle()
    def load():
        if fail_loading: raise RuntimeError("private")
        return object()
    result=l.initialize(load,lambda m:{"status":"NO_APPROVED_AUDIO"})
    assert result["worker_state"]=="ERROR"
    assert not result["ready"]
    assert l.model is None
    assert not l.begin_job()
    assert l.initialize(lambda:None,lambda m:None)["load_count"]==1

def test_silent_warmup_uses_same_recipe_gate_without_persisting(tmp_path):
    ref=tmp_path/"reference.wav"
    ref.write_bytes(b"fixture")
    class Model:
        def generate(self,**kwargs):
            assert kwargs["num_step"]==10 and kwargs["speed"]==.88
            return [np.sin(np.linspace(0,100,24000,dtype=np.float32))*.2]
    cut=approved.acoustic_load()[3]
    q={"decision":"approve","integrity_passed":True,"score":cut+.1,"threshold":cut}
    with patch.object(approved.SeedMap,"proposals",return_value=[(123,"test")]), \
         patch.object(approved.SeedMap,"record",side_effect=AssertionError("must not record")), \
         patch.object(approved,"acoustic_observe",side_effect=AssertionError("must not log training")), \
         patch.object(approved,"acoustic_evaluate",return_value=q), \
         patch("omnivoice.utils.common.fix_random_seed"):
        result=approved.synthesize_approved(Model(),ref,"ref","warmup","pt",.88,tmp_path,
            voice_id="celia-oficial-v1-shorts",generation_mode="live",warmup_only=True)
    assert result["status"]=="WARMED" and result["path"] is None
    assert result["attempts"]==1 and result["steps"]==10
    assert list(tmp_path.iterdir())==[ref]

def test_silent_warmup_not_approved_if_gate_fails(tmp_path):
    ref=tmp_path/"reference.wav"
    ref.write_bytes(b"fixture")
    class Model:
        def generate(self,**kwargs):
            return [np.sin(np.linspace(0,100,24000,dtype=np.float32))*.2]
    cut=approved.acoustic_load()[3]
    q={"decision":"reject","integrity_passed":True,"score":cut-.1,"threshold":cut}
    with patch.object(approved.SeedMap,"proposals",return_value=[(123,"test")]), \
         patch.object(approved.SeedMap,"record",side_effect=AssertionError("must not record")), \
         patch.object(approved,"acoustic_observe",side_effect=AssertionError("must not log training")), \
         patch.object(approved,"acoustic_evaluate",return_value=q), \
         patch("omnivoice.utils.common.fix_random_seed"):
        result=approved.synthesize_approved(Model(),ref,"ref","warmup","pt",.88,tmp_path,
            voice_id="celia-oficial-v1-shorts",generation_mode="live",warmup_only=True)
    assert result["status"]=="NO_APPROVED_AUDIO"
    assert list(tmp_path.iterdir())==[ref]
