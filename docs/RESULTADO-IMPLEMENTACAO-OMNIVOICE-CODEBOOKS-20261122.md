# Resultado de implementação — OmniVoice V2 / Codebooks / ECAPA / Célia V02

Data: 2026-11-22 (hora local do PC). Documento factual; as pendências são expressamente separadas de testes que passaram.

## Implementação concluída no código

- **Central IA**: `app/backend/server.py` encaminha solicitações dos canais `celia` e `celia-serie` para `fusion_pair=celia-blondie`, `fusion_alpha=0.75`, sem aceitar `seed` fixa enviada pelo cliente. Demais canais mantêm OmniVoice normal.
- **OmniVoice**: `app/backend/fusion_codebooks.py` extrai e aplica a técnica de mistura de camadas discretas do laboratório, preservando prompt e RMS de A. Referências devem estar no catálogo de pares e no acervo independente do XTTS.
- **Worker**: `app/backend/omni_worker.py` aceita somente par Célia–Blondie para os canais Célia e proporções autorizadas (0,75 e 0,875). Verifica SHA-256 da referência oficial A, carrega os textos correspondentes e usa OmniVoice com 10 passos.
- **Proteção**: `app/backend/approved_omnivoice.py` usa até quatro seeds adaptativas, filtro ECAPA-TDNN `wespeaker-ecapa512` com limiar operacional 0,60, bloqueio de WAV inválido/reprovado e histórico por fingerprint de referência, versão de configuração, idioma e emoção. Um resultado aprovado encerra a busca.
- **Célia V02**: `src/celia/tts/production_voice.py` foi reapontado para a mesma referência oficial preservada fora da pasta XTTS; o hash original continua idêntico. A rota nativa TTSEngine usa Central IA e ECAPA sem seed fixa.
- **Biometria laboratório**: `lab/replicando-fusao-omnivoice/score.py` delega ao ECAPA, `score_ecapa.py` implementa medição; `lab/voz-celia/gate.py` usa ECAPA/ASR/integridade, sem iniciar avaliador XTTS. Scripts antigos foram copiados para `Documents/_QUARENTENA/xtts-central-ia-20261122/historico-codigo`.
- **Benchmark**: Codebooks oficial e avaliações auditivas por método. 162/162 WAVs Codebooks femininos e 30/30 masculinos agora têm `similarity_ecapa_a/b`. Os antigos `similarity_a/b` ficam rotulados XTTS histórico, sem reinterpretação.
- **Referências**: 931 arquivos, 621.351.411 bytes copiados para `data/referencias-voz/oficiais-xtts-migradas`, verificados individualmente com SHA-256. Manifesto `data/referencias-voz/migracao-xtts-referencias-20261122.json`; cópia em `Documents/_QUARENTENA/xtts-central-ia-20261122/MANIFESTO-REFERENCIAS-PRESERVADAS.json`.

## Evidências de execução

1. Teste GPU via API da Central IA **8878**: `APPROVED`, Codebooks, A75/B25, **10 steps**, **1 tentativa**, ECAPA **0,703671**, WAV verificado.
2. Teste pela CLI real da Célia V02: `APPROVED` na **3ª de até 4 tentativas**; as duas primeiras sementes foram recusadas com ECAPA 0,5601 e 0,5539; a terceira marcou 0,6801 e liberou WAV.
3. Teste pela rota nativa `Celia-v02/src/celia/tts/omnivoice_tts.py` + `generate_audio`: `APPROVED`, 10 steps, 1 tentativa, seed 1513677188, ECAPA **0,638923**, WAV válido, fusão Codebooks.
4. Gate de laboratório: ECAPA **0,64003**, aprovado, sem XTTS.
5. Histórico real do worker criado: `data/omnivoice/seed-intelligence/<fingerprint>/pt-br/neutral/observations.jsonl` com oito registros observados, `seed-ranking.json` e `seed-blocklist.json`.
6. Testes: 3 contratos de fusão/roteamento Central IA, 8 testes de integração Célia V02, 4 testes do gate de seeds, smoke de benchmark e teste de bloqueio XTTS passaram.

**Nota científica**: a aprovação ECAPA não prova qualidade perceptiva de toda fala/fusão; a escuta humana continua critério. O limiar 0,60 é operacional, não calibração final de fusão. 75% A representa fração de camadas discretas, não probabilidade de identidade vocal.

## Corte operacional concluído e verificado

1. Serviço antigo da Central IA 8877 e sua árvore XTTS 8000 foram encerrados; a porta 8000 não está em escuta.
2. A pasta completa do motor foi movida de `central-ia/motores/coqui-tts-server` para `C:\Users\nasci\Documents\_QUARENTENA\xtts-central-ia-20261122\coqui-tts-server`. Verificado: destino existe e origem não existe.
3. 931 arquivos de referência, 621.351.411 bytes, foram preservados em `data/referencias-voz/oficiais-xtts-migradas`, com SHA-256 individual validado e manifesto copiado para a quarentena.
4. Instância de teste 8878 foi encerrada. A Central IA atualizada foi iniciada na porta **8877**, responde `GET /api/health` com `ok`, e a API de motores lista **OmniVoice** como único TTS configurado, sem XTTS.
5. O worker OmniVoice reiniciou na porta **8002** e gerou fala real **pela rota nativa da Célia V02**, agora conectada à porta oficial 8877: **`APPROVED`**, fusão `codebooks`, alpha **0,75**, **10 passos**, **3 tentativas**, seed **845655133**, ECAPA **0,6106624603271484** e arquivo WAV válido.
6. O gate de laboratório ECAPA foi testado independentemente (score 0,64003, aprovado). Os scores das amostras Codebooks foram recalculados em campos ECAPA sem alterar scores históricos XTTS. O histórico real do worker possui **8 avaliações**, ranking e blocklist.

**Estado final:** migração do motor produtivo e quarentena física XTTS **concluídas e validadas por geração real**. Não se afirma homologação auditiva irrestrita de toda fala/seed, nem que todos os scripts históricos de pesquisa que mencionam XTTS foram apagados. Modelos e dados legados foram preservados na quarentena.

