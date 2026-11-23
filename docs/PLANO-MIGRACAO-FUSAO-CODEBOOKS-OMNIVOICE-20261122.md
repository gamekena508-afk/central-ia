# RFC — Codebooks como fusão oficial da Central IA

## ATUALIZAÇÃO FINAL — 22/11/2026

**Execução concluída:** XTTS em quarentena raiz, referência oficial preservada com hashes, Central IA 8877 e OmniVoice 8002 ativos, worker Codebooks + ECAPA aprovado em geração nativa real da Célia (10 passos, 3 tentativas, score 0,610662). As etapas abaixo documentam o planejamento e o estado *anterior* ao corte; a prova final está em `docs/RESULTADO-IMPLEMENTACAO-OMNIVOICE-CODEBOOKS-20261122.md`.

Data: 2026-11-22  
Decisão editorial/técnica: **ADOTAR Codebooks como o método padrão de fusão vocal**. A implantação da fusão de duas vozes na rota de produção ainda depende das validações e alterações descritas aqui; não confundir decisão com produção já migrada.

## Evidência e limites

O criador ouviu diretamente as saídas do benchmark **Replicando Fusão OmniVoice** (par feminino: Célia V2 + Blondie). Avaliação: **Codebooks excelente e vencedor**; **SLERP** gaguejou e gerou fala descontrolada; **LERP** produziu gritos e alucinações, especialmente em **25% A / 75% B**; **concatenação** foi inferior e sem controle da mistura. Trata-se de **avaliação auditiva do criador**, não de evidência de que todas as seeds/alphas do Codebooks estejam aprovadas ou de que a fusão generalize para outras vozes e idiomas. Registro estruturado: `lab/replicando-fusao-omnivoice/avaliacao-auditiva-20261122.json`.

### Arquitetura encontrada no código

| Camada | Estado real em 22/11/2026 | Mudança |
|---|---|---|
| `lab/replicando-fusao-omnivoice/runner.py` | **Já gera fusão Codebooks com OmniVoice** em `prompt_for()`; a junção troca codebooks discretos, não interpola IDs | Extrair algoritmo para módulo compartilhado, validar equivalência por hash/prompt |
| `app/backend/omni_worker.py` | OmniVoice na síntese comum; usa somente **uma** referência por solicitação | Adicionar contrato versionado de fusão com refs A/B explícitas; preservar rota de síntese comum |
| `app/backend/approved_omnivoice.py` | 10 steps, seeds adaptativas, ECAPA para aprovação do WAV | Aplicar o mesmo **gate fail-closed** às saídas Codebooks; jamais publicar WAV reprovado |
| `app/backend/seed_intelligence.py` | `SimilarityGate` = `SpeakerEmbedder("wespeaker-ecapa512")` (ECAPA-TDNN) e corte operacional 0,60 | Reutilizar sem carregar XTTS; calibrar separadamente para fusões |
| `lab/replicando-fusao-omnivoice/score.py` | Biométrica histórica via **XTTS-v2 ResNetSpeakerEncoder 512D** | Criar avaliações ECAPA em novos campos e preservar scores XTTS como históricos |
| `lab/replicando-fusao-omnivoice/female_gate.py` | Limiares baseados em XTTS, WER e F0 | Implementar novo filtro com ECAPA e WER; não converter limiar 0,69 em 0,60 por simples substituição |
| `app/backend/runtime.py` | Motor XTTS ainda registrado e potencialmente iniciável | Marcar como legado após auditoria dos consumidores e manter rollback; não deletar pesos/venvs sem inspeção |

## Plano de migração

### Fase 1 — decisão rastreável (documentação e interface)
- Registrar resultado auditivo e status **Codebooks = método oficial**.
- Exibir status por método no benchmark sem modificar os players nem os resultados brutos.
- Manter WAVs, seeds, hashes, métricas XTTS históricas e modelos intactos.

### Fase 2 — extrair o gerador Codebooks
- Isolar em módulo testável a regra do runner: clonar tokens A; alinhar temporalmente tokens B por índices; usar `round(alpha * n_codebooks)` para decidir quantas camadas A manter; preencher as demais com B; conservar texto e RMS do prompt A.
- Fixar versão do OmniVoice, número de codebooks, as duas referências, transcrições, idioma, seed, alpha e passos (10) no manifesto de cada execução.
- Registrar explicitamente que **87,5% e 90% podem selecionar o mesmo conjunto 7/8**. Não declarar diferenças perceptuais inexistentes.
- Executar testes de fidelidade de prompt com o algoritmo já validado no laboratório; não reproduzir SLERP/LERP em produção.

