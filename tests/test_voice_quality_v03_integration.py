import sys
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/backend'))
import approved_omnivoice as prod
import voice_quality_v03 as q
class Model:
    calls=0
    def generate(self,**kw):
        self.calls+=1
        return [.2*np.sin(np.arange(24000,dtype=np.float32)*.05)]
@pytest.mark.parametrize('mode,expected,ecapa_calls',[('experimental','APPROVED',0),('experimental_reject','NO_APPROVED_AUDIO',0)])
def test_route(mode,expected,ecapa_calls,tmp_path):
    ref=tmp_path/'reference.wav';ref.write_bytes(b'test')
    m=Model(); cut=.413486620920887; reject=mode.endswith('reject')
    quality=dict(method='acoustic-v03',model_version=q.VERSION,artifact_sha256=q.EXPECTED_SHA,qualification='experimental',score=cut-.1 if reject else cut+.1,threshold=cut,decision='reject' if reject else 'approve',integrity_passed=True,elapsed_ms=3.)
    with patch.object(prod,'acoustic_load',return_value=(None,None,None,cut)),patch.object(prod,'mode_for',return_value='experimental' if reject else mode),patch.object(prod,'acoustic_evaluate',return_value=quality),patch.object(prod.gate,'evaluate',return_value=.72) as legacy,patch.object(prod.SeedMap,'proposals',return_value=[(1,'test'),(2,'test')]),patch('omnivoice.utils.common.fix_random_seed'):
        result=prod.synthesize_approved(m,ref,'ref','Oi','pt',.88,tmp_path,generation_mode='live')
    assert result['status']==expected
    assert legacy.call_count==ecapa_calls
    if expected=='APPROVED':
        assert Path(result['path']).exists()
        assert result['similarity_ecapa'] is None and result['quality']==quality
    else:assert not (tmp_path/'saidas').exists()
    assert len((tmp_path/'logs/voice-quality-v03-attempts.jsonl').read_text().splitlines())==m.calls
