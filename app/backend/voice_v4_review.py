"""Local review staging service. Human rating UI and explicit session close.
No external network. Test mode isolated; production review disabled until browser acceptance.
"""
import json,os,sys,time,html,hashlib,uuid
from pathlib import Path
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import urlsplit
import contextual_voice_router as v
TEST="--test" in sys.argv
PORT=8885 if TEST else 8884
ORIGIN=f"http://127.0.0.1:{PORT}"
DIR=v.DATA/"fixture-review" if TEST else v.DATA
QUEST_DIR=DIR/"quests" if TEST else Path.home()/"Documents/EU.log/Pendencias"
def rows():
 with v.connect(DIR) as db:
  sessions=db.execute("SELECT id,closed FROM sessions ORDER BY created DESC").fetchall()
  a=db.execute("""SELECT a.id,u.session,u.text,a.metrics,a.path,a.sha,u.result,
  EXISTS(SELECT 1 FROM receipts WHERE utterance=u.id AND state='played'),
  r.note,r.fear,r.comment FROM attempts a JOIN utterances u ON a.utterance=u.id
  LEFT JOIN ratings r ON r.id=(SELECT MAX(id) FROM ratings WHERE attempt=a.id)
  WHERE a.path IS NOT NULL ORDER BY a.created""").fetchall()
 items=[]
 for aid,s,t,m,p,sha,r,played,n,f,c in a:
  m=json.loads(m);r=json.loads(r) if r else {};selected=r.get("attempt_id")==aid
  items.append(dict(id=aid,session=s,text=m.get("text",t),selected=selected,played=bool(played and selected),eligible=m["eligible"],note=n,fear=bool(f),comment=c or ""))
 return {"sessions":[dict(id=s,closed=bool(c)) for s,c in sessions],"items":items}
def quest(session):
 v.validate_id(session)
 with v.connect(DIR) as db:
  if not db.execute("SELECT 1 FROM sessions WHERE id=?",(session,)).fetchone():raise ValueError("unknown session")
  if db.execute("SELECT 1 FROM utterances WHERE session=? AND state='running'",(session,)).fetchone():raise ValueError("session still running")
 v.session_close(session,DIR)
 data=rows();sel=[r for r in data["items"] if r["session"]==session and r["played"]]
 n=sum(r["note"] is not None for r in sel)
 QUEST_DIR.mkdir(parents=True,exist_ok=True)
 key=hashlib.sha256(session.encode()).hexdigest()[:16];p=QUEST_DIR/("Voz-Celia-"+key+".md")
 status="Concluída" if sel and n==len(sel) else "Pendente" if sel else "Sem reprodução confirmada"
 txt=f"# Avaliar falas da Célia — sessão {session}\n\nEstado: {status}\n\nProgresso: {n}/{len(sel)} falas reproduzidas com nota.\n\n[Abrir curadoria de voz]({ORIGIN}/)\n\nTentativas não reproduzidas ficam separadas no laboratório.\n"
 tmp=p.with_name(p.name+"."+uuid.uuid4().hex+".tmp")
 with tmp.open("x",encoding="utf8") as f:f.write(txt);f.flush();os.fsync(f.fileno())
 os.replace(tmp,p);return {"session":session,"rated":n,"played":len(sel),"quest":str(p)}
