# Central IA

## Célia V2 — geração e treinamento N0 automático (iniciado em 19/11/2026)

**Processos iniciados na máquina:** gerador Qwen3-TTS-12Hz-0.6B-Base (Apache-2.0, português, clonagem da referência Célia V2) e coordenador do fine-tuning Piper. O gerador percorre **exclusivamente roteiros dos 907 textos históricos**; a fila primária contém até 450, buscando 300 aprovados automáticos. Ele grava WAV PCM, hashes, origem, WER do Tagarela, escore de locutor Resemblyzer e razões de rejeição em `data/experimentos/datasets/celia/piper-expressivo-v1-v2/auto-qwen/` e `.../candidates/`.

**Curadoria automática provisória:** WER <= 0,15; cosseno de speaker >= **0,7331** (calibrado em 10 áudios OmniVoice V2 e 10 exemplos Amy, com 9/10 positivos e 0/10 negativos); WAV de 1 a 18 s, sem clipping relevante. A amostra `omni-04` foi um outlier — esse limiar **NÃO representa percentagem de identidade nem substitui audição humana**. As tags emocionais continuam pendentes de verificação acústica: N0 é **neutro**, não ensinar eventos ainda.

**Treinador Piper:** `scripts/treinar_piper_celia_v2_automatico.py` fica ativo no Windows, impede suspensão durante a execução, aguarda encerrar a fila do gerador e exige **150 WAVs aprovados automaticamente / 9 minutos úteis** para montar um conjunto experimental isolado. Split por roteiro: 10% teste separado, restante treino/validação. Áudios são copiados/convertidos para mono 22.050 Hz sem alterar originais. Usa o checkpoint treinável `Hi-Fi TTS 92 Medium .ckpt`, `warmstart_ckpt`, fonemizador `pt-br`, RTX 3060, batch 2, 12 epochs, checkpoints e log sob `auto-qwen/n0-experimental/training/`. O script de treinamento nativo Windows usa `piper-env` e alinhamento Numba para evitar dependência de MSVC/Cython no Windows.

**Teste real do treinador concluído:** `scripts/smoke_piper_celia_v2.py` executou **1 batch de fit em CPU**, com 10 WAVs gerados e `fast_dev_run=true`; Piper informou **784 parâmetros recuperados do Hi-Fi 92** e terminou sem exceções. O teste não cria checkpoint final. **O ciclo N0 de GPU só começará quando o dataset estiver pronto; não afirmar que já está treinando.**

**Uso e direitos:** Qwen3-TTS Base tem pesos Apache-2.0; OmniVoice e XTTS são pesos não comerciais, por isso não são geradores desta nova coleção. O projeto marca esta linhagem como **experimento privado**, pois a cadeia de direitos do arquivo de referência precisa ser confirmada antes de uso monetizado. Avaliação humana e validação comercial continuam necessárias para promover um modelo à produção. Nenhum canal Discord/Minecraft/live foi alterado.

**Acompanhamento sem terminal:**
- `auto-qwen/state.json` — estado da geração, progresso, erros e número de aprovados;
- `auto-qwen/auto-training-state.json` — fila, progresso e estado de treinamento;
- `auto-qwen/n0-experimental/training/train.log` — log do trainer após iniciar;
- `auto-qwen/smoke-piper/run.log` — resultado do teste CPU.
Todos os caminhos são relativos a `data/experimentos/datasets/celia/piper-expressivo-v1-v2/`.

**Retomada**, se a máquina desligar ou um processo falhar (não executar em duplicidade):
`ambientes/celia-omni-win/Scripts/python.exe -u scripts/gerar_dataset_celia_v2_qwen.py --limit 450 --target-approved 300`
e
`ambientes/celia-omni-win/Scripts/python.exe -X utf8 -u scripts/treinar_piper_celia_v2_automatico.py`.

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
