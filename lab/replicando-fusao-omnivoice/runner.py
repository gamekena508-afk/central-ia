"""Benchmark isolado de fusão OmniVoice. --run exige CUDA e referências explícitas."""
import argparse
import json
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OMNI = ROOT / "motores" / "omnivoicev2"
BASE_OUT = ROOT / "data" / "experimentos" / "benchmarks" / "replicando-fusao-omnivoice"
OUT = BASE_OUT
PAIR_REFERENCES = {
    "feminino": (
        "data/referencias-voz/oficiais-xtts-migradas/celia-oficial-v2.wav",
        "data/referencias-voz/oficiais-xtts-migradas/voice_preview_blondie - intense woman.wav",
    ),
    "masculino": (
        "data/referencias-voz/oficiais-xtts-migradas/julian-pessoal.wav",
        "data/referencias-voz/oficiais-xtts-migradas/voice_preview_lucas - engaging, captivating and kind_converted.wav",
    ),
}
METHODS = ("control_a", "control_b", "concat", "lerp", "slerp", "codebooks")
PHRASES = [
    "Oi, turma! Que bom encontrar vocês por aqui.",
    "Hoje eu tenho uma novidade muito interessante para contar.",
    "Será que esta voz continua parecida depois de várias frases?",
    "A chuva passou, mas o vento ainda estava muito forte.",
    "Vamos comparar o ritmo, o timbre e a pronúncia.",
    "Presta atenção na diferença entre estas duas vozes.",
    "Três pratos de trigo para três tigres tristes.",
    "Nossa! Eu realmente não esperava por essa descoberta!",
    "Quando a experiência termina, precisamos conferir os resultados.",
    "A tecnologia muda depressa, e aprender é parte da aventura.",
]


def slerp(a, b, alpha, torch):
    av, bv = a.float().flatten(), b.float().flatten()
    na, nb = av.norm(), bv.norm()
    if na.item() < 1e-8 or nb.item() < 1e-8:
        return alpha * a + (1 - alpha) * b
    angle = torch.acos(torch.clamp(torch.dot(av / na, bv / nb), -1.0, 1.0))
    if angle.abs().item() < 1e-5:
        return alpha * a + (1-alpha) * b
    result = (torch.sin(alpha*angle)*a.float() + torch.sin((1-alpha)*angle)*b.float())/torch.sin(angle)
    return (result * (alpha*na+(1-alpha)*nb)).to(a.dtype)


def aligned_tokens(tokens, length, torch):
    ids = torch.linspace(0, tokens.shape[-1]-1, length, device=tokens.device).round().long()
    return tokens.index_select(-1, ids)


def prompt_for(method, model, a, b, alpha, torch):
    from omnivoice.models.omnivoice import VoiceClonePrompt
    if method == "concat":
        return VoiceClonePrompt(torch.cat([a.ref_audio_tokens, b.ref_audio_tokens], -1),
                                a.ref_text + " " + b.ref_text,
                                alpha*a.ref_rms+(1-alpha)*b.ref_rms)
    if method == "codebooks":
        ids = a.ref_audio_tokens.clone()
        other = aligned_tokens(b.ref_audio_tokens.to(ids.device), ids.shape[-1], torch)
        cutoff = round(alpha * ids.shape[0])
        ids[cutoff:] = other[cutoff:]
        return VoiceClonePrompt(ids, a.ref_text, a.ref_rms)
    return b if method == "control_b" else a


def embedding_hook(model, a, b, alpha, method, torch):
    old = model._prepare_embed_inputs
    a_ids = a.ref_audio_tokens.to(model.device)
    b_ids = b.ref_audio_tokens.to(model.device)
    offset = model.codebook_layer_offsets.view(-1, 1)
    b_embed = model.audio_embeddings(b_ids.long() + offset).sum(0).float()
    length = a_ids.shape[-1]
    b_embed = torch.nn.functional.interpolate(b_embed.T[None], size=length, mode="linear", align_corners=False)[0].T
    count = [0]

    def patched(input_ids, audio_mask):
        embeddings = old(input_ids, audio_mask)
        for i in range(input_ids.shape[0]):
            positions = torch.nonzero(audio_mask[i]).flatten()
            if positions.numel() < length:
                continue
            start = int(positions[0])
            if start+length > embeddings.shape[1] or not torch.equal(input_ids[i, :, start:start+length], a_ids):
                continue
            av = embeddings[i, start:start+length, :]
            bv = b_embed.to(av.dtype)
            embeddings[i, start:start+length, :] = alpha*av + (1-alpha)*bv if method == "lerp" else slerp(av, bv, alpha, torch)
            count[0] += 1
        return embeddings
    model._prepare_embed_inputs = patched
    return old, count


