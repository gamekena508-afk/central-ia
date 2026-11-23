# App Central IA — padrão de interface para benchmarks

**Manual de operação vigente:** [geração de voz, similaridade ECAPA, reprovação/regeneração e score/ranking de seeds](../docs/GUIA-OPERACIONAL-VOZ-OMNIVOICE-CODEBOOKS-ECAPA-SEEDS.md). As notas históricas abaixo não substituem o guia.

## Operação do app — fluxo da fala e diagnóstico

**Rota:** `POST /api/speech` na Central IA 8877 → [worker OmniVoice](backend/omni_worker.py) na porta 8002 → [Codebooks](backend/fusion_codebooks.py) para a Célia → [seleção de até 4 seeds e gate ECAPA](backend/approved_omnivoice.py) → WAV aprovado. A lógica do [ranking e histórico](backend/seed_intelligence.py) é separada da síntese.

**Gerar e interpretar o resultado** (a partir da raiz `central-ia`):
```powershell
python scripts/gerar_audio.py celia pt "Oi, turma! Vamos testar a voz."
```

`APPROVED` libera um `path` de WAV; `similarity_ecapa` deve ser ≥ **0,60** e `evaluations` informa seed, razão de cada reprovação e duração. Até **4 tentativas**; se nenhuma passar, `NO_APPROVED_AUDIO` e nenhum WAV publicável. A verificação auditiva de pronúncia e artefatos é complementar.

**Auditoria das seeds:** `data/omnivoice/seed-intelligence/**/observations.jsonl` registra cada tentativa; `seed-ranking.json` reúne aprovação, média e estado, enquanto `seed-blocklist.json` guarda bloqueios. Não usar seed fixa na rota oficial da Célia.

**Leia:** [manual operacional, com comandos para medir um WAV](../docs/GUIA-OPERACIONAL-VOZ-OMNIVOICE-CODEBOOKS-ECAPA-SEEDS.md) · [relatório de homologação](../docs/RESULTADO-IMPLEMENTACAO-OMNIVOICE-CODEBOOKS-20261122.md) · [laboratório de fusão](../lab/replicando-fusao-omnivoice/README.md). As seções mais antigas são histórico.

## OmniVoice V3 — geração com seeds adaptativas (implementado no backend)

O Estúdio (`/app/frontend/index.html` e `assets/app.js`) não expõe mais campos de seed fixa nem 32 steps. O backend `app/backend/omni_worker.py` usa `approved_omnivoice.py` e `seed_intelligence.py` para gerar em 10 steps, propor até quatro seeds (nova guiada, melhor ranqueada, alternativa, nova guiada), calcular score ECAPA-TDNN por voz e **publicar WAV somente acima ou igual a 0,60**. A interface apresenta o score vocal, seed efetiva e histórico de tentativas. Sem aprovação, não existe URL de saída pública. O histórico fica em `data/omnivoice/seed-intelligence/`, separado por voz/referência/idioma/tag/versão, com `observations.jsonl`, rankings, bloqueios e backup diário. Arquivos do dataset antigo são apenas histórico; não os reprocessar automaticamente.

**Validação:** `tests/test_omnivoice_seed_gate.py` cobre aprovação/reprovação e limite de quatro tentativas; `node --check app/frontend/assets/app.js`. O worker oficial foi reiniciado e a síntese real da Célia com Codebooks/ECAPA passou na porta 8877 após a quarentena do XTTS; os testes simulados continuam como regressão complementar.


O frontend da Central IA adota um padrão **mobile-first** para HTMLs de benchmark, semelhante ao visual já utilizado nos relatórios desenvolvidos com Claude.

## Modelos locais padrão de similaridade (decisão do usuário, 22/11/2026)

**Para novas medições de similaridade vocal neste PC, priorizar exclusivamente:** **WeSpeaker ResNet34** (`wespeaker-resnet34`) e **ECAPA-TDNN** (`wespeaker-ecapa512`). Não selecionar TitaNet, ReDimNet, CAM++ ou Resemblyzer automaticamente por correlação com XTTS, pois o critério definido combina proximidade numérica à régua XTTS e latência. Esse é um critério operacional escolhido pelo usuário, não demonstração de que os dois encoders sejam universalmente superiores.

