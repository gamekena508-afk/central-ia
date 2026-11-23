"""Gera a página principal simples do benchmark; mantém dados legados intactos."""
from pathlib import Path
import json
import shutil
import hashlib

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "data" / "experimentos" / "benchmarks" / "replicando-fusao-omnivoice"
PUBLIC = ROOT / "app" / "frontend" / "assets" / "benchmarks" / "replicando-fusao-omnivoice"
PAIRS = {
    "feminino": {"title": "Feminina × feminina", "a": "Célia V2", "b": "Blondie",
                 "description": "Duas referências femininas, cada uma com transcrição própria."},
    "masculino": {"title": "Masculina × masculina", "a": "Julian pessoal", "b": "Lucas",
                  "description": "Duas referências masculinas, cada uma com transcrição própria."},
}
METHODS = {"concat": "Concatenar referências", "lerp": "LERP",
           "slerp": "SLERP", "codebooks": "Combinar codebooks"}
METHOD_DESC = {"concat": "Duas gravações usadas como contexto; sem controle percentual.",
               "lerp": "Interpolação linear de embeddings acústicos.",
               "slerp": "Interpolação esférica; pode deteriorar a pronúncia.",
               "codebooks": "Combinação das camadas do codec de áudio."}


def build():
    data = {}
    canonical = {
        "feminino": (
            ROOT / "data/referencias-voz/oficiais-xtts-migradas/celia-oficial-v2.wav",
            ROOT / "data/referencias-voz/oficiais-xtts-migradas/voice_preview_blondie - intense woman.wav",
        ),
        "masculino": (
            ROOT / "data/referencias-voz/oficiais-xtts-migradas/julian-pessoal.wav",
            ROOT / "data/referencias-voz/oficiais-xtts-migradas/voice_preview_lucas - engaging, captivating and kind_converted.wav",
        )
    }
    for key, meta in PAIRS.items():
        public_pair = PUBLIC / "pairs" / key
        for letter, source in zip(("a", "b"), canonical[key]):
            published = public_pair / ("reference_" + letter + ".wav")
            if not source.is_file() or not published.is_file():
                raise FileNotFoundError(f"Referência oficial ausente: {source} ou {published}")
            if hashlib.sha256(source.read_bytes()).digest() != hashlib.sha256(published.read_bytes()).digest():
                raise ValueError(f"Referência publicada NÃO é a oficial: {key}/{letter}")
        folder = BASE / "pairs" / key
        file = folder / "results.json"
        rows = json.loads(file.read_text(encoding="utf-8")) if file.exists() else []
        approved_path = folder / "approved-selections.json"
        approved = json.loads(approved_path.read_text(encoding="utf-8")) if approved_path.is_file() else {}
        data[key] = {**meta, "rows": rows, "count": len(rows), "approved": approved}
    from dashboard_view import TEMPLATE as COMPARISON_TEMPLATE
    review_path = ROOT / "lab" / "replicando-fusao-omnivoice" / "avaliacao-auditiva-20261122.json"
    review = json.loads(review_path.read_text(encoding="utf-8"))
    page = COMPARISON_TEMPLATE.replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))
    page = page.replace("__REVIEW__", json.dumps(review, ensure_ascii=False).replace("<", "\\u003c"))
    BASE.mkdir(parents=True, exist_ok=True)
    PUBLIC.mkdir(parents=True, exist_ok=True)
    # Guardar o relatório anterior quando ainda não houver arquivo legado.
    legacy = BASE / "legacy.html"
    if (BASE / "index.html").is_file() and not legacy.is_file():
        shutil.copy2(BASE / "index.html", legacy)
    legacy_public = PUBLIC / "legacy.html"
    if (PUBLIC / "index.html").is_file() and not legacy_public.is_file():
        shutil.copy2(PUBLIC / "index.html", legacy_public)
    (BASE / "index.html").write_text(page, encoding="utf-8")
    (PUBLIC / "index.html").write_text(page, encoding="utf-8")
    print("Dashboard atualizado:", PUBLIC / "index.html")
    for key, info in data.items():
        print(key, len(info["rows"]), "amostras")


