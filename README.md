## Reverb-TTS INT8 — Native V03.1 (15/12/2026)

Novo motor de conversação local da Célia: worker residente em GPU, condicionamento vocal em cache, uma síntese por frase e nenhuma avaliação acústica no caminho crítico. As filas existentes e o OmniVoice para outros perfis foram preservados. Benchmark sequencial: 100/100 WAVs válidos, mediana HTTP 0,545 s, P95 0,613 s, pico CUDA alocado 1.451 MiB. Isso não é homologação auditiva nem comparação ponta a ponta sob carga equivalente. Pesos CC BY-NC 4.0: avaliação não comercial. [Documentação técnica](REVERB-NATIVE.md).

# Central IA

## Guia rápido para operar voz, similaridade e seeds

A Central IA usa **OmniVoice V2 (10 passos)**, **Codebooks** na Célia (referências Célia V2 + Blondie, alpha 0,75), **ECAPA-TDNN / wespeaker-ecapa512** e até **quatro tentativas adaptativas de seeds por fala**. O motor XTTS foi movido à quarentena raiz; suas medições antigas são preservadas como histórico.

**Gerar um WAV** (PowerShell na raiz do projeto):
```powershell
python scripts/gerar_audio.py celia pt "Oi, turma! Uma nova história começou."
```

A resposta contém `status`, `path`, `seed`, `similarity_ecapa`, `steps`, `attempts` e `evaluations`. O gate reprova WAV inválido ou ECAPA abaixo de **0,60**; após até quatro tentativas, retorna `NO_APPROVED_AUDIO` sem liberar áudio. Similaridade é **um filtro**, não aprovação auditiva de dicção, WER ou qualidade de fusão.

**Inspecionar seeds:** os arquivos `observations.jsonl` (tentativas), `seed-ranking.json` (aprovação, média ECAPA e estado) e `seed-blocklist.json` (bloqueios) ficam em `data/omnivoice/seed-intelligence/<fingerprint>/<idioma>/<tag>/`.

```powershell
Get-ChildItem data/omnivoice/seed-intelligence -Recurse -Filter seed-ranking.json |
  ForEach-Object { (Get-Content $_.FullName -Raw | ConvertFrom-Json).items |
    Select-Object seed,evaluations,approval_rate,similarity_mean,state }
```

