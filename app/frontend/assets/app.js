/* Central IA — frontend dependency-free. No automatic engine startup. */
"use strict";
const state={page:"inicio",engineType:"TTS",engines:[],telemetry:null,voices:[],fusions:[],datasets:[],benchmarks:[],training:null,selected:new Set(),fusionLimit:50,benchmarkLimit:12,token:null};
const $=(s,root=document)=>root.querySelector(s);
const $$=(s,root=document)=>Array.from(root.querySelectorAll(s));
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const bytes=n=>n>=1024*1024?(n/1048576).toFixed(1)+" MB":n>=1024?(n/1024).toFixed(1)+" KB":n+" B";
const toast=(msg,error=false)=>{const el=$("#toast");el.textContent=msg;el.style.borderColor=error?"var(--red)":"var(--border)";el.classList.add("show");clearTimeout(toast.t);toast.t=setTimeout(()=>el.classList.remove("show"),3900);};
async function request(url,options={}){
  const cfg={...options,headers:{"X-Central-UI":"1",...(options.headers||{})}};
  if(options.body && typeof options.body!=="string") {cfg.body=JSON.stringify(options.body);cfg.headers["Content-Type"]="application/json";}
  let response;
  try{response=await fetch(url,cfg);}catch(e){throw new Error("A Central não respondeu. Verifique o servidor.");}
  let data;
  try{data=await response.json();}catch(e){throw new Error("Resposta inválida do backend");}
  if(!response.ok)throw new Error(data.error||"Falha "+response.status);
  return data;
}
async function run(action,success){
  try{await action();if(success)toast(success);}
  catch(e){console.error(e);toast(e.message,true);}
}
function openSettings(){
  const dialog=$("#settingsDialog");
  if(!dialog.open){dialog.showModal();}
  loadEngines();
}
function navigate(page){
  if(page!=="configuracoes" && $("#settingsDialog").open)$("#settingsDialog").close();
  if(page==="configuracoes"){openSettings();return;}
  if(!$("#page-"+page))page="inicio";
  state.page=page;
  $$(".page").forEach(n=>n.classList.toggle("active",n.id==="page-"+page));
  $$("[data-nav]").forEach(n=>n.classList.toggle("active",n.dataset.nav===page));
  $("#pageTitle").textContent="Central IA";
  $(".overview-intro").hidden=page!=="inicio";
  $("#pageSubtitle").textContent=page==="inicio"?"Central de Inteligência Artificial":$("#page-"+page).dataset.title;
  history.replaceState(null,"","#"+page);
  window.scrollTo({top:0,behavior:"instant"});
  if(page==="referencias")loadVoices();
  if(page==="fusoes")loadFusions();
  if(page==="datasets")loadDatasets();
  if(page==="treinamento")loadTraining();
  if(page==="benchmarks"||page==="inicio")loadBenchmarks();
  if(page==="benchmarks")loadCeliaDatasetProgress();
  if(page==="documentacao")loadBackup();
  if(page==="configuracoes")loadEngines();
  if(page.startsWith("xtts-")){ studioStatus(); refreshXtts(); }
}
function setTheme(theme){
  document.documentElement.dataset.theme=theme;

  $("#themeToggle").textContent=theme==="dark"?"☀":"☾";
  $("#themeToggle").title=theme==="dark"?"Usar modo claro":"Usar modo escuro";
}
function meter(id,pct){$(id).style.width=Math.max(0,Math.min(100,pct||0))+"%";}
async function loadTelemetry(){
  try{
    const t=await request("/api/telemetry");
    state.telemetry=t;
    $("#serverStatus").textContent="Servidor local";
    $("#cpuMetric").textContent=t.cpu_percent===null?"—":t.cpu_percent.toFixed(0)+"%";meter("#cpuBar",t.cpu_percent);
    const r=t.ram||{};$("#ramMetric").textContent=r.used_mb==null?"—":(r.used_mb/1024).toFixed(1)+" / "+(r.total_mb/1024).toFixed(1)+" GB";meter("#ramBar",r.total_mb?100*r.used_mb/r.total_mb:0);
    const g=t.gpu||{};$("#gpuMetric").textContent=g.utilization==null?"—":g.utilization+"%";meter("#gpuBar",g.utilization);
    $("#vramMetric").textContent=g.total_mb?(g.used_mb/1024).toFixed(1)+" / "+(g.total_mb/1024).toFixed(1)+" GB":"—";meter("#vramBar",g.total_mb?100*g.used_mb/g.total_mb:0);
    const fingerprint=JSON.stringify([t.active,t.models_loaded]);
    if(state.modelFingerprint!==fingerprint){state.modelFingerprint=fingerprint;renderModels(t.active||[],t.models_loaded||0);}
  }catch(e){$("#serverStatus").textContent="Sem conexão";console.error(e);}
}
function engineName(e){
  return {"xtts":"XTTS","omni":"OmniVoice","gemma4-e2b":"Gemma 4 E2B"}[e.id]||e.name;
}
function renderModels(active,loaded){
  active=active.filter(e=>["xtts","omni"].includes(e.id));
  $("#modelsCount").textContent=active.length+" em uso";
  const list=$("#modelCarousel");
  const controls=["#modelPrev","#modelNext"];
  if(active.length===0){
    list.innerHTML='<div class="empty-model"><svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><use href="#i-cube"/></svg><b>Nenhum modelo carregado</b><small>Ative um motor nas configurações para começar.</small></div>';
    controls.forEach(s=>$(s).disabled=true);return;
  }
  list.innerHTML=active.map(e=>'<button class="model-card" data-open-engine="'+esc(e.id)+'"><span class="status-dot"></span><b>'+esc(engineName(e))+'</b><small>'+(e.id==='xtts'?'Fusão e biometria':'Geração de fala')+'</small></button>').join("");
  controls.forEach(s=>$(s).disabled=active.length<2);
}
async function loadEngines(){
  try{state.engines=await request("/api/engines");$("#registeredCount").textContent=state.engines.length;renderEngines();studioStatus();}
  catch(e){toast(e.message,true);}
}
function engineBadge(e){
  const phase=e.id==="omni"?e.health?.worker_state:null;
  const labels={STOPPED:"Desligado",LOADING:"Carregando modelo",WARMING:"Aquecendo voz",READY:"Pronto",BUSY:"Sintetizando",ERROR:"Erro no aquecimento"};
  const on=phase?["READY","BUSY"].includes(phase):e.state==="Ligado",conflict=phase==="ERROR"||e.state==="Conflito de porta";
  return '<div class="state-label"><span class="status-dot '+(on?"":conflict?"error":"off")+'"></span>'+esc(labels[phase]||e.state)+(e.owner==="externo"?" • serviço externo":"")+'</div>';
}
function renderEngines(){
  $$("[data-engine-type]").forEach(e=>e.classList.toggle("active",e.dataset.engineType===state.engineType));
  const items=state.engines.filter(e=>e.type===state.engineType);
  $("#engineList").innerHTML=items.map(e=>{
    const on=e.state==="Ligado",own=e.owner==="central",started=e.state==="Iniciando";
    const action=own?'<button class="btn danger" data-engine-action="stop" data-id="'+e.id+'">■ Desligar</button>':
      '<button class="btn primary" data-engine-action="start" data-id="'+e.id+'" '+(!e.configured||on||started?'disabled':'')+'>▶ Ligar</button>';
    return '<div class="engine-card"><div class="engine-icon">'+(e.type==="TTS"?"◖":e.type==="ASR"?"▣":"✧")+'</div>'+
      '<div class="engine-meta"><b>'+esc(engineName(e))+'</b><small>'+esc(({xtts:"Fusão e biometria de voz.",omni:"Geração de fala a partir de texto.","gemma4-e2b":"Modelo de linguagem externo."})[e.id]||e.note)+'</small>'+engineBadge(e)+
      '<small>Porta '+esc(e.port)+' • '+(e.configured?"Executável configurado":"Configuração pendente")+(e.loaded?" • Carregado":"")+'</small>'+
      (e.error?'<small style="color:var(--red)">'+esc(e.error)+'</small>':"")+'</div>'+
      '<div class="engine-actions">'+action+'<button class="btn secondary" data-engine-action="config" data-id="'+e.id+'">⚙ Configurar</button><button class="btn ghost" data-engine-action="logs" data-id="'+e.id+'">≡ Logs</button></div></div>';
  }).join("")||'<div class="empty">Nenhum motor nesta categoria.</div>';
}
async function engineAction(id,action){
  const e=state.engines.find(e=>e.id===id);
  if(!e)return;
  if(action==="config"){
    $("#dialogTitle").textContent=engineName(e);
    $("#configForm").dataset.engine=id;
    $("#configPort").value=e.port;
    $("#configExe").value=e.executable;
    $("#configCwd").value=e.cwd;
    $("#configModel").value=e.model||"";
    $("#configDialog").showModal();return;
  }
  if(action==="logs"){
    const response=await request("/api/engines/"+id+"/logs");
    $("#engineLog").textContent=response.log||"Ainda não há logs deste motor.";
    $("#logDialog").showModal();return;
  }
  if(action==="stop"&&!confirm("Desligar o processo "+engineName(e)+" iniciado pela Central?"))return;
  const result=await request("/api/engines/"+id+"/"+action,{method:"POST",body:{}});
  toast(engineName(e)+": "+result.state);
  await loadEngines();await loadTelemetry();
}
async function refreshXtts(){
  if(state.xttsChecking)return;
  state.xttsChecking=true;
  const managed = state.engines.find(engine => engine.id === "xtts");
  const port = managed?.port ?? 8000;
  const url = "http://127.0.0.1:" + port;
  try {
    const response = await fetch(url + "/health", {signal: AbortSignal.timeout(12000)});
    if (!response.ok) throw new Error("XTTS indisponível");
    const health = await response.json();
    if (!health.engine_loaded || !Number.isInteger(health.engine_count)) throw new Error("XTTS ainda não carregado");
    state.xttsProbePort = port;
  } catch {
    state.xttsProbePort = null;
  }
  state.xttsChecking = false;
  state.xttsChecked = true;
  studioStatus();
  if(!state.xttsProbePort && managed?.state==="Iniciando" && !state.xttsStarting) loadEngines();

}