### Fase 3 — contrato de produção e segurança de voz
- Criar modo `fusion_method="codebooks"` com duas referências aprovadas e suas transcrições, autorizadas por catálogo/ID — nunca caminhos arbitrários enviados pelo usuário.
- Preserve a síntese `normal` inalterada até o rollout. Gerar apenas via OmniVoice; fazer ECAPA + ASR e checagem de áudio válido.
- **Não usar somente similaridade alta como prova de fusão**: medir proximidade A/B, mudança em relação ao controle A puro, dicção, inteligibilidade e avaliação auditiva.
- Em falha do gate ou exceção, não publicar WAV; manter logs e seed/alpha; fallback para fala OmniVoice normal, somente quando solicitado pelo chamador.
- Não substituir automaticamente a voz oficial V2 por uma voz fundida, nem misturar personagens/pares diferentes sem perfil autorizado.

### Fase 4 — migrar biometria do benchmark
- Calcular ECAPA-TDNN `wespeaker-ecapa512` e opcionalmente WeSpeaker ResNet34 como verificação, usando mesmo encoder para A/B/síntese.
- Persistir campos novos `metrics.similarity_ecapa_a`, `metrics.similarity_ecapa_b`, `ecapa_evaluator`; **nunca sobrescrever** `similarity_a/b` ou chamar esses números de ECAPA.
- Definir limiares por conjunto positivo/negativo com casos de timbre masculinizado/gagueira/ruídos; o corte 0,60 da síntese normal é só ponto de partida, não homologação para fusão.

### Fase 5 — homologação e aposentadoria controlada do XTTS
- Rodar 10 frases × seeds previamente selecionadas × proporções Codebooks verdadeiramente distintas (não apenas alphas que quantizam para as mesmas camadas); avaliar junto às referências e ao controle OmniVoice A puro.
- Só ligar o modo de fusão no serviço após testes automatizados de IDs autorizados, WAL/manifesto, 10 steps, ausência de WAV vazio, ECAPA, ASR e prova auditiva. Manter rollback para OmniVoice normal.
- Auditar dependências XTTS restantes: `score.py`, `female_gate.py`, `scripts/medir_similaridade_xtts_celia_v2.py`, `lab/voz-celia/gate.py`, scripts de Piper e motor da Central IA. Migrar consumidores antes de desligar serviço ou remover ambiente.
- **Desligar XTTS de produção somente depois** de remover os consumidores ativos; quarentenar artefatos legados conforme procedimento, sem destruição automática.

## Critérios de aceite
1. Nenhuma rota de fusão produtiva depende de TTS/XTTS para gerar nem avaliar WAV.
2. Fusão usa exclusivamente OmniVoice Codebooks; controles continuam disponíveis no laboratório.
3. Gate ECAPA identifica corretamente o encoder e documenta limiar/calibração; score antigo rotulado XTTS permanece intacto.
4. Áudio fundido aprova **dicção, identidade e mistura perceptiva** em bateria cega, além das métricas.
5. Célia V02 mantém voz oficial, filas/TTL e latência estáveis; rollback funciona.
6. Documentação, dashboard e catálogo da Central IA refletem o método Codebooks e seu estágio real de implantação.

**Estado atual (22/11/2026):** fase 1 concluída; defaults do laboratório alterados em `runner.py` para `codebooks` com alphas `0.75/0.875`. A migração ECAPA (fase 4) **começou** com `lab/replicando-fusao-omnivoice/score_ecapa.py`: medição em novos campos `metrics.similarity_ecapa_a/b`, `--method codebooks` por padrão, `--limit` para amostragem e `--run` para persistência explícita. Testada com amostra real de Codebooks em modo sem gravar; não houve recálculo em massa. As métricas históricas XTTS permanecem intactas. Fases 2–3 e 5 ainda precisam da integração/homologação. A aprovação auditiva do método não equivale à troca automática da voz ativa.
