# Central IA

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