function studioStatus(){
  if(!state.page.startsWith("xtts-"))return;
  const page=document.getElementById("page-"+state.page);
  const engine=state.engines.find(item=>item.id==="xtts");
  const ready=engine?.state==="Ligado" || state.xttsProbePort===(engine?.port ?? 8000);
  const gate=page.querySelector(".xtts-gate");
  page.querySelector(".xtts-controls").disabled=!ready;
  if(ready){
    xttsApi="http://127.0.0.1:"+(engine?.port ?? 8000);
    gate.textContent="XTTS ligado";
    if(!page.dataset.initialized){
      page.dataset.initialized="1";
      loadData();
      if(state.page==="xtts-config")updateEngineStatus();
    }
  }else{
    delete page.dataset.initialized;
    const waiting=state.xttsStarting || engine?.state==="Iniciando";
    const canStart=(engine || state.xttsChecked) && !waiting;
    if(canStart && gate.querySelector("button"))return;
    gate.textContent=waiting?"Iniciando XTTS…":canStart?"Esta função precisa do XTTS.":"Verificando o XTTS…";
    if(canStart){
      const start=document.createElement("button");
      start.className="btn primary";
      start.textContent="Ligar XTTS";
      start.onclick=()=>run(async()=>{
        state.xttsStarting=true;studioStatus();
        try {
          const updated = await request("/api/engines/xtts/start",{method:"POST",body:{}});
          state.engines = [...state.engines.filter(item=>item.id!=="xtts"), updated];
        } finally {
          state.xttsStarting=false;
          studioStatus();
          refreshXtts();
        }
      });
      gate.append(" ",start);
    }
  }
}
async function loadVoices(){
  try{
    state.voices=await request("/api/voices");$("#referencesCount").textContent=state.voices.length;renderVoices();
  }catch(e){toast(e.message,true);}
}
function renderVoices(){
  const query=$("#voiceSearch").value.toLowerCase().trim(),filter=$("#voiceFilter").value;
  const filtered=state.voices.filter(v=>(v.name+" "+v.source+" "+(v.profiles||[]).join(" ")).toLowerCase().includes(query)&&(filter==="all"||(filter==="favorite"?v.favorite:!v.favorite)));
  $("#voiceTotal").textContent=filtered.length+" referência"+(filtered.length===1?"":"s");
  const limit=150;
  const wave='<span class="voice-wave" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></span>';
  $("#voiceList").innerHTML=filtered.slice(0,limit).map(v=>{
    const i=state.voices.indexOf(v),fav=v.favorite;
    return '<article class="voice-tile" title="'+esc(v.name)+'">'+
      '<div class="voice-tile-art"><span class="voice-type">VOZ</span>'+
      (fav?'<span class="voice-star active" aria-label="Favorito">★</span>':'<button type="button" class="voice-star" data-voice-fav="'+i+'" title="Favoritar" aria-label="Adicionar '+esc(v.name)+' para favoritos">☆</button>')+
      '<span class="voice-art-ring"></span>'+wave+'</div>'+
      '<div class="voice-tile-meta"><b>'+esc(v.name)+'</b><small>'+esc(v.profiles?.join(' · ').replace('Célia · Série Oficial V2','Célia Oficial V2')||'Referência vocal')+' <span class="voice-sep">•</span> '+bytes(v.size)+'</small></div>'+
      '<button type="button" class="voice-play-btn" data-voice-play="'+i+'" aria-label="Ouvir '+esc(v.name)+'"><span aria-hidden="true">▶</span> Ouvir referência</button>'+
      '</article>';
  }).join("")+
  (filtered.length>limit?'<div class="voice-grid-foot">Exibindo '+limit+' de '+filtered.length+'. Refine a busca para encontrar outras referências.</div>':"")||
  '<div class="voice-grid-foot">Nenhuma referência encontrada.</div>';
}
function updateFusionPlayback(){
  const audio=$("#voicePreview");
  $$("[data-fusion-play]").forEach(button=>{
    const fusion=state.fusions[Number(button.dataset.fusionPlay)];
    const active=audio?.dataset.path===fusion.path && !audio.paused && !audio.ended;
    button.setAttribute("aria-pressed",String(active));
    button.querySelector(".fusion-play-label").textContent=active?"Tocando":"";
    button.querySelector(".icon-box").textContent=active?"Ⅱ":"▶";
  });
}
function playReference(path){
  let audio=$("#voicePreview");
  if(!audio){
    audio=document.createElement("audio");
    audio.id="voicePreview";
    audio.controls=true;
    audio.setAttribute("aria-label","Prévia de voz");
    for(const event of ["play","playing","pause","ended","error"]){
      audio.addEventListener(event,updateFusionPlayback);
    }
    document.body.appendChild(audio);
  }
  if(audio.dataset.path===path && !audio.paused && !audio.ended){
    audio.pause();
    return;
  }
  if(audio.dataset.path!==path || audio.error){
    audio.dataset.path=path;
    audio.src="/api/audio?path="+encodeURIComponent(path);
  }
  audio.play().catch(error=>{
    if(error.name!=="AbortError")toast("Não foi possível reproduzir: "+error.message,true);
  });
}
function fusionCounts(items){
  const embeddings=items.filter(item=>item.kind==="pkl").length;
  const audio=items.length-embeddings;
  return [audio?audio+(audio===1?" amostra":" amostras"):"",
    embeddings?embeddings+(embeddings===1?" embedding":" embeddings"):""].filter(Boolean).join(" · ")||"0 resultados";
}
function fusionFiltered(){
  const q=$("#fusionSearch").value.toLowerCase().trim();
  const type=$("#fusionType").value;
  return state.fusions.filter(f=>(f.name+" "+f.batch).toLowerCase().includes(q)&&(type==="all"||(type==="pkl"?f.kind==="pkl":f.kind!=="pkl")));
}
function renderFusions(){
  const list=fusionFiltered(),group={};
  for(const f of list)(group[f.batch]??=[]).push(f);
  $("#fusionTotal").textContent=fusionCounts(list);
  const selected=Array.from(state.selected);
  $("#removeSelected").disabled=!selected.length;
  $("#removeSelected").textContent=selected.length?"Arquivar selecionadas ("+selected.length+")":"Arquivar selecionadas";
  $("#fusionBatches").innerHTML=Object.entries(group).map(([batch,items])=>{
    const displayed=items.slice(0,state.fusionLimit);
    return '<div class="batch"><div class="batch-header"><input type="checkbox" class="checkbox" data-select-batch="'+esc(batch)+'" aria-label="Selecionar itens visíveis do lote '+esc(batch)+'" '+(displayed.every(v=>state.selected.has(v.path))?"checked":"")+'>'+
      '<b>'+esc(batch==='Voice Forge'?'Amostras de fusão':batch)+'</b><small>'+fusionCounts(items)+'</small><button class="mini-btn" data-archive-batch="'+esc(batch)+'">Arquivar correspondências</button></div><div class="batch-list">'+displayed.map(f=>{
      const i=state.fusions.indexOf(f);
      const main='<div class="main"><b>'+esc(f.name)+'</b><small>'+esc(f.kind.toUpperCase())+' · '+bytes(f.size)+'</small></div>';
      const preview=f.kind==="pkl"
        ? '<span class="icon-box" aria-hidden="true">⬡</span>'+main
        : '<button type="button" class="fusion-preview" data-fusion-play="'+i+'" aria-label="Reproduzir ou pausar '+esc(f.name)+'" aria-pressed="false">'+
          '<span class="icon-box" aria-hidden="true">▶</span>'+main+'<span class="fusion-play-label" aria-hidden="true"></span></button>';
      return '<div class="list-row fusion-row"><input type="checkbox" class="checkbox" aria-label="Selecionar '+esc(f.name)+'" data-fusion-select="'+i+'" '+(state.selected.has(f.path)?"checked":"")+'>'+
        preview+'<div class="row-actions">'+(f.kind==="wav"?'<button class="mini-btn" data-fusion-approve="'+i+'">Copiar p/ referências</button>':'')+'</div></div>';
    }).join("")+(items.length>displayed.length?'<div class="empty">Exibindo '+displayed.length+' de '+items.length+'. <button class="mini-btn" data-more-fusions>Mostrar mais</button></div>':"")+'</div></div>';
  }).join("")||'<div class="empty">Nenhuma fusão encontrada.</div>';
  updateFusionPlayback();
}
async function loadFusions(){
  try{state.fusions=await request("/api/fusions");$("#fusionCount").textContent=state.fusions.filter(f=>f.kind!=="pkl").length;renderFusions();}
  catch(e){$("#fusionBatches").textContent="Não foi possível carregar as fusões. "+e.message;}
}
async function archiveFusions(paths){
  if(!paths.length)return;
  const total=paths.reduce((s,p)=>s+(state.fusions.find(f=>f.path===p)?.size||0),0);
  if(!confirm("Arquivar "+paths.length+" fusão(ões) ("+bytes(total)+") em quarentena reversível? \nO XTTS deve estar desligado."))return;
  const res=await request("/api/fusions/remove",{method:"POST",body:{paths,confirm:"APAGAR"}});
  state.selected.clear();toast(res.moved+" arquivos arquivados com manifesto.");await loadFusions();
}
async function loadDatasets(){
  try{state.datasets=await request("/api/datasets");renderDatasets();updateTrainingSelect();}
  catch(e){toast(e.message,true);}
}
function updateTrainingSelect(){
  $("#trainingDataset").innerHTML='<option value="">Selecione um lote...</option>'+state.datasets.map(d=>'<option value="'+esc(d.id)+'">'+esc(d.id)+' ('+d.files+' arquivos)</option>').join("");
}
function renderDatasets(){
  $("#datasetsList").innerHTML=state.datasets.map(d=>'<div class="list-row"><span class="icon-box">▤</span><div class="main"><b>'+esc(d.subject)+' / '+esc(d.batch)+'</b><small>'+esc(d.purpose||"Sem descrição")+' • '+d.files+' áudio(s)</small></div><div class="row-actions"><button class="mini-btn" data-dataset-import="'+esc(d.id)+'">Copiar referência para lote</button></div></div>').join("")||'<div class="empty">Nenhum dataset. Crie um lote por IA ou pessoa.</div>';
}
async function importToDataset(id){
  if(!state.voices.length)await loadVoices();
  const list=state.voices.slice(0,60);
  const name=prompt("Informe o nome exato de uma referência disponível:\n"+list.slice(0,12).map(v=>"• "+v.name).join("\n")+"\n(Use a busca em Referências para localizar outras)");
  if(!name)return;
  const found=state.voices.find(v=>v.name.toLowerCase()===name.trim().toLowerCase());
  if(!found){toast("Referência não encontrada no catálogo. Copie o nome exatamente.",true);return;}
  const result=await request("/api/datasets/import",{method:"POST",body:{id,source:found.path}});
  toast("Arquivo copiado e verificado: "+result.path.split(/[\\/]/).pop());
  await loadDatasets();
}
async function loadTraining(){
  try{
    state.training=await request("/api/training");
    const t=state.training.status;$("#trainStatusBadge").textContent=t.ready?"Ambiente detectado":"Requisitos de treino incompletos";
    $("#trainRequirements").innerHTML=[["Código de treino",t.omni_training_source],["Documentação de treinamento",t.training_docs],["Ambiente Python de treino",!!t.python_environment]].map(([label,v])=>
      '<div class="training-requirement"><span>'+esc(label)+'</span><strong class="'+(v?"":"no")+'">'+(v?"Disponível":"Pendente")+'</strong></div>').join("");
    $("#trainingJobs").innerHTML=state.training.jobs.map(j=>'<div class="list-row"><span class="icon-box">◇</span><div class="main"><b>Job '+esc(j.id)+'</b><small>'+esc(j.dataset)+' • '+esc(j.status)+'</small></div></div>').join("")||'<div class="empty">Nenhum treinamento preparado.</div>';
    await loadDatasets();
  }catch(e){toast(e.message,true);}
}
function benchmarkTimestamp(b){
  const stamp=Number(b.modified_at)||0;
  if(stamp>0)return stamp;
  const d=/^(\d{2})\/(\d{2})\/(\d{4})$/.exec(String(b.date||""));
  return d?Date.UTC(Number(d[3]),Number(d[2])-1,Number(d[1]))/1000:0;
}
const CELIA_LAB_URL="/assets/benchmarks/celia-voice-lab/index.html";
async function loadBenchmarks(){
  try{
    const raw=await request("/api/benchmarks");
    const previews=await request("/assets/benchmarks/gallery-manifest.json").catch(()=>({reports:{}}));
    const top=Math.max(0,...raw.map(benchmarkTimestamp));
    const celiaLab={
      name:"Célia Voice Lab · Benchmark unificado",
      category:"TTS",date:"22/11/2026",modified_at:top+1,
      size:0,path:"virtual:/celia-voice-lab",
      url:CELIA_LAB_URL
    };
    const biometria={
      name:"Similaridade Vocal — XTTS vs 6 Encoders",
      category:"TTS",date:"22/11/2026",modified_at:top+2,
      size:0,path:"virtual:/similaridade-vocal-encoders",
      url:"/api/benchmarks/local/similaridade-vocal-encoders/index.html"
    };
    state.benchmarks=[{name:"Replicando Fusão OmniVoice",category:"TTS",date:"22/11/2026",modified_at:top+3,size:0,path:"virtual:/replicando-fusao-omnivoice",url:"/assets/benchmarks/replicando-fusao-omnivoice/index.html"},biometria,celiaLab,...raw.filter(b=>
      !b.url?.includes("/celia-90k/index.html")&&!b.url?.includes("/celia-classic/index.html")&&!b.url?.includes("/celia-voice-lab/"))]
      .map(b=>({...b,preview:(previews.reports||{})[b.path]?.preview||null}));
    renderBenchmarks();
    const latest=state.benchmarks[0],button=$("#openLatestBenchmark");
    if(button){
      button.textContent=latest?latest.name+" · "+latest.date+" — Abrir":"Nenhum benchmark disponível";
      button.disabled=!latest;
    }
  }
  catch(e){toast(e.message,true);}
}
async function loadCeliaDatasetProgress(){
  try{
    const p=await request("/api/celia-dataset-progress");
    if(!p.available){$("#celiaDatasetStatus").textContent=p.message||"Estado indisponível";return;}
    $("#celiaDatasetSelected").textContent=Number(p.selected).toLocaleString("pt-BR");
    $("#celiaDatasetTarget").textContent=Number(p.target).toLocaleString("pt-BR");
    $("#celiaDatasetAttempted").textContent=Number(p.attempted).toLocaleString("pt-BR");
    $("#celiaDatasetQualified").textContent=Number(p.qualified_total).toLocaleString("pt-BR");
    const percent=p.target?Math.min(100,100*p.selected/p.target):0;
    $("#celiaDatasetProgressBar").style.width=percent+"%";
    $("#celiaDatasetProgressBar").setAttribute("aria-valuenow",String(Math.round(percent)));
    $("#celiaDatasetStatus").textContent=p.status==="generating"?"Gerando":"Status: "+p.status;
    $("#celiaDatasetDetail").textContent=p.detail||"Sem item atual informado";
    const updated=p.updated_at?new Date(p.updated_at):null;
    $("#celiaDatasetUpdated").textContent=updated&&!Number.isNaN(updated.valueOf())?"Atualizado às "+updated.toLocaleTimeString("pt-BR"):"Horário indisponível";
    const classes=Object.entries(p.by_class||{});
    $("#celiaDatasetClasses").innerHTML=classes.map(([name,counts])=>'<div class="panel"><b>'+esc(name)+'</b><p>'+Object.values(counts).reduce((sum,value)=>sum+Number(value||0),0)+' selecionado(s)</p></div>').join("");
  }catch(e){$("#celiaDatasetStatus").textContent="Sem atualização";console.error(e);}
}
function renderBenchmarks(){
  const q=$("#benchmarkSearch").value.toLowerCase().trim(),f=$("#benchmarkFilter").value;
  const items=state.benchmarks.filter(b=>b.name.toLowerCase().includes(q)&&(f==="all"||b.category===f))
    .sort((a,b)=>benchmarkTimestamp(b)-benchmarkTimestamp(a)||a.name.localeCompare(b.name));
  $("#benchmarkTotal").textContent=items.length+" relatório(s)";
  const shown=items.slice(0,state.benchmarkLimit);
  $("#benchmarkGrid").innerHTML=shown.map((b,i)=>{
    const url=b.url||("/api/benchmarks/view?path="+encodeURIComponent(b.path));
    const label=b.category==="TTS"?"Áudio e voz":b.category==="ASR"?"Transcrição":"Modelos e análise";
    const subtitle=b.name.toLowerCase().includes("celia")||b.name.toLowerCase().includes("célia")?"Experimento da Célia":label;
    return '<a class="benchmark-card benchmark-visual-card" href="'+esc(url)+'" data-benchmark-name="'+esc(b.name)+'" aria-label="Abrir relatório '+esc(b.name)+'">'+
      '<div class="benchmark-preview" aria-hidden="true">'+
        (b.preview?'<img class="benchmark-preview-img" src="'+esc(b.preview)+'" loading="lazy" alt="">':
          '<div class="benchmark-preview-fallback"><span>'+esc(b.category)+'</span><strong>'+esc(b.name)+'</strong><small>Relatório · '+esc(b.date)+'</small></div>')+
        '<span class="benchmark-preview-shine"></span>'+
      '</div>'+
      '<div class="benchmark-visual-details"><div class="benchmark-visual-meta"><span class="benchmark-category">'+esc(b.category)+'</span>'+
        (i===0&&!q&&f==="all"?'<span class="benchmark-newest">Mais recente</span>':'')+
        '<span class="benchmark-date">'+esc(b.date)+'</span></div>'+
        '<b class="benchmark-visual-title">'+esc(b.name)+'</b>'+
        '<p class="benchmark-visual-subtitle">'+esc(subtitle)+'</p>'+
        '<span class="benchmark-visual-bottom"><small>'+bytes(b.size)+' · Prévia real do relatório</small><strong>Explorar relatório →</strong></span>'+
      '</div></a>';
  }).join("")+
    (items.length>shown.length?'<button class="btn secondary benchmark-more" id="moreBenchmarks">Mostrar mais '+Math.min(12,items.length-shown.length)+' relatórios</button>':"")+
    (!items.length?'<p class="benchmark-gallery-empty">Nenhum relatório encontrado para esses filtros.</p>':"");
}
async function loadBackup(){
  try{
    const b=await request("/api/backup");
    if(!b){$("#backupBadge").textContent="Pendente";$("#backupInfo").textContent="Backup ainda não encontrado.";return;}
    $("#backupBadge").textContent=b.errors===0?"Cópias verificadas":"Com pendências";
    $("#backupInfo").innerHTML='<b>'+b.verified_files+' / '+b.source_files+' arquivos verificados</b> • '+bytes(b.bytes)+'<br>'+
      '<p>Arquivos incluídos na cópia de segurança anterior à migração.</p>';
  }catch(e){toast(e.message,true);}
}
function wire(){
  $(".brand").addEventListener("click",event=>{event.preventDefault();navigate("inicio");});
  // O painel de configurações é modal: a página por trás permanece intacta.
  const settings=$("#settingsDialog");
  const settingsContent=$("#page-configuracoes");
  $("#settingsBody").appendChild(settingsContent);
  settingsContent.classList.add("active");
  $("#settingsClose").addEventListener("click",()=>settings.close());
  $("#settingsDone").addEventListener("click",()=>settings.close());
  settings.addEventListener("click",event=>{if(event.target===settings)settings.close();});
  $$("[data-nav]").forEach(b=>b.addEventListener("click",()=>navigate(b.dataset.nav)));
  if(!window.celiaDatasetPoll){window.celiaDatasetPoll=setInterval(()=>{if(state.page==="benchmarks")loadCeliaDatasetProgress();},5000);}
  $$("[data-goto]").forEach(b=>b.addEventListener("click",()=>navigate(b.dataset.goto)));
  $("#settingsShortcut").addEventListener("click",()=>navigate("configuracoes"));
  $("#themeToggle").addEventListener("click",()=>{
    const theme=document.documentElement.dataset.theme==="dark"?"light":"dark";
    setTheme(theme);
    localStorage.setItem("central-ia-appearance",theme);
  });
  $("#refresh").addEventListener("click",async()=>{await Promise.all([loadTelemetry(),loadEngines()]);toast("Dados atualizados");});
  $("#modelPrev").addEventListener("click",()=>$("#modelCarousel").scrollBy({left:-230,behavior:"smooth"}));
  $("#modelNext").addEventListener("click",()=>$("#modelCarousel").scrollBy({left:230,behavior:"smooth"}));
  $("#modelCarousel").addEventListener("click",e=>{const b=e.target.closest("[data-open-engine]");if(b)navigate(b.dataset.openEngine==="xtts"?"xtts":"estudio");});
  $$("[data-engine-type]").forEach(b=>b.addEventListener("click",()=>{state.engineType=b.dataset.engineType;renderEngines();}));
  $("#engineList").addEventListener("click",e=>{const b=e.target.closest("[data-engine-action]");if(b)run(()=>engineAction(b.dataset.id,b.dataset.engineAction));});
  $("#configForm").addEventListener("submit",e=>{
    if(e.submitter?.value==="cancel")return;
    e.preventDefault();
    const id=e.currentTarget.dataset.engine;
    run(async()=>{
      const updates={port:$("#configPort").value,executable:$("#configExe").value.trim(),cwd:$("#configCwd").value.trim(),model:$("#configModel").value.trim()};
      await request("/api/engines/"+id+"/config",{method:"POST",body:updates});
      $("#configDialog").close();toast("Configurações salvas. Motor ainda desligado.");await loadEngines();
    });
  });
  $("#speechForm").addEventListener("submit",async event=>{
    event.preventDefault();
    const submit=event.currentTarget.querySelector("button");
    const [channel,language]=$("#speechProfile").value.split("/");
    submit.disabled=true;
    $("#speechStatus").textContent="Gerando fala no OmniVoice…";
    $("#speechResult").classList.add("hidden");
    $("#speechAttemptLog").classList.add("hidden");
    $("#speechAudio").removeAttribute("src");
    try{
      const result=await request("/api/speech",{method:"POST",body:{channel,language,text:$("#speechText").value,speed:$("#omniSpeed").valueAsNumber||null,emotion:null}});
      const audits=(result.evaluations||[]).map(item=>`Tentativa ${item.attempt}: ${item.role} · seed ${item.seed} · ECAPA ${typeof item.similarity==="number"?item.similarity.toFixed(4):"não medido"} · ${item.approved?"APROVADO":"REPROVADO"}`).join("\n");
      $("#speechAttemptLog").textContent=audits||"Nenhuma tentativa registrada";
      $("#speechAttemptLog").classList.remove("hidden");
      if(result.status!=="APPROVED"||!result.url){throw new Error(result.detail||"Não consegui gerar um áudio com similaridade aprovada após quatro tentativas.");}
      $("#speechAudio").src=result.url;
      $("#speechDownload").href=result.url;
      $("#speechResult").classList.remove("hidden");
      $("#speechStatus").textContent=result.duration.toFixed(1)+" s · ECAPA "+Number(result.similarity_ecapa).toFixed(4)+" ≥ "+Number(result.threshold).toFixed(2)+" · Seed "+result.seed+" · "+result.attempts+" tentativa(s) · 10 steps";
    }catch(error){$("#speechStatus").textContent=error.message;}
    finally{submit.disabled=false;}
  });
  $("#yt-similarity").addEventListener("input",event=>$("#yt-sim-val").textContent=(event.target.value/100).toFixed(2));
  $("#voiceSearch").addEventListener("input",renderVoices);$("#voiceFilter").addEventListener("change",renderVoices);
  $("#voiceList").addEventListener("click",e=>{
    const play=e.target.closest("[data-voice-play]"),fav=e.target.closest("[data-voice-fav]");
    if(play){
      const voice=state.voices[Number(play.dataset.voicePlay)];if(!voice)return;
      playReference(voice.path);
    }
    if(fav){const voice=state.voices[Number(fav.dataset.voiceFav)];run(async()=>{await request("/api/voices/favorite",{method:"POST",body:{path:voice.path}});toast("Adicionada aos Favoritos");await loadVoices();});}
  });
  $("#fusionType").addEventListener("change",()=>{state.fusionLimit=50;state.selected.clear();renderFusions();});
  $("#fusionSearch").addEventListener("input",()=>{state.fusionLimit=50;state.selected.clear();renderFusions();});
  $("#fusionBatches").addEventListener("change",e=>{
    const item=e.target.closest("[data-fusion-select]"),batch=e.target.closest("[data-select-batch]");
    if(item){const f=state.fusions[Number(item.dataset.fusionSelect)];if(f){if(item.checked)state.selected.add(f.path);else state.selected.delete(f.path);}}
    if(batch){fusionFiltered().filter(f=>f.batch===batch.dataset.selectBatch).slice(0,state.fusionLimit).forEach(f=>batch.checked?state.selected.add(f.path):state.selected.delete(f.path));}
    renderFusions();
  });
  $("#fusionBatches").addEventListener("click",e=>{
    const play=e.target.closest("[data-fusion-play]");
    if(play){playReference(state.fusions[Number(play.dataset.fusionPlay)].path);return;}
    const b=e.target.closest("[data-archive-batch]"),a=e.target.closest("[data-fusion-approve]"),m=e.target.closest("[data-more-fusions]");
    if(b){run(()=>archiveFusions(fusionFiltered().filter(f=>f.batch===b.dataset.archiveBatch).map(f=>f.path)));return;}
    if(a){const f=state.fusions[Number(a.dataset.fusionApprove)];run(async()=>{await request("/api/fusions/approve",{method:"POST",body:{path:f.path,favorite:false}});toast("Fusão copiada para referências");await loadVoices();});}
    if(m){state.fusionLimit+=100;renderFusions();}
  });
  $("#removeSelected").addEventListener("click",()=>run(()=>archiveFusions(Array.from(state.selected))));
  $("#datasetForm").addEventListener("submit",e=>{
    e.preventDefault();const form=new FormData(e.currentTarget);
    run(async()=>{await request("/api/datasets",{method:"POST",body:Object.fromEntries(form.entries())});e.target.reset();toast("Dataset criado");await loadDatasets();});
  });
  $("#datasetsList").addEventListener("click",e=>{const b=e.target.closest("[data-dataset-import]");if(b)run(()=>importToDataset(b.dataset.datasetImport));});
  $("#trainingForm").addEventListener("submit",e=>{
    e.preventDefault();run(async()=>{const d=$("#trainingDataset").value;if(!d)throw new Error("Selecione um dataset");await request("/api/training/prepare",{method:"POST",body:{engine:$("#trainingEngine").value,dataset:d}});toast("Job preparado. Treinamento NÃO iniciado.");await loadTraining();});
  });
  // Todo relatório abre em uma NOVA ABA (sem iframe). O cache é evitado só para o relatório da Célia.
  function openBenchmark(url,title){
    const target=url.includes("/celia-voice-lab/")?url.split("?")[0]+"?v="+Date.now():url;
    const win=window.open(target,"_blank","noopener");
    if(!win)toast("O navegador bloqueou a nova aba. Permita pop-ups para 127.0.0.1:8877.",true);
  }
  $("#benchmarkGrid").addEventListener("click",e=>{
    const link=e.target.closest("a.benchmark-card");
    if(!link)return;
    e.preventDefault();
    openBenchmark(link.href,link.dataset.benchmarkName);
  });
  $("#openLatestBenchmark").addEventListener("click",()=>{
    navigate("benchmarks");
    const first=$("#benchmarkGrid a.benchmark-card");
    if(first)first.click();
    else loadBenchmarks().then(()=>$("#benchmarkGrid a.benchmark-card")?.click());
  });
  $("#closeBenchmark").addEventListener("click",()=>{
    $("#benchmarkFrame").removeAttribute("src");
    $("#benchmarkViewer").hidden=true;
    $("#benchmarkGallery").hidden=false;
    $("#benchmarkGallery").scrollIntoView({behavior:"smooth",block:"start"});
  });
  $("#benchmarkSearch").addEventListener("input",()=>{state.benchmarkLimit=12;renderBenchmarks();});
  $("#benchmarkFilter").addEventListener("change",()=>{state.benchmarkLimit=12;renderBenchmarks();});
  $("#benchmarkGrid").addEventListener("click",e=>{if(e.target.closest("#moreBenchmarks")){state.benchmarkLimit+=12;renderBenchmarks();}});
  $$("[data-copy]").forEach(b=>b.addEventListener("click",()=>{const txt=$(b.dataset.copy).textContent;navigator.clipboard.writeText(txt).then(()=>toast("Copiado")).catch(()=>toast("Não foi possível copiar",true));}));
  $("#revealToken").addEventListener("click",()=>run(async()=>{const data=await request("/api/access");state.token=data.token;$("#agentToken").textContent=state.token;$("#agentToken").classList.remove("hidden");$("#copyToken").classList.remove("hidden");toast("Token exibido localmente. Não compartilhe.");}));
  $("#copyToken").addEventListener("click",()=>{navigator.clipboard.writeText(state.token||"").then(()=>toast("Token copiado"));});
}
async function init(){
  const stored=localStorage.getItem("central-ia-appearance");
  setTheme(stored==="dark"?"dark":"light");
  wire();
  navigate(location.hash.replace("#","")||"inicio");
  await Promise.all([loadTelemetry(),loadEngines()]);
  const benchmarkLink=new URLSearchParams(location.search).get("benchmark");
  if(["celia-90k","celia-classic","celia-voice-lab"].includes(benchmarkLink)){
    // Links antigos (?benchmark=celia-90k|celia-classic) levam ao relatório único.
    location.replace(CELIA_LAB_URL+"?v="+Date.now());
    return;
  }
  if(state.page==="estudio" && new URLSearchParams(location.search).get("xtts")==="1"){
    navigate("xtts");
  }
  // Carregar acervos grandes apenas quando a página correspondente for aberta.
  // As contagens da visão geral são carregadas em segundo plano, depois da primeira pintura.
  if(state.page==="inicio")setTimeout(async()=>{
    const results=await Promise.allSettled([request("/api/voices"),request("/api/fusions")]);
    if(results[0].status==="fulfilled"){$("#referencesCount").textContent=results[0].value.length;}
    if(results[1].status==="fulfilled"){$("#fusionCount").textContent=results[1].value.filter(f=>f.kind!=="pkl").length;}
  },200);
  setInterval(()=>{
    loadTelemetry();
    if(state.page.startsWith("xtts-")) refreshXtts();
    if($("#settingsDialog").open) loadEngines();
  },6000);
  if(!window.matchMedia("(prefers-reduced-motion: reduce)").matches){
    setInterval(()=>{const a=state.telemetry?.active||[],car=$("#modelCarousel");if(a.length>1&&!car.matches(":hover")&&document.visibilityState==="visible"){const max=car.scrollWidth-car.clientWidth;car.scrollTo({left:car.scrollLeft>=max-8?0:car.scrollLeft+210,behavior:"smooth"});}},6500);
  }
}
document.addEventListener("DOMContentLoaded",init);
