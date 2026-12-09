import sys
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"/"backend"))
import approved_omnivoice as approved

@pytest.mark.parametrize("mode,steps,seed", [("live",10,123),("video",32,7319)])
def test_official_voice_modes_keep_same_identity_and_gate(tmp_path,mode,steps,seed):
    ref=tmp_path/"reference.wav"
    ref.write_bytes(b"synthetic reference")
    class Model:
        def generate(self,**kwargs):
            assert kwargs["num_step"]==steps
            assert kwargs["speed"]==0.88
            return [0.2*np.sin(np.linspace(0,100,24000,dtype=np.float32))]
    with patch.object(approved.SeedMap,"proposals",return_value=[(123,"test")]), patch.object(approved.gate,"evaluate",return_value=.65), patch("omnivoice.utils.common.fix_random_seed"):
        result=approved.synthesize_approved(Model(),ref,"ref","Oi","pt",.88,tmp_path,voice_id="celia-oficial-v1-shorts",generation_mode=mode)
    assert result["status"]=="APPROVED"
    assert result["generation_mode"]==mode and result["steps"]==steps
    assert result["voice_id"]=="celia-oficial-v1-shorts"
    assert result["seed"]==seed and result["threshold"]==.62
