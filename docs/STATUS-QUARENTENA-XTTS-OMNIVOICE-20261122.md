# Estado verificado — XTTS / OmniVoice e quarentena raiz

## ATUALIZAÇÃO FINAL — 22/11/2026

**Execução concluída:** XTTS em quarentena raiz, referência oficial preservada com hashes, Central IA 8877 e OmniVoice 8002 ativos, worker Codebooks + ECAPA aprovado em geração nativa real da Célia (10 passos, 3 tentativas, score 0,610662). As etapas abaixo documentam o planejamento e o estado *anterior* ao corte; a prova final está em `docs/RESULTADO-IMPLEMENTACAO-OMNIVOICE-CODEBOOKS-20261122.md`.

Data: 2026-11-22, após auditoria do PC.

## Resultado verificado, não promessa

- XTTS **ainda NÃO foi movimentado** à quarentena raiz. Origem: `motores/coqui-tts-server`. Destino pretendido: `C:\Users\nasci\Documents\_QUARENTENA\xtts-central-ia-20261122` (a confirmar antes da movimentação).
- O processo XTTS já estava **ligado na porta 8000**, com `/health` respondendo 200 e indicando `engine_loaded=true`. Não foi encerrado à força nem realocado enquanto ativo.
- A primeira checagem usou `/health` na Central IA (8877) e obteve 404, que **não significa serviço parado**. Checagem corrigida: `GET /` e `GET /api/engines` responderam **200** na porta **8877**. O serviço ativo era o processo legado **PID 44288**, que ainda expunha **XTTS `kind=xtts`, ligado, owner=central, PID 12056**, conforme resposta real da API. A alteração de `runtime.py` **não foi carregada nesse processo**; exige reinício coordenado. Worker OmniVoice **8002 não estava escutando**. Não houve teste ponta a ponta de geração do OmniVoice. Uma tentativa de iniciar servidor duplicado foi imediatamente encerrada pela ponte; servidor original preservado.
- `app/backend/runtime.py` foi alterado **em disco**: entrada do XTTS classificada como `kind="retired"`, `configured=false` e `EngineManager.start("xtts")` rejeita início. O OmniVoice continua motor TTS configurável. **No servidor já existente, ainda não aplicado**, pois o processo não foi reiniciado.
- `tests/test_xtts_retired_runtime.py` passou. Passaram também `tests/test_omnivoice_fusion_lab.py` e a checagem JS de interface.
- `tests/test_omnivoice_seed_gate.py` passou **4/4 testes** no ambiente Python OmniVoice, incluindo quatro falhas sem WAV público e aprovação da segunda tentativa.
- `app/backend/approved_omnivoice.py`: geração OmniVoice V2, 10 passos; proposta adaptativa de seeds e **até 4 tentativas**; gate ECAPA `wespeaker-ecapa512`, limiar inicial **0.60**; retorno `NO_APPROVED_AUDIO` quando nenhuma seed aprova. Limite é por requisição de fala, não cota global.
- A fusão Codebooks está no `lab/replicando-fusao-omnivoice/runner.py` como **padrão**, mas o worker `omni_worker.py` ainda recebe uma única referência e **não usa fusão Codebooks de duas referências**: implementação de produção pendente.
- No caminho `data/omnivoice/seed-intelligence` **não há ainda histórico persistido de execuções do worker**. Isso não invalida o código de registro; significa que ranking real de produção não foi verificado. Ranking/observações existem quando a rotina executa, agrupados por fingerprint de referência + configuração + voz, idioma e emoção.
- Historicamente o benchmark mantém 417 amostras femininas e 120 masculinas; não confundir esses scores de laboratório com logs de seeds do worker em produção.

## Bloqueios exatos para quarentena física

- O diretório `motores/coqui-tts-server/reference_voices` guarda **931 arquivos (~592,6 MiB)** incluindo WAVs oficiais necessários ao OmniVoice. Deve ser separado do código XTTS antes do deslocamento.
- Pelo menos **19 ocorrências em scripts do projeto** ainda referenciam caminhos dentro de `coqui-tts-server/reference_voices`. Migrar catálogos, referências, hashes e caminhos absolutos dos manifestos preservando compatibilidade antes de mover a origem.
- Há um processo do motor antigo ativo. A interrupção/fechamento e movimentação da pasta exigem confirmação específica do operador da estação pela política da ponte local.
- Não deletar arquivos, não migrar pasta inteira com referências ativas, não declarar quarentena concluída até ter origem/destino e hashes verificados.

## Passos restantes (executar com aprovação da mudança de arquivos/serviço)

1. Copiar e verificar hashes das referências ativas para local independente do XTTS (incluindo Célia V2, Blondie, Julian, Lucas e demais vozes catalogadas).
2. Reapontar os consumidores e manifests; testar o worker OmniVoice e o dashboard no novo local, com rollback por configuração.
3. Obter autorização de encerramento do serviço XTTS ativo em 8000, parar somente o processo correto e verificar a porta.
4. Mover o pacote XTTS a `Documents/_QUARENTENA/` mediante confirmação da operação; escrever manifest de caminhos e hashes e verificar ausência no local original.
5. Iniciar Central IA e worker OmniVoice, executar `GET /health`, teste de síntese real e gate ECAPA; confirmar que não há rota TTS usando XTTS.
6. Integrar a fusão Codebooks de duas referências no worker, homologar com testes e escuta, preservar rollback para OmniVoice de uma referência.

**Status inequívoco:** bloqueio da inicialização XTTS implementado **no código em disco** e testado isoladamente. **Servidor ativo ainda usa configuração antiga**, com XTTS carregado; precisa de parada/reinício coordenado mediante aprovação. Quarentena física e teste ponta a ponta OmniVoice ainda não concluídos.
