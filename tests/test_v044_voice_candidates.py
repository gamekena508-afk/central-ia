import sys
from pathlib import Path
from unittest.mock import patch
import hashlib
import numpy as np
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"/"backend"))
from seed_ranking_v044 import rank,reorder,features
from voice_conditioning_v044 import ConditioningCache
import approved_omnivoice as approved

def row(seed,i,ok=True):
    return {"seed":seed,"text_sha256":str(i),"approved":ok,"generation_ms":1100,"text_features":features("Olá, tudo bem?")}

def test_rank_only_distinct_reliable_and_preserves_exploration():
    rows=[row(1,i) for i in range(6)] + [row(2,1)]*20 + [row(3,i,False) for i in range(10)]
    assert [x[0] for x in rank(rows,"Olá, tudo bem?","new")]==[1]
    legacy=[(7,"explore_guided"),(2,"top1"),(8,"explore_guided"),(9,"explore_guided")]
    result=reorder(legacy,rows,"Olá, tudo bem?","new")
    assert result[0]==(1,"v044_evidence")
    assert result[1]==legacy[0] and len({x[0] for x in result})==4
    assert rank(rows,"Olá, tudo bem?","0")==[]
    assert reorder(legacy,[],"new","new")==legacy

def test_conditioning_hit_revision_transcript_and_model(tmp_path):
    class M:
        calls=0
        def create_voice_clone_prompt(self,**kw):
            self.calls+=1
            assert kw["preprocess_prompt"] is True
            return object()
    c=ConditioningCache()
    m=M()
    f=tmp_path/"ref.wav";f.write_bytes(b"a")
    a,h,_=c.get(m,f,"ref","a");assert not h
    b,h,_=c.get(m,f,"ref","a");assert h and a is b and m.calls==1
    b,h,_=c.get(m,f,"new","a");assert not h and m.calls==2
    f.write_bytes(b"bb")
    b,h,_=c.get(m,f,"new","b");assert not h and m.calls==3
    m2=M();b,h,_=c.get(m2,f,"new","b");assert not h and m2.calls==1

@pytest.mark.parametrize("enabled",[False,True])
def test_same_recipe_and_gate_in_both_paths(tmp_path,monkeypatch,enabled):
    f=tmp_path/"ref.wav";f.write_bytes(b"reference")
    monkeypatch.setenv("CELIA_CONDITIONING_CACHE_V044","1" if enabled else "0")
    class M:
        def create_voice_clone_prompt(self,**kw):return object()
        def generate(self,**kw):
            assert kw["num_step"]==10 and kw["speed"]==.88
            assert ("voice_clone_prompt" in kw)==enabled
            return [np.sin(np.linspace(0,100,24000,dtype=np.float32))*.2]
    cut=approved.acoustic_load()[3]
    rejected={"decision":"reject","integrity_passed":True,"score":cut-.1,"threshold":cut}
    with patch.object(approved.SeedMap,"proposals",return_value=[(123,"test")]),patch.object(approved,"acoustic_evaluate",return_value=rejected),patch("omnivoice.utils.common.fix_random_seed"):
        result=approved.synthesize_approved(M(),f,"ref","warmup","pt",.88,tmp_path,voice_id="celia-oficial-v1-shorts",generation_mode="live",warmup_only=True)
    assert result["status"]=="NO_APPROVED_AUDIO" and result["path"] is None
    assert ("conditioning_hit" in result["timing_v042"])==enabled
