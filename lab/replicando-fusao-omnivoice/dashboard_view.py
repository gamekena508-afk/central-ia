"""Interface principal do benchmark: escolha uma frase, ouça todas as proporções."""
TEMPLATE = r"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Replicando Fusão OmniVoice | Comparador de frases</title>
<style>
:root{color-scheme:dark;font-family:Inter,"Segoe UI",system-ui,sans-serif;background:#0c1220;color:#ecf4ff}
*{box-sizing:border-box}
body{max-width:1250px;margin:auto;padding:26px 18px 70px}
header{margin-bottom:22px}
h1{font-size:clamp(1.7rem,3vw,2.35rem);letter-spacing:-.035em;margin:5px 0}
h2{font-size:1.18rem;margin:0 0 12px}
p{color:#b5c5d9;line-height:1.55}
.eyebrow{font-size:.78rem;color:#96bdff;letter-spacing:.1em;font-weight:800;text-transform:uppercase}
.panel{background:#171f30;border:1px solid #303e58;border-radius:16px;padding:20px;margin:15px 0}
.tabs{display:flex;flex-wrap:wrap;gap:10px}
.methods{display:grid;grid-template-columns:repeat(4,minmax(135px,1fr));gap:10px;margin:10px 0}
.method{border:1px solid #526787;background:#26344d;color:#ecf4ff;padding:13px 11px;border-radius:10px;cursor:pointer;font:inherit;font-weight:720}
.method[aria-pressed=true]{background:#2b527c;border-color:#9ed0ff;box-shadow:0 0 0 1px #9ed0ff inset}
.method-description{min-height:22px;color:#abc2dc;font-size:.86rem;margin:9px 0 0}
.tab{padding:11px 17px;border:1px solid #4e6080;background:#26334b;color:#e9f4ff;font:inherit;border-radius:10px;cursor:pointer;font-weight:700}
.tab[aria-pressed=true]{border-color:#95caff;background:#2a4c73}
label{font-weight:700;color:#cbd9e8;display:block;margin-bottom:8px}
select{width:100%;background:#26344f;color:#f5f8ff;border:1px solid #6582ad;border-radius:12px;padding:14px 12px;font:inherit;font-size:1rem}
.excerpt{font-size:1.04rem;color:#f3f5fc;padding:12px 15px;background:#202e46;border-radius:10px;margin:14px 0}
.sources{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.source{background:#202d43;border-radius:13px;padding:16px;border:1px solid #3c5575}
.source strong{display:block;margin:4px 0 8px}
.small{font-size:.81rem;color:#aebdd3}
.audio{display:block;width:100%;min-height:54px;margin:8px 0}
a{color:#95caff;text-underline-offset:3px}
.section-heading{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}
.count{font-size:.85rem;color:#93b5d6}
.tablewrap{overflow-x:auto}
.variants{display:grid;grid-template-columns:1fr;gap:16px}
.variant{background:#202e44;border:1px solid #3d5472;border-radius:14px;padding:16px;min-width:0}
.variant-top{display:flex;align-items:center;justify-content:space-between;gap:9px;flex-wrap:wrap}
.variant h3{margin:0;font-size:1.04rem}
.variant p{margin:7px 0;color:#b5c5d9}
.variant audio{width:100%;margin:10px 0 6px}
.triple{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-top:12px}
.triple-item{min-width:0;background:#19263b;border:1px solid #354968;border-radius:12px;padding:13px}
.triple-item.center{background:#1d3742;border-color:#79c5c6}
.triple-item strong{display:block;font-size:.9rem;margin:6px 0;color:#ecf3ff}
.triple-item .small{display:block;min-height:16px}
.triple-item audio{min-height:52px}
.triple-item a{font-size:.8rem}
.triple-item .kicker{font-size:.7rem;letter-spacing:.06em;color:#a8c2e2;font-weight:800;text-transform:uppercase}
.variant-stats{display:flex;gap:12px;flex-wrap:wrap;font-size:.78rem;color:#baccdf}
table{border-collapse:collapse;width:100%;min-width:760px}
th,td{border-bottom:1px solid #303e57;padding:13px 10px;text-align:left;vertical-align:middle;font-size:.88rem}
th{color:#a6c4e9;font-size:.78rem;text-transform:uppercase;letter-spacing:.045em}
td:first-child{font-weight:720;min-width:140px}
td:nth-child(2){min-width:162px}
td:nth-child(3){min-width:250px;width:35%}
td audio{margin:0;min-width:200px}
tr:hover td{background:#202b40}
.tag{display:inline-block;padding:4px 7px;background:#28394e;border-radius:7px;font-size:.76rem;color:#c2d5e8}
.pass{color:#9bd9bc}
.fail{color:#ffbdba}
.note{font-size:.82rem;color:#a8b8ce;line-height:1.5}
.empty{padding:25px 10px;color:#aebdd3}
details{margin:15px 0;background:#151d2d;border-radius:12px;padding:15px;border:1px solid #33425c}
summary{cursor:pointer;font-weight:720}
#diagnostics{overflow-x:auto}
@media(max-width:700px){body{padding:14px 10px}.panel{padding:14px}.sources,.variants{grid-template-columns:1fr}.methods{grid-template-columns:repeat(2,minmax(0,1fr))}th,td{padding:10px 7px}select{font-size:.95rem}}
/* Ajuste responsivo compacto: preserva integralmente os controles e a organização. */
html{scrollbar-gutter:stable}
body{width:min(100%,1800px);max-width:none;margin-inline:auto;padding:clamp(10px,1.35vw,22px) clamp(10px,1.5vw,24px) 32px}
header{margin-bottom:10px}
header p{margin:4px 0 6px;line-height:1.38}
h1{font-size:clamp(1.42rem,2.05vw,2.05rem);margin:3px 0}
h2{font-size:1.03rem;margin:0 0 8px}
p{line-height:1.38;margin:4px 0 7px}
.panel{margin:9px 0;padding:clamp(11px,1.1vw,17px);border-radius:13px}
.tabs{gap:8px}
.methods{gap:8px;margin:7px 0}
.tab,.method{padding:9px 12px;border-radius:9px;font-size:.9rem}
.method-description{min-height:0;margin:5px 0 0;line-height:1.3}
select{padding:9px 12px;border-radius:9px}
.sources{gap:10px}
.source{padding:12px}
.audio{min-height:42px;margin:5px 0}
.variants{gap:10px}
.variant{padding:12px;border-radius:12px}
.variant-top{gap:7px}
.variant h3{font-size:.96rem}
.variant p{margin:4px 0}
.variant audio{margin:6px 0 4px}
.variant-stats{gap:9px}
.note{margin:5px 0;line-height:1.35}
details{margin:9px 0;padding:11px}
.section-heading{gap:9px}
@media(min-width:850px){.variants{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(min-width:1500px){.variants{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:850px){.sources{grid-template-columns:repeat(2,minmax(0,1fr))}.methods{grid-template-columns:repeat(2,minmax(0,1fr))}.source{min-width:0}}
@media(max-width:520px){body{padding:8px 8px 22px}.panel{padding:10px;margin:7px 0}.sources,.variants{grid-template-columns:1fr}.tab,.method{padding:9px 8px;font-size:.84rem}.source,.variant{padding:10px}}
</style>
</head>
<body>
<header>
<div class="eyebrow">Central IA · Laboratório TTS</div>
<h1>Replicando Fusão OmniVoice</h1>
<p>Escolha o método e uma frase. As proporções aparecem juntas, ao lado de cada áudio, sem precisar selecioná-las.</p>
</header>
<section class="panel">
<h2>Par de vozes</h2>
<div id="pairs" class="tabs"></div>
<p id="pairInfo" class="small"></p>
</section>
<section class="panel">
<h2>1. Método de fusão</h2>
<div id="methods" class="methods"></div>
<p id="methodDescription" class="method-description"></p>
</section>
<section class="panel">
<h2>2. Frase para comparar</h2>
<label for="phrase">Escolha a frase</label>
<select id="phrase"></select>

<div class="sources">
<div class="source"><span class="small">REFERÊNCIA ORIGINAL A · sem síntese</span><strong id="nameA"></strong>
<audio id="audioA" class="audio" controls preload="none"></audio><a id="linkA" target="_blank" rel="noopener">Abrir WAV original A</a></div>
<div class="source"><span class="small">REFERÊNCIA ORIGINAL B · sem síntese</span><strong id="nameB"></strong>
<audio id="audioB" class="audio" controls preload="none"></audio><a id="linkB" target="_blank" rel="noopener">Abrir WAV original B</a></div>
</div>
<p class="note">As referências originais contêm seus próprios textos de gravação. Os áudios de síntese na tabela abaixo pronunciam a frase escolhida, permitindo comparar métodos e proporções usando o mesmo texto.</p>
</section>
<section class="panel">
<div class="section-heading"><h2>3. Comparação das proporções</h2><span id="available" class="count"></span></div>
<p class="note">Somente o método escolhido aparece abaixo, com todas as proporções que têm áudio. As porcentagens indicam os parâmetros do experimento, não a similaridade vocal.</p>
<div id="comparison" class="variants"></div>
<div id="none" class="empty" hidden>Nenhuma gravação desta frase está disponível neste par.</div>
</section>
<details><summary>Clonagens OmniVoice A/B — diagnóstico, não são as referências originais</summary>
<div class="sources">
<div class="source"><strong>Clonagem A (controle sintético)</strong><audio id="cloneA" class="audio" controls preload="none"></audio></div>
<div class="source"><strong>Clonagem B (controle sintético)</strong><audio id="cloneB" class="audio" controls preload="none"></audio></div>
</div>
</details>
<details><summary>Auditoria: todas as seeds da frase selecionada</summary>
<p class="note">Resultados históricos, incluindo tentativas inválidas. Similares biométricos e WER não provam a qualidade percebida da voz.</p>
<div id="diagnostics"></div>
</details>
<p class="note">Resultado experimental; a qualidade da voz deve ser avaliada ouvindo. <a href="legacy.html" target="_blank" rel="noopener">Versão histórica arquivada</a>. Nenhuma referência oficial ou checkpoint foi alterado.</p>
<script>
const DATA=__DATA__;
const REVIEW=__REVIEW__;
const METHOD_NAMES={concat:"Juntar referências",lerp:"LERP",slerp:"SLERP",codebooks:"Codebooks"};
const METHOD_DESCRIPTIONS={concat:"Combina as referências sem porcentagem ponderada.",lerp:"Interpolação linear do condicionamento vocal.",slerp:"Interpolação esférica experimental.",codebooks:"Combinação das camadas de codebooks acústicos."};
let pair="feminino",method="codebooks";
const el=id=>document.getElementById(id);
function escapeHtml(v){return String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
function fmt(v){return typeof v==="number"&&Number.isFinite(v)?v.toFixed(3):"—";}
function phraseText(i){return DATA[pair].rows.find(r=>r.audio_index===i&&r.text)?.text||"Frase sem texto"; }
function validAudio(r){return r&&r.status==="ok"&&typeof r.audio==="string"&&r.audio.endsWith(".wav");}
function url(r){return "pairs/"+pair+"/"+encodeURIComponent(r.audio);}
function setAudio(element,source){
  element.pause();
  if(source){if(element.getAttribute?.("src")!==source){element.src=source;element.load();}}
  else {element.removeAttribute("src");element.load();}
}
function candidate(method,alpha,idx){
const all=DATA[pair].rows.filter(r=>r.method===method&&r.audio_index===idx&&(method==="concat"||Math.abs(r.alpha-alpha)<0.000001));
const good=all.filter(validAudio);
if(!good.length)return null;
const key=method+"|"+alpha.toFixed(2);
const selected=DATA[pair].approved?.selections?.[key]?.[String(idx)];
return good.find(r=>r.run_key===selected?.run_key)
 || good.find(r=>r.female_gate?.status==="apto_para_escuta")
 || good.sort((a,b)=>(b.metrics?.similarity_a??-1)-(a.metrics?.similarity_a??-1))[0];
}
function options(){
const current=el("phrase").value||"1";
const seen=new Set();
const phrases=[];
for(const r of DATA[pair].rows){
  if(Number.isInteger(r.audio_index)&&r.audio_index>=1&&!seen.has(r.audio_index)){
    seen.add(r.audio_index);phrases.push(r.audio_index);
  }
}
phrases.sort((a,b)=>a-b);
el("phrase").innerHTML=phrases.map(i=>'<option value="'+i+'">'+escapeHtml(String(i).padStart(2,"0")+" · "+phraseText(i))+'</option>').join("");
el("phrase").value=phrases.includes(Number(current))?String(current):String(phrases[0]||1);
}
function render(){
const group=DATA[pair],idx=Number(el("phrase").value||1);
el("pairs").querySelectorAll("button").forEach(btn=>btn.setAttribute("aria-pressed",String(btn.dataset.pair===pair)));
el("pairInfo").textContent=group.description;
const assessment=REVIEW.method_reviews[method];
el("methodDescription").textContent=METHOD_DESCRIPTIONS[method]+" · Avaliação auditiva (22/11): "+assessment.label+". "+(method==="codebooks"?"Método oficial de fusão da Central IA.":"Mantido apenas para comparação experimental.");
el("methods").querySelectorAll("button").forEach(btn=>btn.setAttribute("aria-pressed",String(btn.dataset.method===method)));
el("nameA").textContent=group.a;
el("nameB").textContent=group.b;
const srcA="pairs/"+pair+"/reference_a.wav",srcB="pairs/"+pair+"/reference_b.wav";
setAudio(el("audioA"),srcA);setAudio(el("audioB"),srcB);
el("linkA").href=srcA;el("linkB").href=srcB;

const entries=[];
for(const selectedMethod of [method]){
  const alphas=Array.from(new Set(group.rows
   .filter(r=>r.method===selectedMethod&&r.audio_index===idx&&validAudio(r))
   .map(r=>selectedMethod==="concat"?0.5:r.alpha))).sort((a,b)=>a-b);
  for(const alpha of alphas){
    const r=candidate(selectedMethod,alpha,idx);
    if(r)entries.push({method:selectedMethod,alpha,r});
  }
}
let cards="";
for(const {method:entryMethod,alpha,r} of entries){
  const weight=entryMethod==="concat"?"Sem porcentagem":"A "+(alpha*100).toLocaleString("pt-BR",{maximumFractionDigits:1})+"% · B "+((1-alpha)*100).toLocaleString("pt-BR",{maximumFractionDigits:1})+"%";
  const gate=r.female_gate?.status;
  const state=pair==="feminino"?(gate==="apto_para_escuta"?"Passou no filtro técnico":"Apenas para diagnóstico"):"Disponível para escuta";
  const cls=gate==="apto_para_escuta"?"pass":pair==="feminino"?"fail":"";
  const isEcapa=typeof r.metrics?.similarity_ecapa_a==="number"&&typeof r.metrics?.similarity_ecapa_b==="number";
  const sourceLabel=isEcapa?"ECAPA":"XTTS histórico";
  const simA=isEcapa?r.metrics.similarity_ecapa_a:r.metrics?.similarity_a;
  const simB=isEcapa?r.metrics.similarity_ecapa_b:r.metrics?.similarity_b;
  const note=entryMethod==="slerp"?" (pronúncia experimental)":entryMethod==="codebooks"&&alpha===.9?" (mesmas camadas que 87,5%)":"";
  cards+='<div class="variant" data-method="'+entryMethod+'" data-alpha="'+alpha+'">'
   +'<div class="variant-top"><h3>'+escapeHtml(weight)+'</h3><span class="tag">Seed '+escapeHtml(r.seed)+'</span></div>'
   +'<p class="small">'+escapeHtml(METHOD_NAMES[entryMethod])+escapeHtml(note)+'</p>'
   +'<audio class="audio fusion" controls preload="none" src="'+escapeHtml(url(r))+'"></audio>'
   +'<div class="variant-stats"><span>'+sourceLabel+' A <b>'+fmt(simA)+'</b></span><span>'+sourceLabel+' B <b>'+fmt(simB)+'</b></span><span>WER <b>'+fmt(r.metrics?.wer)+'</b></span></div>'
   +'<p class="small '+cls+'">'+escapeHtml(state)+' · <a target="_blank" rel="noopener" href="'+escapeHtml(url(r))+'">Abrir WAV</a></p></div>';
}
el("comparison").innerHTML=cards;
el("available").textContent=entries.length+(entries.length===1?" versão com áudio":" versões com áudio");
el("none").hidden=entries.length>0;
const clone=(name)=>group.rows.find(r=>r.method===name&&r.audio_index===idx&&r.seed===42&&validAudio(r));
setAudio(el("cloneA"),clone("control_a")?url(clone("control_a")):null);
setAudio(el("cloneB"),clone("control_b")?url(clone("control_b")):null);
el("diagnostics").innerHTML="<p class='small'>"+group.rows.filter(r=>r.audio_index===idx).length+" tentativas registradas para esta frase.</p>"
  +'<div class="tablewrap"><table><thead><tr><th>Método</th><th>Peso A</th><th>Seed</th><th>WER</th><th>Similaridade A</th><th>Arquivo</th></tr></thead><tbody>'
  +group.rows.filter(r=>r.audio_index===idx).map(r=>'<tr><td>'+escapeHtml(r.method)+'</td><td>'+escapeHtml(r.method==="concat"?"—":r.alpha)+'</td><td>'+escapeHtml(r.seed)+'</td><td>'+fmt(r.metrics?.wer)+'</td><td>'+fmt(r.metrics?.similarity_a)+'</td><td>'+(validAudio(r)?'<a href="'+escapeHtml(url(r))+'" target="_blank" rel="noopener">Ouvir</a>':'Indisponível')+'</td></tr>').join("")
  +"</tbody></table></div>";
// Só um player reproduz por vez, mantendo todos os WAVs disponíveis.
document.querySelectorAll("audio").forEach(a=>a.onplay=()=>{
  document.querySelectorAll("audio").forEach(other=>{if(other!==a)other.pause();});
});
}
function build(){
el("pairs").innerHTML=Object.entries(DATA).map(([k,x])=>'<button class="tab" data-pair="'+escapeHtml(k)+'" aria-pressed="'+(k===pair)+'">'+escapeHtml(x.title)+'</button>').join("");
el("methods").innerHTML=Object.entries(METHOD_NAMES).map(([key,name])=>'<button class="method" data-method="'+key+'" aria-pressed="'+(key===method)+'">'+escapeHtml(name)+'</button>').join("");
el("methods").querySelectorAll("button").forEach(b=>b.onclick=()=>{method=b.dataset.method;render();});
el("pairs").querySelectorAll("button").forEach(b=>b.onclick=()=>{
 pair=b.dataset.pair;options();render();
});
el("phrase").onchange=()=>render();
options();render();
}
build();
</script>
</body>
</html>"""
