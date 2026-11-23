# Guia operacional de voz — Central IA e Célia V02

**Estado testado em 22–23/11/2026:** OmniVoice V2, fusão Codebooks, validação ECAPA-TDNN, sementes adaptativas. XTTS foi transferido à quarentena raiz. Este documento distingue utilização, medição e curadoria.

## 1. Como gerar uma voz

Pré-requisito: Central IA em `http://127.0.0.1:8877`. O serviço chama automaticamente o worker OmniVoice na porta 8002 quando necessário. No PowerShell, a partir de `C:\Users\nasci\Documents\Projetos\central-ia`:

```powershell
python scripts/gerar_audio.py celia pt "Oi, turma! Hoje vou contar uma novidade."
```

Para outro canal configurado, alterar `celia` e `pt` (ex.: `kena pt`). O endpoint é `POST http://127.0.0.1:8877/api/speech`. O cliente de produção da Célia V02 é `src/celia/tts/omnivoice_tts.py::TTSEngine.generate_audio`, que chama a Central IA via `scripts/gerar_audio.py`.

**Contrato atual Célia:** `channel=celia` (ou `celia-serie`), `language=pt`, `text`. A Central IA aplica **Codebooks** com duas referências autorizadas (`celia-blondie`), `fusion_alpha=0.75` (75% A / 25% B em camadas discretas), 10 passos e seeds escolhidas pelo servidor. Não enviar seed fixa: ela é ignorada/removida na rota Célia. Outros canais usam síntese OmniVoice convencional, salvo integração específica.

Exemplo de resposta bem-sucedida:

```json
{
  "status": "APPROVED",
  "engine": "omnivoice",
  "fusion_method": "codebooks",
  "fusion_alpha": 0.75,
  "steps": 10,
  "attempts": 3,
  "seed": 845655133,
  "similarity_ecapa": 0.610662,
  "threshold": 0.6,
  "path": "CAMINHO_LOCAL_DO_WAV"
}
```

Os valores acima são de **um teste real**, não constantes garantidas. O campo `path` da resposta identifica o arquivo efetivamente produzido. Se o retorno for `NO_APPROVED_AUDIO`, não existe WAV aprovado: não publicar nem reproduzir um áudio reprovado.

## 2. Como saber se a voz é similar e como reprovar

O avaliador ativo é **WeSpeaker ECAPA-TDNN**, modelo `wespeaker-ecapa512`. Ele transforma referência e voz gerada em vetores e calcula similaridade cosseno. O gate operacional da fala usa **`THRESHOLD=0.60`** em `app/backend/seed_intelligence.py`. A saída é aprovada somente se o áudio também passar pela checagem básica de integridade (duração mínima, amostras finitas, volume não silencioso, clipping). Abaixo de **0,60**, reprovar e tentar outra seed. Quatro reprovações: `NO_APPROVED_AUDIO`, **sem publicar WAV**.

**Atenção:** 0,60 é valor experimental inicial; não quer dizer “60% de identidade”. Similaridade não detecta necessariamente gritos, gagueiras, pronúncia errada ou fusão imperceptível. Ouvir o resultado e, nos laboratórios, conferir WER/ASR (Tagarela), clipping e F0. Para Codebooks, verificar similaridade **com A e B**, e comparar ao controle A puro; ECAPA alto com A sozinho não comprova mistura boa.

Para medir um WAV isolado contra a referência oficial da Célia (não modifica arquivos):

```powershell
$env:PYTHONPATH = (Resolve-Path app/backend).Path
@'
from pathlib import Path
import soundfile as sf
from seed_intelligence import SimilarityGate, THRESHOLD
reference = Path("data/referencias-voz/oficiais-xtts-migradas/celia-oficial-v2.wav")
wav = Path(r"CAMINHO_DO_AUDIO.wav")
samples, rate = sf.read(wav, dtype="float32", always_2d=True)
score = SimilarityGate().evaluate(reference, samples.mean(axis=1), rate)
print({"similaridade_ecapa": round(score, 4), "passa_limiar": score >= THRESHOLD, "limiar": THRESHOLD})
'@ | .\ambientes\celia-omni-win\Scripts\python.exe -
```

Substituir `CAMINHO_DO_AUDIO.wav` por um WAV local real. Essa medição avulsa é **só biometria**; não substitui o gate completo de produção nem validação auditiva.

## 3. Como funciona o score e o ranking de seeds

Arquivos-fonte: `app/backend/approved_omnivoice.py` e `app/backend/seed_intelligence.py`. Para cada fala:

1. O `SeedMap` prepara até quatro candidatos, nesta ordem: `explore_guided`, melhor conhecido (`top1` ou calibração), alternativa (`top2` ou exploração), `explore_guided`.
2. Cada seed gera um WAV candidato com **10 passos**. O sistema mede `similarity_ecapa`, tempo de síntese, tempo de biometria, motivo de reprovação e registra se passou.
3. Ao primeiro candidato aprovado, encerra. Em falhas, tenta os restantes até o máximo de **4 tentativas por fala**, não quatro regenerações adicionais.
4. `observations.jsonl` registra tentativas individuais; `seed-ranking.json` agrega por seed (avaliações, aprovações, taxa, média ECAPA, estado); `seed-blocklist.json` registra seeds bloqueadas.
5. Após **8 avaliações distintas**, uma seed pode receber estado `RANKED` ou `BLOCKED`. Bloqueio: taxa de aprovação **menor que 50%** com pelo menos oito avaliações. Antes disso, o estado é `CALIBRATING`. Um score ECAPA isolado alto não transforma automaticamente a seed em “boa para tudo”.