PAGE=r"""<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Curadoria vocal V4</title><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{background:#111821;color:#e7edf5;font:15px system-ui;max-width:1150px;margin:auto;padding:20px}article{background:#202b38;border:1px solid #405366;border-radius:12px;padding:14px;margin:10px 0}audio{width:100%}button,select,input,textarea{font:inherit;background:#26384b;color:white;padding:8px;border:1px solid #61778d;border-radius:6px}textarea{width:90%}#status{position:sticky;top:0;background:#24364a;padding:12px}</style><main><h1>Curadoria vocal da Célia · V4</h1><p>Somente avaliações do responsável. Sessões encerradas, falas reproduzidas e laboratório separados. Sem nota automática.</p><div id="status">Carregando</div><p><button id="retry" disabled>Repetir gravação</button> <button id="export">Exportar backup</button> <button id="reload">Recarregar dados</button></p><div id="sessions"></div></main><script>
const $=s=>document.getElementById(s);let data=null,pending=new Map(),busy=false,failed=false,ready=false;
const status=()=>{$('status').textContent=failed?'ERRO: não atualize; repita a gravação ou exporte.':busy||pending.size?'Salvando...':'Salvo no disco';$('retry').disabled=busy||!pending.size;$('reload').disabled=busy||!!pending.size||!ready}
async function post(path,body){let r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(!r.ok)throw Error(await r.text());return r.json()}
function put(item){pending.set(item.id,{id:item.id,note:item.note,fear:item.fear,comment:item.comment});status();flush()}
async function flush(){if(busy||!ready)return;busy=true;failed=false;status();while(pending.size){const [k,v]=pending.entries().next().value;try{await post('/rating',v);if(pending.get(k)===v)pending.delete(k)}catch(e){failed=true;break}}busy=false;status()}
function render(){const root=$('sessions');root.replaceChildren();for(const s of data.sessions){let sec=document.createElement('section'),h=document.createElement('h2');h.textContent=s.id+' · '+(s.closed?'Encerrada':'Aberta');sec.append(h);if(!s.closed){let b=document.createElement('button');b.textContent='Encerrar sessão e criar quest';b.onclick=async()=>{if(pending.size||busy)return;try{await post('/close',{session:s.id});await load()}catch(e){$('status').textContent='Erro: '+e.message}};sec.append(b)}
for(const [name,items] of [['Falas reproduzidas',data.items.filter(x=>x.session===s.id&&x.played)],['Laboratório / sem confirmação de reprodução',data.items.filter(x=>x.session===s.id&&!x.played)]]){let sub=document.createElement('h3');sub.textContent=name+' · '+items.filter(x=>x.note!=null).length+'/'+items.length;sec.append(sub);for(const x of items){let a=document.createElement('article');a.dataset.id=x.id;let p=document.createElement('p');p.textContent=x.text;let audio=document.createElement('audio');audio.controls=true;audio.preload='none';audio.src='/audio/'+x.id;let sel=document.createElement('select');sel.add(new Option('Sem nota',''));for(let i=1;i<=5;i++)sel.add(new Option(i+'/5',i));sel.value=x.note||'';sel.onchange=()=>{if(sel.value){x.note=+sel.value;put(x)}};let fear=document.createElement('input');fear.type='checkbox';fear.checked=x.fear;fear.onchange=()=>{x.fear=fear.checked;if(x.note)put(x);else {$('status').textContent='Escolha também a nota para salvar o rótulo.'}};let label=document.createElement('label');label.append(fear,' Deu medo');let comment=document.createElement('textarea');comment.value=x.comment;comment.maxLength=2000;comment.oninput=()=>{x.comment=comment.value;if(x.note)put(x);else {$('status').textContent='Escolha uma nota para salvar o comentário.'}};a.append(p,audio,sel,label,comment);sec.append(a)}}root.append(sec)}}
async function load(){if(busy||pending.size)return;try{const r=await fetch('/data',{cache:'no-store'});if(!r.ok)throw Error(r.status);data=await r.json();ready=true;render();status()}catch(e){$('status').textContent='ERRO de leitura: '+e.message}}
$('retry').onclick=flush;$('reload').onclick=load;$('export').onclick=()=>{let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify({data,pending:[...pending.values()]},null,2)],{type:'application/json'}));a.download='celia-v4-backup.json';a.click()};window.addEventListener('beforeunload',e=>{if(busy||pending.size||failed){e.preventDefault();e.returnValue=''}});document.addEventListener('play',e=>{document.querySelectorAll('audio').forEach(a=>{if(a!==e.target)a.pause()})},true);load();
</script>"""
class H(BaseHTTPRequestHandler):
 def send(self,b,status=200,ct="application/json"):
  if not isinstance(b,bytes):b=json.dumps(b,ensure_ascii=False).encode()
  self.send_response(status);self.send_header("Content-Type",ct);self.send_header("Content-Length",str(len(b)));self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.end_headers();self.wfile.write(b)
 def valid(self):return self.headers.get("Host")==f"127.0.0.1:{PORT}"
 def do_GET(self):
  if not self.valid():return self.send({},403)
  p=urlsplit(self.path).path
  try:
   if p=="/":return self.send(PAGE.encode(),ct="text/html; charset=utf-8")
   if p=="/data":return self.send(rows())
   if p.startswith("/audio/"):
    aid=p[7:]
    with v.connect(DIR) as db:r=db.execute("SELECT path,sha FROM attempts WHERE id=?",(aid,)).fetchone()
    if r and r[0]:
     b=Path(r[0]).read_bytes()
     if hashlib.sha256(b).hexdigest()==r[1]:return self.send(b,ct="audio/wav")
   return self.send({},404)
  except Exception:return self.send({"error":"read failed"},500)
 def do_POST(self):
  if not self.valid() or self.headers.get("Origin")!=ORIGIN or self.headers.get("Content-Type","").split(";")[0]!="application/json":return self.send({},403)
  try:
   n=int(self.headers.get("Content-Length",0))
   if not 1<=n<=16000:raise ValueError("size")
   e=json.loads(self.rfile.read(n))
   if TEST and (DIR/"simulate-error").exists():raise OSError("fixture")
   if not TEST and not (DIR/"review-accepted.flag").exists():return self.send({"error":"review blocked until persistence acceptance"},403)
   if self.path=="/rating":
    v.save_rating(e["id"],e["note"],e["fear"],e["comment"],DIR)
    return self.send({"saved":True})
   if self.path=="/close":return self.send(quest(e["session"]))
   return self.send({},404)
  except (KeyError,ValueError,TypeError) as e:return self.send({"error":str(e)},400)
  except Exception:return self.send({"error":"disk write failed"},500)
if __name__=="__main__":ThreadingHTTPServer(("127.0.0.1",PORT),H).serve_forever()