**Quarentena externa:** os arquivos ONNX dos modelos TitaNet Small, ReDimNet B2 e CAM++ foram movidos com SHA-256 verificado para `C:\Users\nasci\Documents\_QUARENTENA\similaridade-vocal-encoders-descartados\`. Manifesto com caminhos e hashes no mesmo diretório. Não excluir, redownload automático ou reinstalação sem necessidade explícita. **Exceção pendente:** o peso `resemblyzer/pretrained.pt` permanece no ambiente local porque `gerar_dataset_celia_v2_omni.py`, `gerar_dataset_celia_v2_qwen.py`, `avaliar_celia_piper_n0.py` e `calibrar_locutor_celia_v2.py` ainda dependem dele; removê-lo sem migração quebra esses pipelines. Não usar Resemblyzer como terceira opção para novos benchmarks de similaridade. Migrar as dependências antes de quarentenar o peso remanescente.

**Histórico preservado:** a tabela comparativa original de seis candidatos continua no HTML e nos JSONs de resultados; a decisão altera as ferramentas padrão futuras, não os dados medidos. O script `scripts/benchmark_biometria_celia.py` executa por padrão somente os dois escolhidos e mantém o histórico das demais medições já registradas.

## Nomenclatura obrigatória — título pelo objetivo, não pelo dataset

**Não chamar um benchmark genérico pelo nome da Célia, de outro personagem ou de um projeto somente porque os áudios vieram dele.** A investigação de comparação de encoders deve usar **"Benchmark de Similaridade Vocal — XTTS vs 6 Encoders"** (ou equivalente técnico). Célia V2 é identificada como voz de referência/proveniência das amostras na descrição/metadados, não no título, rota ou pasta. Só incluir personagem/projeto no título se esse for explicitamente o objeto do experimento ou se o usuário assim determinar.

**Antes de exibir na galeria:** validar nome do card, URL, `<title>`, `<h1>`, pasta, README e fonte do gerador. Uma mudança de título não autoriza recalcular, descartar ou sobrescrever dados originais; preservar cópias, hashes e histórico. Vide `../README.md`, seção "Regra obrigatória de nomenclatura: experimento ≠ personagem".

## Regra 1 — comparação por áudio, sem misturar recursos

- No topo da matriz: **áudios/amostras nas colunas** (`Áudio 01`, `Áudio 02`, etc.), com players e estado quando existir.
- Na lateral esquerda: **modelos nas linhas**, com a linha **XTTS/baseline primeiro** quando esse for o modelo de referência.
- Em cada célula de outro modelo: score numérico principal; **diferença para o mesmo áudio do baseline** em linha menor abaixo, com `+` / `−` e quatro casas decimais.
- Não colocar **tempo, RAM, VRAM ou tamanho de pesos** na matriz de similaridade. A primeira coluna é fixa e o restante permite rolagem horizontal no celular.
- Manter scores reais, identificação da amostra e os nomes dos modelos. Não substituir números por correlação agregada.

## Regra 2 — tabela separada de desempenho

Após a matriz de similaridade, acrescentar uma tabela independente de **modelo × recursos**, por exemplo:

| Modelo | Tempo médio (s/áudio) | Pico de RAM (MiB) | RAM adicional (MiB) | Dispositivo |
| --- | ---: | ---: | ---: | --- |
| XTTS (régua) | Não medido | Não medido | Não medido | — |
| Modelo A | 0,0353 s | 606,6 MiB | 568,4 MiB | CPU |

Os números no exemplo são apenas uma demonstração de formato: cada novo experimento deve carregar **seus próprios dados medidos**. Marcar dados ausentes como "Não medido" e explicar se os tempos são médias ou medianas, quais partes da execução foram incluídas, tamanho da amostra, dispositivo, unidades e se a RAM é do processo completo ou só do modelo. A RAM do benchmark de biometria atual é pico RSS amostrado de processos Python isolados.

## Padrão visual e validação

- Conservar tema, tipografia, cards e linguagem visual da galeria de benchmarks existente; tabelas de leitura prioritária antes de rankings.
- Células e cabeçalhos curtos, boa leitura em telas estreitas, coluna de modelos sticky, scroll horizontal nas amostras e áudio tocável no cabeçalho.
- Não alterar WAVs originais, scores medidos, checkpoints ou treino para refazer o HTML.
- Conferir que cada coluna de áudio pertence à mesma amostra em todas as linhas, que deltas usam `modelo - baseline` e que as métricas de RAM/tempo aparecem **somente** na tabela separada.
- Preferir renderização alimentada por JSON/CSV verificados, sem copiar manualmente os números no HTML.

**Benchmark de referência:** `scripts/benchmark_biometria_celia.py` gera `data/experimentos/benchmarks/similaridade-vocal-encoders/index.html`. A rota local é `/api/benchmarks/local/similaridade-vocal-encoders/index.html`. Consulte também `README.md` na raiz.
