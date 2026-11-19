# Central IA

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