def html_report(rows):
    payload = json.dumps(rows, ensure_ascii=False).replace("<", "\\u003c")
    return """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Replicando Fusão OmniVoice</title>
<style>
:root{font-family:system-ui;background:#111625;color:#e7eafa}body{max-width:1500px;margin:auto;padding:28px 18px}
h1{font-size:clamp(24px,4vw,38px)}p{color:#aeb8ce}section{border:1px solid #35405b;background:#1b2336;border-radius:16px;margin:16px 0;padding:18px}
.scroller{overflow:auto;max-height:75vh}table{border-collapse:separate;border-spacing:0;min-width:1150px;width:100%}
th,td{border-bottom:1px solid #38445f;padding:11px;text-align:center;white-space:nowrap}
th{position:sticky;top:0;background:#29344a;z-index:2}
td:first-child,th:first-child{position:sticky;left:0;background:#29344a;text-align:left;z-index:1;min-width:170px}
th:first-child{z-index:3}.pos{color:#70ddb2}.neg,.error{color:#ffa0a0}
select,button{padding:9px;background:#303c57;color:white;border:1px solid #58678a;border-radius:8px}
audio{width:160px;height:34px}.small{font-size:12px;color:#b3bed4}
</style><body><h1>Replicando Fusão OmniVoice</h1>
<p>Central IA · Resultado experimental. Células vazias não são pontuações zero. Sem resultados inventados.</p>
<section><label>Métrica <select id="metric"><option value="similarity_a">Similaridade com A</option><option value="similarity_b">Similaridade com B</option><option value="wer">WER (menor é melhor)</option><option value="cer">CER (menor é melhor)</option></select></label>
<label> Base <select id="base"><option value="control_a">OmniVoice A</option><option value="control_b">OmniVoice B</option><option value="xtts">XTTS</option></select></label>
<label> Proporção <select id="alpha"><option value="0.25">25% A / 75% B</option><option value="0.5" selected>50% A / 50% B</option><option value="0.75">75% A / 25% B</option></select></label>
<button id="export">Exportar JSON</button><p>Diferenças somente entre o mesmo avaliador, texto e referência. Métricas não calculadas aparecem como —.</p></section>
<section><p id="summary"></p><p class="small">Concatenação usa A seguido de B, sem controle de peso: apenas o experimento rotulado 50/50 é mostrado. Os pesos dos outros métodos são matemáticos e não porcentagem perceptual.</p></section>
<section><h2>Similaridade vocal — métodos nas linhas, áudios nas colunas</h2><div class="scroller"><table id="scores"></table></div></section>
<section><h2>Resumo por método (mesmo avaliador)</h2><div class="scroller"><table id="overview"></table></div><p class="small">Similaridade com cada referência não prova mistura perceptual; ouvir as amostras e medir inteligibilidade.</p></section>
<section><h2>Áudios e diagnósticos</h2><div class="scroller"><table id="players"></table></div></section>
<section><h2>Pesquisa avançada</h2><p>Controle XTTS SLERP+LERP com as mesmas referências, adaptador externo de speaker e fusão de estados internos: etapas pendentes, sem treinamento executado. Os resultados experimentais não implicam fusão perceptual validada.</p></section>
<script>
const rows=__DATA__;
const methods=['control_a','control_b','xtts','concat','lerp','slerp','codebooks','adapter','transformer'];
const labels={control_a:'OmniVoice A',control_b:'OmniVoice B',xtts:'XTTS SLERP + LERP',concat:'A · Referências',lerp:'B1 · LERP',slerp:'B2 · SLERP',codebooks:'C · Codebooks',adapter:'D · Adaptador',transformer:'E · Transformer'};
const numbers=Array.from({length:10},(_,i)=>i+1);
const metric=document.querySelector('#metric'),base=document.querySelector('#base'),alpha=document.querySelector('#alpha');
const valid=rows.filter(r=>r.status==='ok'&&typeof r.metrics?.similarity_a==='number').length;
document.querySelector('#summary').textContent=rows.length+' arquivos gerados · '+valid+' avaliados · '+(rows.length-valid)+' sem nota válida';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const find=(m,n)=>rows.find(r=>r.method===m&&r.audio_index===n&&((m==='concat'&&r.alpha===.5)||m.startsWith('control')||m==='xtts'||r.alpha===Number(alpha.value)));
function render(){
let x='<thead><tr><th>Método ↓ / Áudio →</th>'+numbers.map(n=>'<th>Áudio '+String(n).padStart(2,'0')+'</th>').join('')+'</tr></thead><tbody>';
for(const m of methods){x+='<tr><td>'+labels[m]+'</td>';for(const n of numbers){
const row=find(m,n),v=row?.metrics?.[metric.value],ref=find(base.value,n),b=ref?.metrics?.[metric.value];
const delta=typeof v==='number'&&typeof b==='number'?v-b:null;
x+='<td>'+(typeof v==='number'?v.toFixed(4).replace('.',','):'—')+(delta===null?'':'<div class="'+((metric.value==='wer'||metric.value==='cer')?(delta<=0?'pos':'neg'):(delta>=0?'pos':'neg'))+'">'+(delta>=0?'+':'')+delta.toFixed(4).replace('.',',')+'</div>')+'</td>';
}x+='</tr>'}document.querySelector('#scores').innerHTML=x+'</tbody>';
let overview='<thead><tr><th>Método</th><th>Válidos</th><th>Sim. média A</th><th>Sim. média B</th><th>WER médio</th><th>CER médio</th><th>Tempo médio</th></tr></thead><tbody>';
const avg=(items,key)=>{const values=items.map(r=>key(r)).filter(v=>typeof v==='number'&&Number.isFinite(v));return values.length?(values.reduce((a,b)=>a+b,0)/values.length).toFixed(4).replace('.',','):'—'};
for(const m of methods){const items=numbers.map(n=>find(m,n)).filter(Boolean);const good=items.filter(r=>r.status==='ok'&&typeof r.metrics?.similarity_a==='number');
overview+='<tr><td>'+labels[m]+'</td><td>'+good.length+' / '+items.length+'</td><td>'+avg(good,r=>r.metrics.similarity_a)+'</td><td>'+avg(good,r=>r.metrics.similarity_b)+'</td><td>'+avg(good,r=>r.metrics.wer)+'</td><td>'+avg(good,r=>r.metrics.cer)+'</td><td>'+avg(good,r=>r.seconds)+' s</td></tr>'}
document.querySelector('#overview').innerHTML=overview+'</tbody>';
x='<thead><tr><th>Método / Áudio</th><th>Estado</th><th>Player</th><th>Seed / Peso</th><th>Tempo</th></tr></thead><tbody>';
for(const r of rows.filter(r=>r.method.startsWith('control')||(r.method==='concat'&&r.alpha===.5)||r.alpha===Number(alpha.value))){x+='<tr><td>'+esc(labels[r.method]||r.method)+' · '+r.audio_index+'</td><td class="'+(r.status==='ok'?'pos':'error')+'">'+esc(r.status)+'</td><td>'+(r.audio?'<audio preload="none" controls src="'+encodeURI(r.audio)+'"></audio>':'—')+'</td><td>'+esc(r.seed)+' / '+esc(r.alpha)+'</td><td>'+esc(r.seconds??'—')+' s</td></tr>'}
document.querySelector('#players').innerHTML=x+'</tbody>';
}metric.onchange=render;base.onchange=render;alpha.onchange=render;render();
document.querySelector('#export').onclick=()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(rows,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='replicando-fusao-omnivoice.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)};
</script></body></html>""".replace("__DATA__", payload)


