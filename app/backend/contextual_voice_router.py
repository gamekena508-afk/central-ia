"""V4: single controller, versioned registry, no seed-map fallback.
Human notes are distinct from automatically measured eligibility.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import hashlib,json,math,time,uuid,os,sqlite3,re
from functools import lru_cache
VERSION="celia-v4.1"
MAX_ATTEMPTS=3
DEADLINE_SECONDS=12
THRESHOLD=.62
ROOT=Path(__file__).resolve().parents[2]
DATA=ROOT/"data/voice-v4"
SEEDS=(42,1667480285,98765)
# Production candidate allowlist. B/C recording mixes remain laboratory-only pending asset authorization.
GROUPS=("A","D","E")
@dataclass(frozen=True)
class Action:
 group:str
 seed:int
 steps:int=10
 method:str="direct"
 def key(self):return (self.group,self.seed,self.steps,self.method)
def actions(text,alternative=None):
 a=[Action(g,s) for g in GROUPS for s in SEEDS]
 a.extend(Action(g,s,k) for g,s,k in (("D",98765,16),("E",42,24),("A",1667480285,24),("D",42,32)))
 if alternative:a.extend(Action(g,s,10,"expanded") for g,s in (("D",42),("A",42),("E",98765)))
 return a
def category(text,mode):
 return ("short_free" if mode=="free" else "short_literal") if len(text.split())<=3 else "normal"
def verified_json(p,h):
 raw=p.read_bytes()
 if hashlib.sha256(raw).hexdigest()!=h:raise RuntimeError("curation_snapshot_hash_mismatch")
 return json.loads(raw)
@lru_cache(maxsize=1)
def history():
 # The operator supplies the local, checksum-pinned dataset; never bundle human labels.
 digest=(DATA/"history.sha256").read_text(encoding="ascii").strip()
 if not re.fullmatch(r"[0-9a-f]{64}",digest):raise ValueError("invalid_history_checksum")
 data=verified_json(DATA/"history.json",digest)
 rows,evidence=data["rows"],data["evidence"]
 if not isinstance(rows,list) or not isinstance(evidence,list) or not rows:raise ValueError("invalid_history")
 for r in rows:
  if r.get("note") is not None and (type(r["note"]) is not int or not 1<=r["note"]<=5):raise ValueError("invalid_human_note")
 return tuple(rows),tuple(evidence)

def context_weight(t,u):
 return 1/(1+abs(len(t.split())-len(u.split()))*.4+abs(len(t)-len(u))*.025+abs(t.count("?")-u.count("?"))*.4+abs(t.count("!")-u.count("!"))*.3)
def estimates(text,a,rows):
 # Smoothed predictions, not human ratings. Separate technical and taste outcomes.
 near=[r for r in rows if r["group"]==a.group and r["method"]==a.method]
 w=[context_weight(text,r["text"])*(1 if r["seed"]==a.seed else .35)*(1 if r["steps"]==a.steps else .35) for r in near]
 p=(sum(x*float(r["ok"]) for x,r in zip(w,near))+1)/(sum(w)+2)
 labeled=[(x,r) for x,r in zip(w,near) if r["note"] is not None]
 q=(sum(x*(r["note"]>=4 and not r["fear"]) for x,r in labeled)+1)/(sum(x for x,r in labeled)+2)
 risk=(sum(x*bool(r["fear"] or r["note"]<=2) for x,r in labeled)+.2)/(sum(x for x,r in labeled)+2)
 return p,q,risk
def expert_rates(cat,evidence):
 out={}
 for v in ("V1","V2","V3"):
  r=[x for x in evidence if x["expert"]==v and x["cat"]==cat]
  n=len(r);ok=sum(x["ok"] for x in r);joint=sum(x["joint"] for x in r)
  # Rate estimated from data; prior never written as a human note.
  out[v]={"n":n,"technical":ok/n if n else None,"joint":joint/n if n else None,"ranking":(joint+1)/(n+2)}
 return out
def choose(text,mode,alternative,attempts,rows,evidence):
 cat=category(text,mode);rates=expert_rates(cat,evidence);seen={tuple(x["action"]) for x in attempts};last=attempts[-1] if attempts else None
 ranked=[]
 for v in ("V1","V2","V3"):
  hist=[r for r in rows if r["source"]=="old"] if v=="V1" else rows
  for a in actions(text,alternative):
   if a.key() in seen or (v=="V1" and (a.steps!=10 or a.method!="direct")):continue
   t=alternative if a.method=="expanded" else text
   p,q,risk=estimates(t,a,hist)
   score=.6*p*q+.4*rates[v]["ranking"]-.018*(a.steps-10)/10
   if v=="V3":
    score-=.18*risk
    if cat=="short_free" and a.method=="expanded":score+=.09
   if last:
    if v==last["expert"]:score-=.035
    if a.group==last["action"][0]:score-=.045
    if a.seed==last["action"][1]:score-=.015
    if v=="V3" and any(f in last["failures"] for f in ("sub20","DC","ASR")) and a.group==last["action"][0]:score-=.15
    if v=="V3" and last["failures"]==["ECAPA"] and a.group==last["action"][0] and a.steps>last["action"][2] and last.get("score",0)>=.55:score+=.08
   ranked.append((score,v,a,{"technical_prediction":p,"human_preference_prediction":q,"risk_prediction":risk,"expert_rates":rates[v]}))
 if not ranked:return None
 return max(ranked,key=lambda x:x[0])
def connect(directory=DATA):
 directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
 db=sqlite3.connect(directory/"ledger.sqlite3",timeout=10)
 db.execute("PRAGMA journal_mode=WAL");db.execute("PRAGMA synchronous=FULL")
 db.executescript("""CREATE TABLE IF NOT EXISTS utterances(id TEXT PRIMARY KEY,session TEXT NOT NULL,text TEXT NOT NULL,mode TEXT NOT NULL,version TEXT NOT NULL,state TEXT NOT NULL,result TEXT,created REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS attempts(id TEXT PRIMARY KEY,utterance TEXT NOT NULL,expert TEXT NOT NULL,action TEXT NOT NULL,metrics TEXT NOT NULL,path TEXT,sha TEXT,created REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS ratings(id INTEGER PRIMARY KEY AUTOINCREMENT,attempt TEXT NOT NULL,note INTEGER, fear INTEGER,comment TEXT,created REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS receipts(id INTEGER PRIMARY KEY AUTOINCREMENT,utterance TEXT NOT NULL,state TEXT NOT NULL,created REAL NOT NULL,UNIQUE(utterance,state));
 CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,created REAL NOT NULL,closed REAL);""")
 return db
def validate_id(s):
 if not isinstance(s,str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}",s):raise ValueError("invalid session or utterance ID")
 return s
def save_rating(attempt,note,fear,comment,directory=DATA):
 if type(note) is not int or not 1<=note<=5 or type(fear) is not bool or not isinstance(comment,str) or len(comment)>2000:raise ValueError("invalid rating")
 with connect(directory) as db:
  r=db.execute("SELECT path,sha FROM attempts WHERE id=?",(attempt,)).fetchone()
  if not r or not r[0] or hashlib.sha256(Path(r[0]).read_bytes()).hexdigest()!=r[1]:raise ValueError("audio_integrity")
  db.execute("INSERT INTO ratings(attempt,note,fear,comment,created) VALUES (?,?,?,?,?)",(attempt,note,int(fear),comment,time.time()))
def session_close(session,directory=DATA):
 validate_id(session)
 with connect(directory) as db:
  db.execute("UPDATE sessions SET closed=COALESCE(closed,?) WHERE id=?",(time.time(),session))
  rows=db.execute("SELECT u.id,u.result FROM utterances u WHERE u.session=? AND u.state='done'",(session,)).fetchall()
 return {"session":session,"completed":len(rows)}
def receipt(utterance,state,directory=DATA):
 validate_id(utterance)
 if state not in ("delivered","played","failed","interrupted"):raise ValueError("invalid receipt")
 with connect(directory) as db:
  if not db.execute("SELECT 1 FROM utterances WHERE id=?",(utterance,)).fetchone():raise ValueError("unknown utterance")
  db.execute("INSERT OR IGNORE INTO receipts(utterance,state,created) VALUES (?,?,?)",(utterance,state,time.time()))
def live_history(directory):
 rows,evidence=history();rows=list(rows);evidence=list(evidence)
 with connect(directory) as db:
  rr=db.execute("""SELECT u.text,u.mode,a.expert,a.action,a.metrics,r.note,r.fear FROM attempts a JOIN utterances u ON u.id=a.utterance LEFT JOIN ratings r ON r.id=(SELECT MAX(id) FROM ratings WHERE attempt=a.id)""").fetchall()
  outputs=db.execute("SELECT text,mode,result FROM utterances WHERE state='done'").fetchall()
  notes={r[0]:(r[1],r[2]) for r in db.execute("SELECT attempt,note,fear FROM ratings WHERE id IN (SELECT MAX(id) FROM ratings GROUP BY attempt)")}
 for t,mode,v,action,m,n,f in rr:
  g,s,k,method=json.loads(action);m=json.loads(m)
  rows.append(dict(text=m.get("text",t),group=g,seed=s,steps=k,method=method,ok=m["eligible"],note=n,fear=bool(f),source="live"))
 for t,mode,result in outputs:
  r=json.loads(result)
  if r.get("status")=="APPROVED" and r.get("attempt_id") in notes:
   n,f=notes[r["attempt_id"]];evidence.append(dict(expert=r["expert"],cat=category(t,mode),ok=True,joint=n>=4 and not f,note=n))
 return rows,evidence
def run(text,session,utterance,mode,alternative,generate,directory=DATA,deadline=DEADLINE_SECONDS):
 # generate(action, effective_text, absolute_monotonic_deadline) returns metrics + WAV bytes/path.
 validate_id(session);validate_id(utterance)
 if mode not in ("literal","free") or not isinstance(text,str) or not text.strip():raise ValueError("invalid speech")
 if mode=="literal":alternative=None
 directory=Path(directory);started=time.monotonic();end=started+min(float(deadline),DEADLINE_SECONDS)
 with connect(directory) as db:
  old=db.execute("SELECT text,session,mode,state,result FROM utterances WHERE id=?",(utterance,)).fetchone()
  if old:
   if old[:3]!=(text,session,mode):raise ValueError("idempotency_conflict")
   if old[3]=="done":return json.loads(old[4])
   raise RuntimeError("utterance_already_running_or_interrupted")
  if db.execute("SELECT closed FROM sessions WHERE id=?",(session,)).fetchone() not in (None,(None,)):raise ValueError("session_closed")
  db.execute("INSERT OR IGNORE INTO sessions(id,created) VALUES (?,?)",(session,time.time()))
  db.execute("INSERT INTO utterances VALUES (?,?,?,?,?,?,?,?)",(utterance,session,text,mode,VERSION,"running",None,time.time()))
 attempts=[];chosen=None
 try:
  rows,evidence=live_history(directory)
  for i in range(MAX_ATTEMPTS):
   if time.monotonic()>=end:break
   pick=choose(text,mode,alternative,attempts,rows,evidence)
   if not pick:break
   _,v,a,pred=pick;aid=uuid.uuid4().hex
   target=directory/"audio"/(aid+".wav");target.parent.mkdir(exist_ok=True)
   effective=alternative if a.method=="expanded" else text
   m=generate(a,effective,end,target);m.update(text=effective,expert=v,action=list(a.key()),attempt_id=aid,predictions=pred)
   if time.monotonic()>end:m["eligible"]=False;m["failures"]=list(m["failures"])+["deadline"]
   digest=hashlib.sha256(target.read_bytes()).hexdigest() if target.is_file() else None
   if m["eligible"] and not digest:m["eligible"]=False;m["failures"].append("missing_wav")
   with connect(directory) as db:
    db.execute("INSERT INTO attempts VALUES (?,?,?,?,?,?,?,?)",(aid,utterance,v,json.dumps(a.key()),json.dumps(m,ensure_ascii=False),str(target) if digest else None,digest,time.time()))
   attempts.append(m)
   if m["eligible"]:chosen=(m,target,digest);break
  result={"status":"NO_APPROVED_AUDIO","path":None,"policy_version":VERSION,"utterance_id":utterance,"session_id":session,"attempts":len(attempts),"evaluations":attempts,"threshold":THRESHOLD,"elapsed_ms":(time.monotonic()-started)*1000}
  if chosen:
   m,target,digest=chosen;result.update(status="APPROVED",path=str(target),sha256=digest,expert=m["expert"],attempt_id=m["attempt_id"],text=m["text"],seed=m["action"][1],steps=m["action"][2],voice_id="celia-oficial-v1-shorts" if "quality" in m else "celia-oficial-v2")
   if "quality" in m:
    result.update(quality=m["quality"],similarity_ecapa=None,threshold=m["quality"]["threshold"])
   else:
    # Historical replay/test compatibility only; runtime executor always supplies quality.
    result.update(similarity_ecapa=min(m["score"],m["float_score"]),score_wav=m["score"],score_float=m["float_score"])
 except Exception as e:
  result={"status":"NO_APPROVED_AUDIO","path":None,"policy_version":VERSION,"utterance_id":utterance,"session_id":session,"attempts":len(attempts),"evaluations":attempts,"threshold":THRESHOLD,"error":type(e).__name__}
 with connect(directory) as db:db.execute("UPDATE utterances SET state='done',result=? WHERE id=?",(json.dumps(result,ensure_ascii=False),utterance))
 return result