TEMPLATE = r"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Replicando Fusão OmniVoice | Comparar vozes</title>
<style>
:root{font-family:Inter,Segoe UI,system-ui,sans-serif;color-scheme:dark;background:#0d1320;color:#eef2ff}
*{box-sizing:border-box}
body{margin:0 auto;padding:28px 18px 65px;max-width:1240px}
h1{font-size:clamp(1.6rem,3vw,2.4rem);letter-spacing:-.04em;margin:0 0 8px}
h2{font-size:1.2rem;margin:0 0 12px}
h3{font-size:1.02rem;margin:0 0 10px}
p{color:#b5bfd0;line-height:1.55;margin:6px 0 12px}
.muted{color:#9aa9c1;font-size:.88rem}
.eyebrow{font-size:.73rem;font-weight:800;letter-spacing:.12em;text-transform:uppercase;color:#87bcff}
header{margin-bottom:24px}
.panel{border:1px solid #2e3b56;border-radius:17px;padding:20px;background:#181f30;margin:16px 0}
.tabs{display:flex;gap:10px;flex-wrap:wrap}
.tab,.method,select{border:1px solid #51607a;background:#24304a;color:#f0f5ff;border-radius:11px;padding:12px 15px;font:inherit;cursor:pointer}
.tab[aria-pressed=true],.method[aria-pressed=true]{background:#284e79;border-color:#9ac9ff;box-shadow:0 0 0 1px #9ac9ff inset}
.tab{font-weight:700}
.methods{display:grid;grid-template-columns:repeat(4,minmax(120px,1fr));gap:10px}
.method{font-size:.91rem;font-weight:650}
.controls{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:15px}
label{display:grid;gap:8px;font-size:.84rem;font-weight:650;color:#c7d3e6}
select{width:100%}
.compare{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:18px 0}
.voice{border:1px solid #41506b;background:#222e43;border-radius:15px;padding:18px;min-width:0}
.voice.middle{border-color:#81c7c1;background:#20363e}
.kicker{font-size:.76rem;font-weight:800;letter-spacing:.09em;text-transform:uppercase;color:#a3b8d7;margin-bottom:8px}
.voice.middle .kicker{color:#7ce0d1}
.voice strong{font-size:1.13rem}
audio{width:100%;min-height:53px;display:block;margin:16px 0 9px}
a{color:#8ccaff;text-underline-offset:3px}
.status{min-height:20px;font-size:.84rem;color:#d2dced}
.status.bad{color:#ffb3b3}
.stats{display:flex;gap:15px;flex-wrap:wrap;margin:9px 0 4px}
.stat{font-size:.84rem;color:#c5d2e8}
.stat b{color:#fff}
.warning{background:#422d30;border:1px solid #805256;border-radius:10px;padding:11px 13px;color:#ffd8c8;margin:12px 0}
.note{background:#202c40;border-radius:10px;padding:12px;color:#b9c9e2;font-size:.88rem}
details{margin:18px 0;border:1px solid #34435c;border-radius:14px;background:#161e2e;padding:16px}
summary{font-weight:750;cursor:pointer}
.scroller{overflow-x:auto;margin-top:15px}
table{border-collapse:collapse;width:100%;min-width:760px}
th,td{padding:11px;border-bottom:1px solid #344158;text-align:center;font-size:.87rem}
th:first-child,td:first-child{text-align:left}
th{color:#afc3e3}
.empty{padding:36px;text-align:center;color:#bbcadc}
.footer{font-size:.8rem;color:#9faec1;margin-top:22px}
@media(max-width:820px){.methods{grid-template-columns:repeat(2,minmax(0,1fr))}.compare{grid-template-columns:1fr}.controls{grid-template-columns:1fr}.panel{padding:15px}.voice{padding:14px}body{padding:16px 12px}}
</style></head>
<body>
<header><div class="eyebrow">Central IA · Laboratório TTS</div><h1>Replicando Fusão OmniVoice</h1>
<p>Compare a <b>gravação original oficial A</b>, a <b>fusão gerada pelo OmniVoice</b> e a <b>gravação original oficial B</b>. As referências originais têm seus próprios textos; não são clonagens. Nenhuma síntese é apresentada como voz original.</p></header>

<section class="panel">
<h2>1. Qual par quer ouvir?</h2>
<div class="tabs" id="pairs"></div>
<p class="muted" id="pairHelp"></p>
</section>
<section class="panel">
<h2>2. Qual método?</h2>
<div class="methods" id="methods"></div>
<p class="muted" id="methodHelp"></p>
<div class="controls">
<label>Proporção matemática <select id="alpha">
<option value="0.25">25% A + 75% B</option><option value="0.5">50% A + 50% B</option>
<option value="0.75">75% A + 25% B</option><option value="0.875" selected>87,5% A + 12,5% B (nova rodada)</option><option value="0.9">90% A + 10% B (nova rodada)</option></select></label>
<label>Frase para comparar <select id="phrase"></select></label>
</div>
</section>
<section class="panel">
<h2>3. Ouça as três vozes</h2>
<p id="sentence" class="muted"></p>
<div class="compare">
<div class="voice"><div class="kicker">ORIGINAL A · WAV oficial, sem geração</div><strong id="nameA"></strong><div class="status" id="statusA"></div>
<audio id="audioA" controls preload="none"></audio><a id="linkA" target="_blank" rel="noopener">Abrir WAV da voz A</a></div>
<div class="voice middle"><div class="kicker">SÍNTESE experimental · nunca voz original</div><strong id="nameFusion"></strong><div class="status" id="statusFusion"></div>
<audio id="audioFusion" controls preload="none"></audio><a id="linkFusion" target="_blank" rel="noopener">Abrir WAV da fusão</a>
<div class="stats" id="metrics"></div><p class="muted" id="seedDetails"></p></div>
<div class="voice"><div class="kicker">ORIGINAL B · WAV da referência, sem geração</div><strong id="nameB"></strong><div class="status" id="statusB"></div>
<audio id="audioB" controls preload="none"></audio><a id="linkB" target="_blank" rel="noopener">Abrir WAV da voz B</a></div>
</div>
<div id="warning" class="warning" hidden></div>
<div class="note"><b>Importante:</b> os players A e B são as gravações originais (falam seus textos de referência). Só a fusão gera a frase selecionada. Para comparar a MESMA frase, use os controles sintéticos abaixo — identificados claramente como <b>clonagens OmniVoice, sujeitas a erros de voz</b>.</div>
<details><summary>Diagnóstico opcional: clonagens OmniVoice A/B (NÃO são originais)</summary>
<div class="compare">
<div class="voice"><strong id="refAName"></strong><p class="muted">Síntese que pode mudar o timbre ou soar masculina.</p><audio id="refA" controls preload="none"></audio></div>
<div class="voice"><strong id="refBName"></strong><p class="muted">Síntese que pode apresentar dicção incorreta.</p><audio id="refB" controls preload="none"></audio></div>
</div>
</details>
</section>
<details><summary>Ver tabela técnica — similaridade, WER, CER e velocidade</summary>
<p>Similaridade é medida pelo XTTS-v2 com cada referência. WER/CER são erros de transcrição pelo Tagarela; menor é melhor. Não use uma única pontuação como prova de fusão.</p>
<div class="scroller"><table id="results"></table></div>
</details>
<details><summary>Auditoria das seeds e dos resultados</summary>
<p>Similaridade, WER e F0 são medidas técnicas, não uma garantia de identidade vocal. Os arquivos de cada seed permanecem disponíveis para comparação e escuta.</p>
<div class="scroller"><table id="seedAudit"></table></div>
</details>
<p class="footer">Experimentos com duas referências do mesmo grupo. O teste anterior, que misturou referências inadequadas, foi retirado da tela principal e preservado apenas como <a href="legacy.html" target="_blank" rel="noopener">arquivo legado</a>. Nenhum checkpoint foi modificado.</p>
<script>
const DATA=__DATA__;
const METHOD_LABELS={concat:"Juntar referências",lerp:"LERP",slerp:"SLERP",codebooks:"Codebooks"};
const METHOD_HELP={concat:"O OmniVoice recebe as duas gravações em sequência. Não há peso 25/50/75 aqui.",lerp:"Mistura linear dos vetores acústicos de condicionamento.",slerp:"Interpola os vetores por direção; experimental, pode prejudicar a fala.",codebooks:"Combina camadas dos tokens acústicos. O peso 87,5% significa 7 de 8 codebooks de A, NÃO 87,5% de similaridade vocal. Com 90%, o resultado ainda usa 7 de 8 codebooks."};
let pair="feminino",method="codebooks";
const byId=id=>document.getElementById(id);
function esc(s){return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
function row(method,idx,alpha){
const rows=DATA[pair].rows||[];
const candidates=rows.filter(x=>x.method===method&&x.audio_index===idx&&
(method==="control_a"||method==="control_b"||method==="concat"||Math.abs(x.alpha-alpha)<0.000001));
const available=candidates.filter(r=>r.status==="ok"&&r.audio);
if(pair==="feminino"&&method!=="control_b"){
const weight=method==="control_a"?1:method==="concat"?0.5:alpha;
const key=method+"|"+weight.toFixed(2);
const selected=DATA[pair].approved?.selections?.[key]?.[String(idx)];
const preferred=available.find(x=>x.run_key===selected?.run_key);
if(preferred)return preferred;
}
return available[0]||candidates[0];
}
function preferredAlpha(){
if(method==="concat")return .5;
if(pair==="masculino")return .75;
return method==="codebooks"?.875:method==="lerp"?.75:.5;
}
function methodChanged(){const value=preferredAlpha();byId("alpha").value=String(value);selectChanged();}
function pairChanged(){const value=preferredAlpha();byId("alpha").value=String(value);selectChanged();}
function originalAudio(node,link,speaker){const u="pairs/"+pair+"/reference_"+speaker+".wav";node.src=u;node.load();link.href=u;link.style.display="inline";}
function audio(node,link,r){if(r?.status==="ok"&&r.audio){const u="pairs/"+pair+"/"+encodeURIComponent(r.audio);
node.src=u;node.load();link.href=u;link.removeAttribute("aria-disabled");link.style.display="inline";}else{node.removeAttribute("src");node.load();link.removeAttribute("href");link.style.display="none";}}
function selectChanged(){document.querySelectorAll("audio").forEach(a=>{a.pause();a.currentTime=0;}); render();}
function build(){
byId("pairs").innerHTML=Object.entries(DATA).map(([key,x])=>'<button class="tab" data-pair="'+esc(key)+'" aria-pressed="'+(key===pair)+'">'+esc(x.title)+'</button>').join("");
byId("methods").innerHTML=Object.entries(METHOD_LABELS).map(([key,value])=>'<button class="method" data-method="'+key+'" aria-pressed="'+(key===method)+'">'+esc(value)+'</button>').join("");
byId("pairs").querySelectorAll("button").forEach(b=>b.onclick=()=>{pair=b.dataset.pair;pairChanged()});
byId("methods").querySelectorAll("button").forEach(b=>b.onclick=()=>{method=b.dataset.method;methodChanged()});
byId("phrase").innerHTML=Array.from({length:10},(_,i)=>'<option value="'+(i+1)+'">Áudio '+String(i+1).padStart(2,"0")+'</option>').join("");
byId("alpha").onchange=selectChanged;byId("phrase").onchange=selectChanged;
render();
}
function render(){
document.querySelectorAll("[data-pair]").forEach(x=>x.setAttribute("aria-pressed",x.dataset.pair===pair));
document.querySelectorAll("[data-method]").forEach(x=>x.setAttribute("aria-pressed",x.dataset.method===method));
const x=DATA[pair],number=Number(byId("phrase").value||1),alpha=Number(byId("alpha").value);
byId("pairHelp").textContent=x.description+" A = "+x.a+"; B = "+x.b+".";
byId("methodHelp").textContent=METHOD_HELP[method];
byId("alpha").disabled=method==="concat";
byId("alpha").title=method==="concat"?"Concatenação não aplica proporção": "";
const a=row("control_a",number,alpha),b=row("control_b",number,alpha),f=row(method,number,method==="concat"?0.5:alpha);
byId("sentence").textContent=f?.text||a?.text||"Frase "+number;
byId("nameA").textContent=x.a;byId("nameB").textContent=x.b;byId("nameFusion").textContent=METHOD_LABELS[method]+(method==="concat"?"":" · peso "+(alpha*100).toLocaleString("pt-BR",{maximumFractionDigits:1})+"% referência A");
originalAudio(byId("audioA"),byId("linkA"),"a");originalAudio(byId("audioB"),byId("linkB"),"b");audio(byId("audioFusion"),byId("linkFusion"),f);
const label=r=>r?.status==="invalid"?"Áudio inválido":r?.status==="error"?"Falha de geração":r?.status==="ok"?"Pronto para ouvir":"Ainda não gerado";
byId("statusA").textContent="Referência oficial — arquivo original";byId("statusB").textContent="Referência original — sem clonagem";
byId("statusFusion").textContent=f?.status==="ok"?(pair==="feminino"?"Áudio disponível · avaliar ouvindo":"Áudio disponível para escuta"):(f?.status==="invalid"?"Áudio inválido nesta configuração":"Sem áudio gerado nesta configuração");
byId("seedDetails").textContent=f?("Seed: "+f.seed+" · avaliação: "+(f.female_gate?.status==="apto_para_escuta"?"passou nos filtros automáticos":pair==="feminino"?"não passou nos filtros automáticos":"não aplicada")+" · timbre deve ser avaliado pelo ouvido"):("Nenhuma gravação disponível nessa seleção.");
byId("statusFusion").className="status"+(f?.status==="invalid"||f?.status==="error"?" bad":"");
const m=f?.metrics||{};
byId("metrics").innerHTML=[["Sim. com A",m.similarity_a],["Sim. com B",m.similarity_b],["WER",m.wer]].map(([n,v])=>'<span class="stat">'+esc(n)+': <b>'+(typeof v==="number"?v.toFixed(3):"—")+'</b></span>').join("");
const warn=byId("warning");
let warning="";
if(pair==="feminino"&&f?.female_gate?.status!=="apto_para_escuta")warning="Amostra para diagnóstico: não passou na triagem técnica. Ouça para identificar o defeito; não use como voz final.";
if(method==="slerp")warning+=" SLERP é experimental e pode prejudicar a inteligibilidade.";


if(f?.status==="invalid"||f?.status==="error")warning+=" Esta amostra falhou ou ficou sem fala útil.";

if(typeof m.wer==="number"&&m.wer>0.5)warning+=" O áudio fundido teve mais de 50% de erros de palavras no ASR; não tratar como voz boa.";
warn.hidden=!warning;warn.textContent=warning;
byId("refAName").textContent="CLONAGEM gerada A ("+x.a+") — NÃO ORIGINAL";byId("refBName").textContent="CLONAGEM gerada B ("+x.b+") — NÃO ORIGINAL";
const cloneA=(DATA[pair].rows||[]).find(r=>r.method==="control_a"&&r.audio_index===number&&r.seed===42);
const cloneB=(DATA[pair].rows||[]).find(r=>r.method==="control_b"&&r.audio_index===number&&r.seed===42);
const clonePath=r=>r?.audio?"pairs/"+pair+"/"+encodeURIComponent(r.audio):"";
byId("refA").src=clonePath(cloneA);byId("refB").src=clonePath(cloneB);
showTable(alpha);
showSeedAudit(number,alpha);
}
function showTable(alpha){
const x=DATA[pair],names=["control_a","control_b","concat","lerp","slerp","codebooks"];
const short={control_a:"CLONAGEM OmniVoice A (NÃO ORIGINAL)",control_b:"CLONAGEM OmniVoice B (NÃO ORIGINAL)",concat:"Referências",lerp:"LERP",slerp:"SLERP",codebooks:"Codebooks"};
let h="<thead><tr><th>Método ↓ / Áudio →</th>"+Array.from({length:10},(_,i)=>"<th>"+String(i+1).padStart(2,"0")+"</th>").join("")+"</tr></thead><tbody>";
for(const name of names){h+="<tr><td>"+short[name]+"</td>";for(let idx=1;idx<=10;idx++){
const r=row(name,idx,alpha),m=r?.metrics||{};
h+="<td>"+(r?.status==="ok"?"A "+fmt(m.similarity_a)+"<br>B "+fmt(m.similarity_b)+"<br><small>WER "+fmt(m.wer)+"</small>":r?.status==="invalid"?"Inválido":"—")+"</td>";
}h+="</tr>";}
byId("results").innerHTML=h+"</tbody>";
}
function showSeedAudit(idx,alpha){
const list=(DATA[pair].rows||[]).filter(r=>r.audio_index===idx&&r.method===method&&(method==="concat"||r.alpha===alpha));
let html='<thead><tr><th>Seed</th><th>Estado</th><th>Similaridade Célia</th><th>WER</th><th>F0 (Hz)</th><th>Justificativa / arquivo</th></tr></thead><tbody>';
for(const r of list){const status=pair==="feminino"?(r.female_gate?.status||"sem triagem"):(r.status||"—");const reasons=r.female_gate?.reasons?.join('; ')||'Triagem superada · validar ouvindo';const url='pairs/'+pair+'/'+encodeURIComponent(r.audio||'');
html+='<tr><td>'+esc(r.seed)+'</td><td>'+esc(status)+'</td><td>'+fmt(r.metrics?.similarity_a)+'</td><td>'+fmt(r.metrics?.wer)+'</td><td>'+fmt(r.pitch?.f0_median)+'</td><td>'+esc(reasons)+(r.audio?' · <a href="'+url+'" target="_blank" rel="noopener">Ouvir para auditoria</a>':'')+'</td></tr>';}
byId('seedAudit').innerHTML=html+'</tbody>';
}
function fmt(x){return typeof x==="number"?x.toFixed(3):"—";}
build();
</script></body></html>
"""


if __name__ == "__main__":
    build()