**Pasta de histórico (não apagar):**

```text
data/omnivoice/seed-intelligence/<fingerprint-da-voz-e-config>/<idioma>/<tag>/
    observations.jsonl
    seed-ranking.json
    seed-blocklist.json
    backups/observations-before-AAAAMMDD.jsonl
```

Para listar os rankings e o registro mais recente (PowerShell, na raiz Central IA):

```powershell
Get-ChildItem "data/omnivoice/seed-intelligence" -Recurse -Filter "seed-ranking.json" | ForEach-Object {
  Write-Host $_.FullName
  (Get-Content $_.FullName -Raw | ConvertFrom-Json).items |
    Select-Object -First 15 seed,evaluations,approved,approval_rate,similarity_mean,state |
    Format-Table -AutoSize
}
Get-ChildItem "data/omnivoice/seed-intelligence" -Recurse -Filter "observations.jsonl" |
  ForEach-Object { Get-Content $_.FullName -Tail 10 }
```

Cada fingerprint agrupa **referência + configuração**, e os subdiretórios separam idioma e emoção. Não misturar scores de versões distintas, nem usar dados históricos de 32 passos como prova de que uma seed é aprovada com 10 passos. O ranking é heurístico e depende de amostras suficientes.

## 4. Como pontuar todas as fusões do benchmark

O benchmark preserva as métricas XTTS **antigas** (`metrics.similarity_a/b`), mas novas medições usam ECAPA nos campos `metrics.similarity_ecapa_a/b`.

Prévia sem gravação:

```powershell
.\ambientes\celia-omni-win\Scripts\python.exe lab/replicando-fusao-omnivoice/score.py --pair feminino --method codebooks --limit 3
```

Gravar somente scores ECAPA ainda ausentes, sem sobrescrever histórico XTTS:

```powershell
.\ambientes\celia-omni-win\Scripts\python.exe lab/replicando-fusao-omnivoice/score.py --pair feminino --method codebooks --run
.\ambientes\celia-omni-win\Scripts\python.exe lab/replicando-fusao-omnivoice/score.py --pair masculino --method codebooks --run
python lab/replicando-fusao-omnivoice/build_dashboard.py
```

O dashboard está em `http://127.0.0.1:8877/assets/benchmarks/replicando-fusao-omnivoice/index.html`. O status histórico `female_gate` do benchmark usa filtros anteriores; não reinterpretá-lo automaticamente como gate ECAPA. Para uma nova rodada de geração, `runner.py` usa Codebooks como método padrão e os alphas discretos aprovados; as outras técnicas são apenas comparadores experimentais.

## 5. Como gerar ou regenerar uma fala reprovada

Repita a mesma solicitação de geração. A seleção `SeedMap.proposals` evita, quando possível, repetir na mesma frase uma seed anteriormente usada e aplica ranking/blacklist; não promete sucesso e nunca envia o áudio reprovado como se fosse aprovado. O número máximo é **4 candidatos por requisição**. A aplicação que chama o TTS deve tratar `NO_APPROVED_AUDIO` e evitar um laço ilimitado de novas requisições.

Se uma voz tiver score ≥0,60 e soar ruim, **não publique por causa do score**: marque para escuta/curadoria, investigue seed, transcrição, alpha, clipping e WER. A aprovação biométrica é necessária na política atual, não suficiente para homologação auditiva. Registrar a observação auditiva separadamente dos logs de ECAPA.

## 6. Quarentena e dependências

XTTS retirado do serviço ativo e movido para:

```text
C:\Users\nasci\Documents\_QUARENTENA\xtts-central-ia-20261122\coqui-tts-server
```

As 931 referências continuam ativas e idênticas por SHA-256 em `data/referencias-voz/oficiais-xtts-migradas`, com manifesto `data/referencias-voz/migracao-xtts-referencias-20261122.json`. Não apagar o histórico antigo; resultados XTTS devem continuar identificados como históricos, não como medições ECAPA.

## 7. Diagnóstico rápido

```powershell
Invoke-RestMethod http://127.0.0.1:8877/api/health
Invoke-RestMethod http://127.0.0.1:8002/health
Invoke-RestMethod http://127.0.0.1:8877/api/engines
```

O motor OmniVoice pode estar desligado até receber uma solicitação; a Central IA deve estar em 8877. O score da fala, seed efetiva e a lista de tentativas aparecem no JSON de resposta e nos manifestos `*.run.json` da Célia. Ver os resultados detalhados em `docs/RESULTADO-IMPLEMENTACAO-OMNIVOICE-CODEBOOKS-20261122.md`.

**Escopo:** este é o fluxo ativo de geração e biometria. Alguns scripts antigos de análise de arquivos/datasets ainda podem conter nomes XTTS históricos; não reutilizá-los como procedimento atual.
