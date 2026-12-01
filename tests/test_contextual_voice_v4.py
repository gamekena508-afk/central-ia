import sys,json,hashlib
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app/backend"))
import contextual_voice_router as v
def fake(ok=False):
 calls=[]
 def g(a,t,end,target):
  calls.append(a.key());target.write_bytes(b"fixture-"+str(a.key()).encode())
  return {"eligible":ok,"failures":[] if ok else ["ECAPA"],"score":.73 if ok else .3,"float_score":.72 if ok else .31}
 return calls,g
@pytest.fixture(autouse=True)
def local_fixture_history(monkeypatch):
 rows=[dict(text="Uma frase de teste.",group=g,seed=s,steps=10,method="direct",ok=True,note=4,fear=False,source="old") for g in v.GROUPS for s in v.SEEDS]
 evidence=[dict(expert=e,cat=c,ok=True,joint=True,note=4) for e in ("V1","V2","V3") for c in ("normal","short_literal","short_free")]
 monkeypatch.setattr(v,"history",lambda:(tuple(rows),tuple(evidence)))
def test_history():
 rows,e=v.history()
 assert len(rows)==9 and len(e)==9

def test_one_budget_no_repeated_action(tmp_path):
 calls,g=fake()
 r=v.run("Não.","session","one","literal",None,g,tmp_path)
 assert r["status"]=="NO_APPROVED_AUDIO" and len(calls)==3 and len(set(calls))==3
 assert len(list((tmp_path/"audio").glob("*.wav")))==3
 assert v.run("Não.","session","one","literal",None,g,tmp_path)==r and len(calls)==3
 with pytest.raises(ValueError):v.run("Sim.","session","one","literal",None,g,tmp_path)
def test_human_note_persists(tmp_path):
 calls,g=fake(True)
 r=v.run("Uma frase normal para validar a voz.","session","one","literal",None,g,tmp_path)
 assert r["status"]=="APPROVED" and len(calls)==1 and r["similarity_ecapa"]==.72
 assert r["sha256"]==hashlib.sha256(Path(r["path"]).read_bytes()).hexdigest()
 v.save_rating(r["attempt_id"],5,False,"fixture",tmp_path)
 v.receipt("one","played",tmp_path);v.receipt("one","played",tmp_path)
 with v.connect(tmp_path) as db:
  assert db.execute("SELECT note,comment FROM ratings").fetchall()==[(5,"fixture")]
  assert db.execute("SELECT COUNT(*) FROM receipts").fetchone()==(1,)
 assert v.session_close("session",tmp_path)["completed"]==1
 with pytest.raises(ValueError):v.run("Outra frase.","session","two","literal",None,g,tmp_path)
 assert len(v.live_history(tmp_path)[0])==len(v.history()[0])+1
def test_literal_never_expands(tmp_path):
 calls=[]
 def g(a,t,end,target):
  calls.append((a.method,t));return {"eligible":False,"failures":["ECAPA"],"score":0,"float_score":0}
 v.run("Não.","s","u","literal","Outra frase.",g,tmp_path)
 assert all(a=="direct" and t=="Não." for a,t in calls)
def test_missing_wav_fail_closed(tmp_path):
 def g(*args):return {"eligible":True,"failures":[],"score":.8,"float_score":.8}
 r=v.run("Uma frase normal.","s","u","literal",None,g,tmp_path)
 assert r["status"]=="NO_APPROVED_AUDIO" and r["attempts"]==3
 assert all("missing_wav" in x["failures"] for x in r["evaluations"])
def test_no_global_seed_ban():
 rows,e=v.history();p=v.choose("Uma frase longa de teste.","literal",None,[],rows,e)
 assert p[2].group in v.GROUPS and p[2].seed in v.SEEDS
