// Regressão: frase é a única seleção de conteúdo; cada proporção com WAV vira um player.
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");

const root = path.resolve(__dirname, "..");
const publicRoot = path.join(root, "app/frontend/assets/benchmarks/replicando-fusao-omnivoice");
const html = fs.readFileSync(path.join(publicRoot, "index.html"), "utf8");
const match = html.match(/<script>([\s\S]*?)<\/script>/);
assert(match, "JavaScript do dashboard não encontrado");
assert.match(html, /Frase para comparar/);
assert.doesNotMatch(html, /Proporção matemática <select|id="alpha"|id="audioFusion"/);
assert.match(html,/id="methods"/);
assert.doesNotMatch(html,/id="sentence"/);
const elements = new Map();
function el(id) {
  if (!elements.has(id)) elements.set(id, {
    id, value: id === "phrase" ? "1" : "", textContent: "", innerHTML: "",
    style: {}, hidden: false, attrs: {},
    getAttribute(n){ return this.attrs[n]; },
    setAttribute(n,v){ this.attrs[n] = v; },
    removeAttribute(n){ delete this.attrs[n]; if(n==="src")delete this.src; },
    load(){}, pause(){}, querySelectorAll(){return [];},
  });
  return elements.get(id);
}
const document = { getElementById: el, querySelectorAll(){return [];} };
const ctx = vm.createContext({document,console});
vm.runInContext(match[1],ctx,{timeout:5000});
const firstOption = el("phrase").innerHTML;
assert.match(firstOption,/01 · Oi, turma!/);
assert.match(firstOption,/02 · Hoje eu tenho uma novidade/);
assert.match(firstOption,/07 · Três pratos de trigo/);
assert.match(el("methods").innerHTML,/LERP/);
assert.match(el("methods").innerHTML,/SLERP/);
const htmlFiles = new Set();
for(const group of ["feminino","masculino"]){
  vm.runInContext('pair="'+group+'"; options(); render();',ctx,{timeout:5000});
  assert.equal(el("audioA").src,"pairs/"+group+"/reference_a.wav");
  assert.equal(el("audioB").src,"pairs/"+group+"/reference_b.wav");
  for(let i=1;i<=10;i++){
    el("phrase").value=String(i);
    vm.runInContext('method="codebooks";',ctx,{timeout:5000});
    vm.runInContext("render()",ctx,{timeout:5000});
    const rows=el("comparison").innerHTML;
    assert.match(rows,/data-method="codebooks"/);
    assert.doesNotMatch(rows,/data-method="lerp"|data-method="concat"/,"Métodos não devem ser misturados");
    assert.match(rows,/<audio class="audio fusion" controls/);
    assert.doesNotMatch(rows,/<audio[^>]+src="[^"]*undefined/);
    assert.match(el("available").textContent,/versões? com áudio/);
    const links=[...rows.matchAll(/src="(pairs\/[^"]+\.wav)"/g)].map(m=>m[1]);
    assert.ok(links.length>=1,group+"/"+i+" sem players");
    for(const link of links){
      const decoded=decodeURIComponent(link);
      assert.ok(fs.existsSync(path.join(publicRoot,decoded)),"Player aponta para WAV ausente: "+decoded);
      assert.ok(decoded.includes("pairs/"+group+"/"),"Grupo incorreto: "+decoded);
      htmlFiles.add(decoded);
    }
  }
}
for(const group of ["feminino","masculino"]){
  for(const m of ["concat","lerp","slerp","codebooks"]){
    vm.runInContext('pair="'+group+'"; method="'+m+'"; options(); render();',ctx,{timeout:5000});
    const cards=el("comparison").innerHTML;
    if(cards){
      assert.match(cards,new RegExp('data-method="'+m+'"'));
      assert.ok([...cards.matchAll(/data-method="([a-z]+)"/g)].every(x=>x[1]===m),"Métodos misturados em "+m);
      for(const urlMatch of cards.matchAll(/src="(pairs\/[^\"]+\.wav)"/g)){
        assert.ok(fs.existsSync(path.join(publicRoot,decodeURIComponent(urlMatch[1]))));
      }
    }
  }
}
vm.runInContext('pair="feminino"; method="codebooks"; options(); el("phrase").value="1";render();',ctx,{timeout:5000});
const one=el("comparison").innerHTML;
for(const weight of ["0.25","0.5","0.75","0.875","0.9"])
  assert.ok(one.includes('data-alpha="'+weight+'"'),"Proporção "+weight+" ausente da comparação de Codebooks");
assert.ok(!el("phrase").innerHTML.includes('Oi, turma! Oi, turma!'));
assert.match(el("methodDescription").textContent,/Método oficial de fusão da Central IA/);
vm.runInContext('method="slerp";render();',ctx,{timeout:5000});
assert.match(el("methodDescription").textContent,/Gagueiras e artefatos/);
vm.runInContext('method="lerp";render();',ctx,{timeout:5000});
assert.match(el("methodDescription").textContent,/Gritos e alucinações vocais/);
console.log("OK: seletor de método, frases únicas, proporções lado a lado; "+htmlFiles.size+" WAVs de Codebooks, controles originais e links válidos.");