**Documentação por tarefa:**
- [Manual completo: gerar, medir WAV, reprovar, regenerar, ranking e score](docs/GUIA-OPERACIONAL-VOZ-OMNIVOICE-CODEBOOKS-ECAPA-SEEDS.md)
- [Aplicativo: API, worker, filas de geração e ECAPA](app/README.md)
- [Laboratório: fusão Codebooks, benchmarks A/B, score e WER](lab/replicando-fusao-omnivoice/README.md)
- [Resultado de implementação, testes e quarentena](docs/RESULTADO-IMPLEMENTACAO-OMNIVOICE-CODEBOOKS-20261122.md)
- [Central IA local](http://127.0.0.1:8877/) · [Benchmark de fusão](http://127.0.0.1:8877/assets/benchmarks/replicando-fusao-omnivoice/index.html)

Os trechos históricos abaixo não substituem o procedimento vigente.

## Manual de voz — geração, biometria, reprovação, score e seeds

**[Guia operacional completo](docs/GUIA-OPERACIONAL-VOZ-OMNIVOICE-CODEBOOKS-ECAPA-SEEDS.md)** — comandos de geração, consulta da similaridade ECAPA, critérios de reprovação, regeneração limitada a quatro tentativas, ranking de seeds, logs, reavaliação do benchmark e caminhos da quarentena XTTS. Este é o procedimento vigente; seções históricas abaixo não substituem o guia.


## Migração concluída — OmniVoice Codebooks + ECAPA e XTTS em quarentena (22/11/2026)

**Status operacional confirmado:** Central IA reiniciada na porta **8877**, worker **OmniVoice 8002** ativo, motor XTTS **8000 desligado**. A API de motores lista OmniVoice como único TTS configurado e não mostra XTTS. O diretório `motores/coqui-tts-server` não existe mais: foi movido para `C:\Users\nasci\Documents\_QUARENTENA\xtts-central-ia-20261122\coqui-tts-server`. Nenhum arquivo foi apagado.

**Célia V02 real:** `TTSEngine.generate_audio` gerou e validou WAV através da Central IA **oficial 8877** com fusão **OmniVoice Codebooks**, **10 passos**, até **4 seeds adaptativas**, gate **ECAPA-TDNN `wespeaker-ecapa512`** (corte operacional 0,60). Teste final: `APPROVED` na **3ª tentativa**, seed `845655133`, ECAPA **0,610662**. A primeira geração de teste em 8878 também aprovou, com 0,703671. A comparação auditiva escolheu Codebooks; SLERP e LERP foram reprovados, e concatenação foi inferior.

**Referências e biometria:** 931 arquivos de referência foram copiados para `data/referencias-voz/oficiais-xtts-migradas`, **todos verificados por SHA-256** (621.351.411 bytes). O score oficial de novas fusões utiliza ECAPA; 162/162 WAVs Codebooks femininos e 30/30 masculinos foram avaliados. Scores XTTS antigos permanecem nos JSONs **somente como histórico**. Os scripts XTTS de score/gate antigos foram copiados à quarentena. Seeds reais são persistidas em `data/omnivoice/seed-intelligence`, com 8 registros verificados, ranking e bloqueios.

**Provas e rastreabilidade:** `docs/RESULTADO-IMPLEMENTACAO-OMNIVOICE-CODEBOOKS-20261122.md`; `docs/PLANO-FINAL-OMNIVOICE-CELIA-XTTS-QUARENTENA-20261122.md` é o plano histórico executado. **Limite de confiança:** aprovação ECAPA não substitui a escuta humana; o corte 0,60 para fusão continua operacional/provisório.

---

## Histórico de implantação (já executado) — Plano de integração OmniVoice

> **Atenção:** os parágrafos seguintes registram o estado anterior ao corte. O serviço oficial já foi reiniciado e testado com OmniVoice Codebooks/ECAPA. Para operar, consulte o [manual vigente](docs/GUIA-OPERACIONAL-VOZ-OMNIVOICE-CODEBOOKS-ECAPA-SEEDS.md).

## Plano de integração OmniVoice / Célia V02 — perfil 10 steps com seedmap

**Implementação local instalada em código (testes automatizados aprovados; worker já em execução deve ser reiniciado para carregar):** [plano da Célia V02](../../Celia-v02/docs/arquitetura/PLANO-OMNIVOICE-SEED-MAP-10STEPS-2026-11-22.md). O Central IA será responsável por referência autorizada de cada voz, sugestões adaptativas de seeds (1ª inédita guiada por bons/ruins; 2ª melhor comprovada; até quatro tentativas), OmniVoice **10 steps**, filtro biométrico **ECAPA-TDNN com corte inicial 0,60**, log persistente e retorno de **somente WAV aprovado**. Se não houver áudio aprovado, retornar `NO_APPROVED_AUDIO` sem liberar WAV reprovado. Nunca divulgar dados privados de seed/referência na camada pública.

**Base empírica:** no benchmark `data/experimentos/benchmarks/similaridade-vocal-encoders/`, `mean(ECAPA - XTTS) = -0,093742` em dez áudios extremos; `0,69 - 0,093742 = 0,596258`, arredondado para política inicial **0,60**. Esse número é decisão operacional inicial, **não calibração estatística confiável no limiar**. Distinguir semelhança instantânea (gate) da pontuação aprendida de seeds (ranking). Histórico de 32 steps é um prior separado, não substitui evidência de 10 steps. O trabalhador padrão `app/backend/omni_worker.py` agora impõe 10 steps e gate ECAPA; coletores históricos de datasets ainda possuem execuções de 32 steps e permanecem isolados. A mudança não implica que todo o acervo tenha sido reprocessado.


## Modelos locais padrão de similaridade (decisão do usuário, 22/11/2026)

**Para novas medições de similaridade vocal neste PC, priorizar exclusivamente:** **WeSpeaker ResNet34** (`wespeaker-resnet34`) e **ECAPA-TDNN** (`wespeaker-ecapa512`). Não selecionar TitaNet, ReDimNet, CAM++ ou Resemblyzer automaticamente por correlação com XTTS, pois o critério definido combina proximidade numérica à régua XTTS e latência. Esse é um critério operacional escolhido pelo usuário, não demonstração de que os dois encoders sejam universalmente superiores.

**Quarentena externa:** os arquivos ONNX dos modelos TitaNet Small, ReDimNet B2 e CAM++ foram movidos com SHA-256 verificado para `C:\Users\nasci\Documents\_QUARENTENA\similaridade-vocal-encoders-descartados\`. Manifesto com caminhos e hashes no mesmo diretório. Não excluir, redownload automático ou reinstalação sem necessidade explícita. **Exceção pendente:** o peso `resemblyzer/pretrained.pt` permanece no ambiente local porque `gerar_dataset_celia_v2_omni.py`, `gerar_dataset_celia_v2_qwen.py`, `avaliar_celia_piper_n0.py` e `calibrar_locutor_celia_v2.py` ainda dependem dele; removê-lo sem migração quebra esses pipelines. Não usar Resemblyzer como terceira opção para novos benchmarks de similaridade. Migrar as dependências antes de quarentenar o peso remanescente.

**Histórico preservado:** a tabela comparativa original de seis candidatos continua no HTML e nos JSONs de resultados; a decisão altera as ferramentas padrão futuras, não os dados medidos. O script `scripts/benchmark_biometria_celia.py` executa por padrão somente os dois escolhidos e mantém o histórico das demais medições já registradas.

## Regra obrigatória de nomenclatura: experimento ≠ personagem

**Erro já ocorrido e não repetir:** um teste genérico de comparação de encoders de similaridade vocal foi indevidamente publicado como "Biometria Vocal da Célia" apenas porque a voz de referência e as amostras eram da Célia. A finalidade científica do benchmark não muda de nome conforme o material usado.

**Contrato para todo benchmark novo ou revisado:**

1. Antes de nomear, responder: **qual hipótese, método, métrica ou tecnologia está sendo investigada?** Usar essa resposta no nome, título do HTML, catálogo da galeria, URL e diretório. Exemplos adequados: `Benchmark de Similaridade Vocal — XTTS vs 6 Encoders`, `Comparativo de Latência TTS`, `Benchmark de Fusão de Vozes`.
2. Identificar **separadamente**: `experimento` (objetivo), `modelos avaliados`, `dataset/amostras`, `voz de referência`, `projeto beneficiário`. "Célia V2" deve figurar **como proveniência das amostras**, não como título de experimento genérico.
3. **Exceção:** o nome de um personagem/projeto pode entrar no título apenas quando esse personagem/projeto é o **objeto específico da investigação**, por exemplo, um treinamento exclusivamente da sua voz, ou quando o usuário pedir explicitamente esse nome.
4. Antes de publicar, conferir **consistência entre** nome na galeria, `<title>`, `<h1>`, diretório, rota, README, links e fontes do gerador. Não renomear só o HTML e deixar o app apontando ao diretório antigo.
5. Quando renomear um experimento existente, **preservar WAVs, hashes, manifesto, scores, deltas, métricas e histórico**; nunca reexecutar treinamento ou descartar medições só para trocar um nome. Fazer cópia ou migração controlada sem excluir os originais.
6. Manter a apresentação aprovada: **matriz de similaridade invertida** (áudios nas colunas, modelos nas linhas, baseline e deltas) e **tabela independente** de tempo médio em segundos e pico de RAM, com dados efetivamente medidos. Testar celular e áudio.
7. Para documentação e frontend, **não confundir identificação da fonte dos dados com propriedade do experimento**. Se a estrutura puder ser reutilizada com outra voz, seu título deve permanecer genérico.

**Checklist de publicação:** [ ] nome do objetivo técnico [ ] dados de origem identificados em legenda/metadados [ ] modelo baseline presente [ ] resultados e diferenças conferidos [ ] desempenho separado [ ] nomes/rotas consistentes [ ] mobile e players verificados [ ] dados históricos preservados.

**Exemplo corrigido:** `data/experimentos/benchmarks/similaridade-vocal-encoders/index.html` (nome genérico); as amostras documentadas são da Célia V2, sem tornar o benchmark exclusivo dela.

## Padrão visual obrigatório para benchmarks (mobile-first)

**Preferência de leitura deste projeto:** relatórios HTML no estilo da galeria existente do Claude/Central IA: claros, bonitos, responsivos e com números reais. Evitar voltar ao formato com áudios nas linhas e modelos nas colunas quando a comparação for de vários áudios.

**Separar sempre dois tipos de tabela; não misturar métricas:**

1. **Matriz de qualidade/similaridade:** áudios/testes nas **colunas superiores**, modelos nas **linhas à esquerda**. Modelo de referência/baseline (ex.: XTTS) deve ser a **primeira linha** com seus scores reais. Cada resultado dos demais modelos traz seu score e, logo abaixo, `Δ = score do modelo − score da referência` com sinal `+` ou `−` e quatro casas decimais. Player/identificador e status do áudio no cabeçalho. A primeira coluna de modelos deve permanecer visível ao rolar no celular. Não usar scores de encoders diferentes como probabilidades comparáveis nem afirmar que diferença numérica mais próxima de zero implica melhor biometria.
2. **Tabela separada de desempenho/recursos:** **uma linha por modelo**, colunas como `Modelo | Tempo médio por inferência (s) | Pico RAM (MiB) | RAM adicional (MiB) | Dispositivo`. Exibir segundos (`0,0353 s`), com unidades, definição do tempo (média ou mediana), número de medições, CPU/GPU, e especificar que pico RSS/working set inclui processo inteiro. Medições ausentes devem aparecer como **Não medido**, nunca estimativas inventadas.

**Estética e uso no celular:** layout invertido da matriz, nomes e cabeçalho claros, tabela horizontalmente rolável, primeira coluna fixa, players em cada cabeçalho, tema claro/escuro harmonizado com Central IA, espaçamento limpo, sem cabeçalhos extensos ocultando números. Resumos/rankings podem aparecer **depois** das tabelas, não substituí-las.

**Fonte de referência implementada:** `scripts/benchmark_biometria_celia.py` → `data/experimentos/benchmarks/similaridade-vocal-encoders/index.html`; dados `manifest.json`, `results.json` e `ram_measurements.json`. Consulte também `app/README.md` para o contrato visual da interface. Antes de entregar um novo benchmark, validar contagem de modelos, áudios, scores, diferenças, players, colunas e responsividade.


## Execução vigente — OmniVoice oficial V2 → Piper Hi-Fi 92 (19/11/2026)

**Ativo neste PC:** `scripts/gerar_dataset_celia_v2_omni.py --limit 450 --target 300` usa **somente os roteiros já existentes** e o modelo local `k2-fsa/OmniVoice` com referência `celia-oficial-v2.wav` (SHA-256 fixo). A geração salva WAVs PCM 24 kHz, hashes e QA em `data/experimentos/datasets/celia/piper-expressivo-v1-v2/auto-omni/`. O avaliador verifica **WER Tagarela PT-BR <= 0,15**, cosseno de speaker **>= 0,7331**, duração e clipping. O limiar vem de um pequeno benchmark de 10 falas V2 e 10 falas de outra voz; é um filtro preliminar, não uma aprovação humana.

**Coordenador ativo:** `scripts/treinar_piper_celia_v2_omni.py`, **separado do Qwen**, exige ao menos 150 WAVs OmniVoice em QA_PASS e 540 segundos úteis, espera a geração terminar, converte para 22050 Hz mono, separa test set por roteiro e executa N0 privado a partir do checkpoint **Hi-Fi TTS 92 Medium (.ckpt)**, batch 2, 12 épocas. Corrigido o erro de otimização manual do Lightning: `accumulate_grad_batches=1`. O modelo de produção **não será alterado automaticamente**.

**Evidência de funcionamento:** piloto OmniVoice V2 com WER Tagarela 0,00 e cosseno Resemblyzer 0,87061; teste do Piper com 10 WAVs OmniVoice de verdade e 1 batch em CPU **concluiu** (`scripts/smoke_piper_celia_v2_omni.py`), recuperando 784 parâmetros do Hi-Fi 92. Isso prova que o pipeline pode executar um batch, mas **não** representa treino final pronto. Em execução: `auto-omni/state.json` e `auto-omni/auto-training-state.json`. Quando começar o treino GPU: `auto-omni/n0-experimental/training/train.log`.

**Escopo:** uso privado experimental; o N0 aprende primeiro dicção e identidade V2. Emoções e eventos E/S continuam para curadoria posterior, nunca declarar que uma tag foi aprendida só porque o WAV existe. A avaliação humana e a verificação de direitos continuam antes de publicação/monetização. Não baixa o dataset inglês Hi-Fi inteiro nem mistura amostras Qwen com OmniVoice. Se o PC dormir/desligar, os processos deixam de avançar.

## Histórico anterior — Qwen3-TTS (geração concluída; treino não concluído)

**Processos anteriores, encerrados:** o gerador Qwen3-TTS-12Hz-0.6B-Base produziu 300 WAVs de QA automático. O coordenador anterior tentou iniciar o N0, mas parou na validação do Lightning porque `accumulate_grad_batches=4` era incompatível com a otimização manual. Esse acervo fica preservado em pasta separada e **não é usado no treino OmniVoice atual**. O gerador percorre **exclusivamente roteiros dos 907 textos históricos**; a fila primária contém até 450, buscando 300 aprovados automáticos. Ele grava WAV PCM, hashes, origem, WER do Tagarela, escore de locutor Resemblyzer e razões de rejeição em `data/experimentos/datasets/celia/piper-expressivo-v1-v2/auto-qwen/` e `.../candidates/`.

**Curadoria automática provisória:** WER <= 0,15; cosseno de speaker >= **0,7331** (calibrado em 10 áudios OmniVoice V2 e 10 exemplos Amy, com 9/10 positivos e 0/10 negativos); WAV de 1 a 18 s, sem clipping relevante. A amostra `omni-04` foi um outlier — esse limiar **NÃO representa percentagem de identidade nem substitui audição humana**. As tags emocionais continuam pendentes de verificação acústica: N0 é **neutro**, não ensinar eventos ainda.

**Treinador Piper anterior:** `scripts/treinar_piper_celia_v2_automatico.py` foi executado e encerrou por erro de configuração. Seu projeto previa impedir a suspensão enquanto aguardava o gerador e exige **150 WAVs aprovados automaticamente / 9 minutos úteis** para montar um conjunto experimental isolado. Split por roteiro: 10% teste separado, restante treino/validação. Áudios são copiados/convertidos para mono 22.050 Hz sem alterar originais. Usa o checkpoint treinável `Hi-Fi TTS 92 Medium .ckpt`, `warmstart_ckpt`, fonemizador `pt-br`, RTX 3060, batch 2, 12 epochs, checkpoints e log sob `auto-qwen/n0-experimental/training/`. O script de treinamento nativo Windows usa `piper-env` e alinhamento Numba para evitar dependência de MSVC/Cython no Windows.

**Teste real do treinador concluído:** `scripts/smoke_piper_celia_v2.py` executou **1 batch de fit em CPU**, com 10 WAVs gerados e `fast_dev_run=true`; Piper informou **784 parâmetros recuperados do Hi-Fi 92** e terminou sem exceções. O teste não cria checkpoint final. **O ciclo N0 de GPU só começará quando o dataset estiver pronto; não afirmar que já está treinando.**

**Uso e direitos:** Qwen3-TTS Base foi usado apenas no histórico anterior (pesos Apache-2.0). O **OmniVoice oficial é o professor do corpus atual**, estritamente para experimento local não comercial; a restrição dos pesos não bloqueia este teste privado. O projeto marca esta linhagem como **experimento privado**, pois a cadeia de direitos do arquivo de referência precisa ser confirmada antes de uso monetizado. Avaliação humana e validação comercial continuam necessárias para promover um modelo à produção. Nenhum canal Discord/Minecraft/live foi alterado.

**Arquivos do histórico Qwen (não confundir com execução atual):**
- `auto-qwen/state.json` — estado da geração, progresso, erros e número de aprovados;
- `auto-qwen/auto-training-state.json` — fila, progresso e estado de treinamento;
- `auto-qwen/n0-experimental/training/train.log` — log do trainer após iniciar;
- `auto-qwen/smoke-piper/run.log` — resultado do teste CPU.
Todos os caminhos são relativos a `data/experimentos/datasets/celia/piper-expressivo-v1-v2/`.

**Não retomar automaticamente o experimento Qwen.** Para retomar o ciclo OmniVoice (somente após verificar que não há processo duplicado): `ambientes/celia-omni-win/Scripts/python.exe -X utf8 -u scripts/gerar_dataset_celia_v2_omni.py --limit 450 --target 300` e `ambientes/celia-omni-win/Scripts/python.exe -X utf8 -u scripts/treinar_piper_celia_v2_omni.py`.

## Curadoria Célia V2 — implementação local (19/11/2026)

Interface responsiva em **http://127.0.0.1:18766/**, aberta no Edge deste Windows. A aplicação usa exclusivamente os dados já auditados: **907 roteiros existentes, 23 gravações OmniVoice V2 de benchmark e nenhum candidato KEEP de treino**. A referência V2 é reproduzida ao lado do áudio avaliado. As decisões *Aprovar / Revisar / Marcar para regerar / Rejeitar*, notas humanas de dicção, semelhança e emoção são gravadas em `data/experimentos/datasets/celia/piper-expressivo-v1-v2/review/decisions.jsonl` (append-only, local). Aprovar TEXTO não aprova áudio antigo; benchmark não vira treino.

Comandos Windows, na raiz do projeto:

- `python scripts/curadoria_celia_v2.py serve --port 18766` — interface local (somente 127.0.0.1).
- `python scripts/curadoria_celia_v2.py status` — indicadores dos três catálogos.
- `python scripts/curadoria_celia_v2.py preflight --stage N0` — gates do treino; saída 2 indica bloqueio normal.
- `python scripts/curadoria_celia_v2.py export --stage N0` — conversão de cópias WAV V2 e export de manifestos **somente se todos os gates passarem**; NÃO inicia GPU.
- `python -m unittest discover -s tests -p test_curadoria_celia_v2.py -v` — regressão.
- `node tests/smoke_curadoria_celia_v2.cjs` — teste de navegador em 390/768/1440 px com Playwright-core do ambiente local.

**Situação da execução:** 6 testes de Python aprovados, 3 viewports em teste real sem overflow e com controles funcionais; serviço HTTP respondeu 907/23/0 e gate N0 bloqueado. Não foi instalado modelo de *speaker embedding* validado; a semelhança numérica automática permanece **não medida**, e a escala 1–5 na interface é **nota humana**. WER/CER provêm apenas do benchmark Tagarela anterior. Não houve síntese nem fine-tuning, substituição da voz em produção ou aprovação automática de direitos. O projeto não usa o corpus integral inglês Hi-Fi TTS 92.

O código e os testes estão em `scripts/curadoria_celia_v2.py`, `app/frontend/curadoria-celia-v2.html` e `tests/`. A documentação de ciclos, métricas e bloqueios continua em `docs/plano/PLANO-CURADORIA-DATASET-CELIA-V2-PIPER-EXPRESSIVO-V1-2026-11-18.md`. A auditoria base está em `data/experimentos/datasets/celia/piper-expressivo-v1-v2/auditoria-20261119/`. O serviço depende do computador ligado, e não continua em suspensão.


Painel local para geração de fala com OmniVoice e ferramentas de áudio com XTTS. As funções incluem referências de voz, fusão, biometria, importação, conversão e download de mídia.

## Iniciar no Windows

Use Python 3.11 ou posterior. Na raiz deste repositório, execute:

```powershell
python app/backend/server.py
```

Abra a [Central IA](http://127.0.0.1:8877/). O painel inicia sem carregar modelos.

- **Gerar fala** usa OmniVoice. Escolha a voz e, se desejar, ajuste velocidade, semente, passos e intensidade da orientação.
- **Ferramentas de voz** reúne as funções do XTTS. A tela oferece **Ligar XTTS** quando o motor está desligado.
- **Configurações** permite indicar executáveis, diretórios de trabalho, portas e modelos instalados no computador.

O repositório contém o painel e o código de integração. A síntese OmniVoice com os perfis da instalação original requer o catálogo e as referências de voz locais. As ferramentas do XTTS requerem uma instalação compatível com as rotas usadas em `app/frontend/assets/xtts-tools.js`. Os motores, pesos, vozes e catálogos são instalados e administrados separadamente, de acordo com suas licenças.

## Dados locais

O servidor da Central escuta em `127.0.0.1`. Dados, credenciais de acesso à API, arquivos de configuração e saídas são criados sob `data/`. Use este painel em um ambiente local confiável.

## Acoustic V03 experimental voice evaluator
Two CPU components: acoustic feature extraction and a linear classifier. The Célia profile requires a separately provisioned private model and explicitly authorized local policy; missing files fail closed, with no ECAPA fallback. Other profiles retain their existing gate. Replay balanced accuracy 71.2%, worker P95 22.1 ms; experimental, not biometric identity or independent qualification. See the public Célia documentation. No private datasets or learned coefficients are distributed here.
