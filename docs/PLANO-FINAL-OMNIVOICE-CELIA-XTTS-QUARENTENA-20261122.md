# Plano final de migração — Célia V02 + Central IA → OmniVoice exclusivo, Codebooks e XTTS na quarentena raiz

## ATUALIZAÇÃO FINAL — 22/11/2026

**Execução concluída:** XTTS em quarentena raiz, referência oficial preservada com hashes, Central IA 8877 e OmniVoice 8002 ativos, worker Codebooks + ECAPA aprovado em geração nativa real da Célia (10 passos, 3 tentativas, score 0,610662). As etapas abaixo documentam o planejamento e o estado *anterior* ao corte; a prova final está em `docs/RESULTADO-IMPLEMENTACAO-OMNIVOICE-CODEBOOKS-20261122.md`.

Data da inspeção: 2026-11-22. Este documento é um **plano operacional**, não uma declaração de implementação concluída.

## Resultado exigido

1. **OmniVoice V2** é o único motor TTS ativo na Central IA e na geração oficial da Célia V02, configurado em **10 passos**, sem seed fixa.
2. **Codebooks** é a técnica padrão de **fusão de duas referências**; LERP, SLERP e concatenação permanecem só no benchmark, rotulados pelos resultados de escuta.
3. **ECAPA-TDNN / WeSpeaker ECAPA512** assume similaridade/gate; as métricas XTTS antigas permanecem históricas com rótulo correto. WeSpeaker ResNet34 pode servir como segundo comparador, sem alterar escalas nem gates por aproximação.
4. O mecanismo de sementes tenta **no máximo quatro candidatos por fala**, em ordem: exploração nova guiada, melhor já conhecida, alternativa, exploração nova guiada. Cada uma recebe score ECAPA, motivo e latência. Uma aprovação encerra as tentativas; quatro reprovações retornam `NO_APPROVED_AUDIO`, sem WAV público.
5. O XTTS, com os assets próprios e a instalação, é movido para a **quarentena raiz** `C:\Users\nasci\Documents\_QUARENTENA\`, com manifesto de hashes e reversão segura. **Áudios de referência compartilhados** deixam de morar dentro do motor antes do deslocamento.
6. Célia V02, Central IA e benchmark continuam tocando e gerando áudio depois do desligamento XTTS; nenhum import, arquivo ou endpoint ativo depende mais dele.

## Estado verificado no código

| Componente | Evidência | Status |
|---|---|---|
| Central IA `app/backend/approved_omnivoice.py` | `model.generate` OmniVoice, `num_step=10`, ECAPA, até quatro seeds, bloqueio sem aprovação | Implementado; testes simulados de gates passaram |
| Central IA `app/backend/seed_intelligence.py` | `MAX_ATTEMPTS=4`, `THRESHOLD=0.60`, `SpeakerEmbedder('wespeaker-ecapa512')`, `observations.jsonl`, ranking e blocklist | Código implementado; **sem histórico real de worker** no diretório esperado na auditoria |
| Célia `src/celia/tts/production_voice.py` | `GENERATION_OPTIONS.num_step=10`, perfil oficial sem seed | Implementado em código |
| Célia `src/celia/tts/omnivoice_tts.py` | Rota de produção chama `_central_client().generate('celia','pt', ...,num_step=10)`, verifica ECAPA e WAV. Também contém código legado com seeds 7314 e passos 32 | Integração escrita; **auditar se todas as entradas de fala usam a rota aprovada** |
| Célia `tools/central_ia_v3_cli.py` | Pedido para `/api/speech` sem seed e valida retorno `steps=10`/ECAPA ≥ 0.60 | Implementado; testes mockados existentes |
| Benchmark `lab/replicando-fusao-omnivoice/runner.py` | Codebooks com OmniVoice, default Codebooks 75% e 87,5% A | Implementado no laboratório |
| Worker `app/backend/omni_worker.py` | Síntese OmniVoice de **uma referência**, sem contrato de duas refs | **Fusão Codebooks ainda não migrada** |
| Biométrica `lab/replicando-fusao-omnivoice/score.py` | Usa `XTTS ResNetSpeakerEncoder` | Legado a migrar |
| Biométrica `lab/replicando-fusao-omnivoice/score_ecapa.py` | Código novo que mede ECAPA em campos separados, testado em uma amostra sem gravar | Parcial; faltam processamento completo e conexão ao dashboard |
| Runtime `app/backend/runtime.py` | `kind='retired'` bloqueia novos starts XTTS | Em disco e testado; **Central IA atualmente aberta não recarregou** |
| Serviço de áudio antigo | XTTS ainda servia na porta 8000, worker OmniVoice 8002 não estava escutando na última checagem | **Migração operacional NÃO concluída** |

## Ordem exata de execução

### 1. Congelar e auditar todas as rotas de TTS da Célia (P0)
- Traçar de fato as entradas Discord, chat, gravação, jogos, stream e CLI até `TTSEngine.generate_audio` e o endpoint Central IA.
- Verificar se presets legados com `seed=7314` ou `num_step=32` ainda podem entrar na produção; **bloquear a rota** ou separá-la explicitamente como experimento sem tocar no perfil oficial.
- Testar Célia com seed variável ao longo de várias falas, sem repetir a mesma seed por configuração e sem aceitar campos `seed` enviados pelo cliente.
- Preservar a hierarquia de filas Discord > Jogo > Chat e os TTL existentes; a mudança TTS não pode reordenar o áudio.

### 2. Migrar arquivos de referência para pasta independente do XTTS (P0)
- Inventariar o conteúdo de `motores/coqui-tts-server` sem excluir nada.
- `reference_voices` contém **931 arquivos (~592,6 MiB)** e são referenciados por pelo menos 19 ocorrências no código da Central IA; Célia V02 também usa `celia-oficial-v2.wav` de lá.
- Copiar para `central-ia/data/referencias-voz/...` ou pasta canônica compartilhada com nome estável, com SHA-256 antes/depois, mantendo metadados e vozes oficiais intactos.
- Migrar `production_voice.REFERENCE_PATH`, `production_profiles`, benchmark, seeds, scripts/relatórios e manifests; testar Célia/OmniVoice e leitura do catálogo.
- Não alterar a identidade vocal escolhida nem o WAV oficial; **mudar somente o caminho físico**.

### 3. Codebooks no worker de produção (P0)
- Extrair a regra `prompt_for('codebooks')` do runner para módulo comum, mantendo o prompt A como base e substituindo camadas discretas por tokens B alinhados.
- Criar contrato versionado `fusion_method='codebooks'`, `voice_a_id`, `voice_b_id`, suas transcrições, alpha/quantização, seed, idioma e versão do modelo.
- Resolver ambos os IDs por catálogo local autorizado; **não aceitar caminhos arbitrários vindos da API**.
- Parâmetros candidatos: 75% (6/8 camadas A) e 87,5% (7/8 camadas A). 90% pode quantizar para as mesmas camadas que 87,5%; não repetir testes equivalentes.
- Executar 10 passos e passar toda saída pelo gate ECAPA/ASR; registrar seed, alpha, origem, score A/B e status; nenhuma falha publica WAV.
- Não converter a voz oficial da Célia automaticamente numa fusão: a adoção do algoritmo não é uma aprovação irrestrita de uma nova identidade vocal.

### 4. ECAPA como única biometria necessária para o fluxo ativo (P0)
- Trocar consumidores de `score.py` e `female_gate.py` por ECAPA (`wespeaker-ecapa512`), preservando `metrics.similarity_a/b` XTTS antigas e persistindo novos campos `metrics.similarity_ecapa_a/b`.
- Recalibrar o limite em fusões: o corte 0,60 da fala normal é **ponto de partida**, não certificação de misturas.
- Rodar Codebooks em amostras boas/ruins, medir WER e F0 apenas como sinais complementares, com veto auditivo humano.
- Auditar `lab/voz-celia/gate.py`, scripts históricos Piper e outros consumidores XTTS antes da quarentena.

### 5. Verificar seeds, tentativas e histórico na execução REAL (P0)
- Inicializar worker OmniVoice 8002, confirmar `/health`, depois fazer pelo menos uma fala real via Célia V02, passando pela API Central IA `/api/speech`.
- Testar aprovação na tentativa 1 e 2, reprovações até 4, fallback sem exposição de WAV inválido, timeout e filas.
- Verificar `data/omnivoice/seed-intelligence/<fingerprint>/<idioma>/<emoção>/observations.jsonl`, `seed-ranking.json`, `seed-blocklist.json`, score ECAPA e tempos.
- Conferir se o relatório e a UI exibem **seed efetiva**, número de tentativas, status e razão, sem misturar resultados de versões de perfil diferentes.
- Executar testes mockados da Célia (`tests/test_omnivoice_v3_gate.py`, `tests/test_central_ia_v3_cli.py`) e os quatro testes reais do ambiente de desenvolvimento da Central (`tests/test_omnivoice_seed_gate.py`). A prova ponta a ponta deve ser feita separadamente; testes mockados não a substituem.

### 6. Quarentena raiz e aposentadoria física (P0, após testes)
- Obter permissão de encerramento dos serviços **da Central IA e do XTTS**, identificar PIDs e confirmar que não há geração ativa.
- Parar ordenadamente XTTS 8000, recarregar Central IA 8877 com configuração em disco `kind=retired`, e conferir `configured=false`/start XTTS rejeitado.
- Mover o **motor XTTS**, ambiente, modelos e ferramentas associadas para `C:\Users\nasci\Documents\_QUARENTENA\xtts-central-ia-20261122`, **sem mover as referências ativas** e sem excluir arquivos.
- Verificar SHA-256 e manifesto origem/destino; nenhuma rota de produção restante deve apontar para o caminho anterior.
- Confirmar que 8000 não iniciou novamente, 8002 e 8877 respondem, e Célia gera por OmniVoice com gate ECAPA.
- Rollback: restaurar as configurações/serviços somente com justificativa e autorização, sem reverter o acervo.

### 7. Validação e documentação de encerramento (P0)
- Rodar testes de app, smoke de WAV, checks de caminhos, samples bons/ruins, stress de 4 tentativas e escuta humana.
- Atualizar `README.md`, `app/README.md`, README do benchmark, docs da Célia V02 e histórico de seeds; registrar os resultados com timestamps, hashes e status real.
- Critério final: nenhuma dependência produtiva XTTS; todos os fluxos da Célia por OmniVoice; Codebooks aplicado a fusões autorizadas; ECAPA pontua; seedmap persistente; quarentena comprovada com manifest.

## Não confundir
- **10 passos** = etapas de inferência por síntese OmniVoice.
- **4 tentativas** = máximo de seeds candidatas por fala, encerrando cedo se aprovar.
- **0,60** = limiar operacional atual ECAPA para fala normal, não percentual de fusão nem garantia perceptiva.
- **75% / 87,5%** = frações discretas de codebooks de A na fusão, não scores biométricos.
- **Codebooks escolhido** = decisão por método; fusão de duas vozes na produção ainda não pronta.

**Entregável de encerramento:** evidência das rotas reais em Célia V02, testes de serviço e áudio, ranking/manifesto de seeds, biometria ECAPA, fusão Codebooks no worker, XTTS fisicamente em quarentena raiz e README sem afirmações de implantação pendente.
