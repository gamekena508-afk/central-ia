from pathlib import Path
import sys,hashlib,json,time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app/backend"))
import contextual_voice_router as v
D=v.DATA/"fixture-review"
# Separate synthetic fixture, never inserted into human production data.
with v.connect(D) as db:
 db.execute("INSERT OR IGNORE INTO sessions(id,created) VALUES (?,?)",("fixture-session",time.time()))
 for i in (1,2):
  uid=f"fixture-u{i}";aid=f"fixture-a{i}";p=D/"audio"/(aid+".wav");p.parent.mkdir(exist_ok=True)
  import wave
  with wave.open(str(p),"wb") as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(24000);f.writeframes(b"\0\0"*24000)
  result={"status":"APPROVED","attempt_id":aid}
  db.execute("INSERT OR IGNORE INTO utterances VALUES (?,?,?,?,?,?,?,?)",(uid,"fixture-session","Fala fictícia","literal",v.VERSION,"done",json.dumps(result),time.time()))
  db.execute("INSERT OR IGNORE INTO attempts VALUES (?,?,?,?,?,?,?,?)",(aid,uid,"V1",'["A",42,10,"direct"]',json.dumps({"eligible":True,"text":"Fala fictícia"}),str(p),hashlib.sha256(p.read_bytes()).hexdigest(),time.time()))
  db.execute("INSERT OR IGNORE INTO receipts(utterance,state,created) VALUES (?,?,?)",(uid,"played",time.time()))
print("fixture two synthetic WAVs prepared")