def persist(rows):
    import os
    import shutil
    OUT.mkdir(parents=True, exist_ok=True)
    for row in rows:
        if row.get("method") == "concat":
            row["alpha_note"] = "alpha ignorado: referências A+B completas, sem mistura ponderada"
    report = html_report(rows)
    (OUT / "results.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT / "index.html").write_text(report, encoding="utf-8")
    manifest_file = OUT / "manifest.json"
    if manifest_file.is_file():
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        manifest["observed_methods"] = sorted(set(row.get("method") for row in rows if row.get("method")))
        manifest["observed_alphas"] = sorted(set(row.get("alpha") for row in rows if isinstance(row.get("alpha"), (int, float))))
        manifest["generated_rows"] = len(rows)
        manifest["scored_rows"] = sum(isinstance(row.get("metrics", {}).get("similarity_a"), (int, float)) for row in rows)
        manifest["asr_scored_rows"] = sum(isinstance(row.get("metrics", {}).get("wer"), (int, float)) for row in rows)
        manifest_file.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    # O servidor que já está em execução pode não ter a rota /api/benchmarks/local.
    # Publicar também pelo servidor estático /assets, sem duplicar WAV quando hardlink funciona.
    public = ROOT / "app" / "frontend" / "assets" / "benchmarks" / "replicando-fusao-omnivoice" / OUT.relative_to(BASE_OUT)
    public.mkdir(parents=True, exist_ok=True)
    (public / "index.html").write_text(report, encoding="utf-8")
    if manifest_file.is_file():
        for alias, info in (("reference_a.wav", manifest.get("reference_a", {})), ("reference_b.wav", manifest.get("reference_b", {}))):
            source = Path(info.get("path", ""))
            dest = public / alias
            if source.is_file() and not dest.exists():
                try:
                    os.link(source, dest)
                except OSError:
                    shutil.copy2(source, dest)
    for row in rows:
        name = row.get("audio")
        if not name or Path(name).name != name:
            continue
        src, dst = OUT / name, public / name
        if src.is_file() and not dst.exists():
            try:
                os.link(src, dst)
            except OSError:
                shutil.copy2(src, dst)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("ref-a", "ref-b", "text-a", "text-b"):
        p.add_argument("--"+arg, type=Path)
    # Decisão auditiva de 22/11/2026: Codebooks é padrão da fusão OmniVoice.
    # Outros métodos continuam disponíveis explicitamente para pesquisas.
    p.add_argument("--methods", nargs="+", choices=METHODS, default=["codebooks"])
    # 75% = 6/8 camadas A; 87,5% = 7/8. 90% repetiria 7/8 camadas.
    p.add_argument("--alphas", nargs="+", type=float, default=[.75,.875])
    p.add_argument("--seeds", nargs="+", type=int, default=[42])
    p.add_argument("--steps", type=int, default=10)
    p.add_argument("--pair", choices=("feminino", "masculino"), help="Grava cada par separado dos resultados legados")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--phrase-indices", type=int, nargs="+", help="Gera só as frases indicadas (índices 1 a 10)")
    p.add_argument("--run", action="store_true", help="Autoriza inferência CUDA")
    args = p.parse_args()
    global OUT
    if args.pair:
        OUT = BASE_OUT / "pairs" / args.pair
    previous = OUT / "results.json"
    rows = json.loads(previous.read_text(encoding="utf-8")) if previous.exists() else []
    persist(rows)
    if not args.run:
        print("Relatório criado sem iniciar GPU:", OUT / "index.html")
        return
    for key in ("ref_a", "ref_b", "text_a", "text_b"):
        path = getattr(args, key)
        if path is None or not path.is_file():
            p.error("--"+key.replace("_","-")+" deve ser um arquivo existente")
    if args.pair:
        expected_a, expected_b = (ROOT / path for path in PAIR_REFERENCES[args.pair])
        if args.ref_a.resolve() != expected_a.resolve() or args.ref_b.resolve() != expected_b.resolve():
            p.error("Par incompatível com a categoria selecionada. Não misturar referências de grupos diferentes.")
    if any(v < 0 or v > 1 for v in args.alphas):
        p.error("Alphas devem estar entre 0 e 1")
    if args.phrase_indices and any(v < 1 or v > 10 for v in args.phrase_indices):
        p.error("--phrase-indices aceita apenas valores de 1 a 10")
    import torch
    import soundfile as sf
    if not torch.cuda.is_available():
        p.error("CUDA não disponível")
    sys.path.insert(0, str(OMNI / "source"))
    from omnivoice import OmniVoice
    conf = json.loads((OMNI / "config" / "omnivoice-v2.json").read_text(encoding="utf-8"))
    model_path = Path(conf["model_path"])
    if not (model_path / "model.safetensors").is_file():
        model_path = OMNI / "models"  # configuração legada Linux no Windows
    if not (model_path / "model.safetensors").is_file():
        p.error("Checkpoint OmniVoice não encontrado no caminho configurado nem em motores/omnivoicev2/models")
    model = OmniVoice.from_pretrained(str(model_path),device_map=conf["device"],dtype=torch.float16)
    a = model.create_voice_clone_prompt(str(args.ref_a), args.text_a.read_text(encoding="utf-8").strip())
    b = model.create_voice_clone_prompt(str(args.ref_b), args.text_b.read_text(encoding="utf-8").strip())
    import hashlib
    def digest(path):
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()
    manifest = {
        "reference_a": {"path": str(args.ref_a.resolve()), "sha256": digest(args.ref_a), "text_sha256": digest(args.text_a)},
        "reference_b": {"path": str(args.ref_b.resolve()), "sha256": digest(args.ref_b), "text_sha256": digest(args.text_b)},
        "model_path": str(model_path), "steps": args.steps, "methods": list(args.methods),
        "alphas": list(args.alphas), "seeds": list(args.seeds), "phrases": PHRASES[:args.limit],
        "note": "concat alpha ignored; no training performed", "pair": args.pair or "legado"
    }
    manifest_path = OUT / "manifest.json"
    if manifest_path.exists():
        prior = json.loads(manifest_path.read_text(encoding="utf-8"))
        for key in ("reference_a", "reference_b"):
            if prior[key]["sha256"] != manifest[key]["sha256"] or prior[key]["text_sha256"] != manifest[key]["text_sha256"]:
                raise ValueError("Referências divergentes do benchmark existente: não reutilizar resultados")
    else:
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    for method in args.methods:
        for alpha in ([1.] if method.startswith("control") else ([.5] if method == "concat" else args.alphas)):
            for seed in args.seeds:
                for idx in (args.phrase_indices or range(1, max(0, min(args.limit, 10)) + 1)):
                    phrase = PHRASES[idx - 1]
                    key=f"{method}_{alpha:.2f}_{seed}_{idx:02d}"
                    if any(r.get("run_key")==key and r.get("status")=="ok" for r in rows):
                        continue
                    record=dict(run_key=key,method=method,alpha=alpha,seed=seed,audio_index=idx,text=phrase,metrics={})
                    old=None
                    try:
                        torch.manual_seed(seed)
                        torch.cuda.manual_seed_all(seed)
                        prompt=prompt_for(method,model,a,b,alpha,torch)
                        counter=None
                        if method in ("lerp","slerp"):
                            old,counter=embedding_hook(model,a,b,alpha,method,torch)
                        t=time.perf_counter()
                        audio=model.generate(text=phrase,language=conf.get("language","pt"),
                            voice_clone_prompt=prompt,num_step=args.steps,normalize_text=bool(conf.get("normalize_text",False)))[0]
                        elapsed=round(time.perf_counter()-t,3)
                        if len(audio) == 0:
                            raise ValueError("OmniVoice retornou áudio vazio")
                        if counter is not None and counter[0]==0:
                            raise RuntimeError("Hook de fusão não foi aplicado; áudio recusado")
                        filename=key+".wav"
                        sf.write(OUT/filename,audio,model.sampling_rate)
                        record.update(status="ok",audio=filename,seconds=elapsed,hook_calls=counter[0] if counter else None)
                    except Exception as exc:
                        record.update(status="error",error=str(exc),traceback=traceback.format_exc(limit=4))
                    finally:
                        if old is not None:
                            model._prepare_embed_inputs=old
                    rows=[r for r in rows if r.get("run_key")!=key]+[record]
                    persist(rows)
                    print(key,record["status"],flush=True)

if __name__ == "__main__":
    main()
