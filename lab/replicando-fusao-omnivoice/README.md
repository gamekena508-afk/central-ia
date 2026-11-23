# Replicando Fusão OmniVoice — Central IA

**Manual operacional vigente:** [geração, score ECAPA, seeds e curadoria](../../docs/GUIA-OPERACIONAL-VOZ-OMNIVOICE-CODEBOOKS-ECAPA-SEEDS.md). Os comandos antigos de XTTS nas seções históricas abaixo não são válidos para novas medições.

## Como usar o laboratório de fusão (procedimento atual)

**Codebooks é a fusão escolhida.** Ele combina codebooks discretos de duas referências no **OmniVoice**. Os pesos A/B (0,75 ou 0,875) representam camadas, não uma porcentagem literal de identidade vocal. LERP, SLERP e concatenação ficam apenas como referências experimentais de comparação; a voz final ainda precisa de escuta.

**Ouvir os resultados:** [comparador na Central IA](http://127.0.0.1:8877/assets/benchmarks/replicando-fusao-omnivoice/index.html). Ele separa os pares feminino (Célia V2/Blondie) e masculino (Julian/Lucas), as frases e os arquivos WAV.

**Medir ou atualizar o score ECAPA (PowerShell na raiz `central-ia`):**

```powershell
# Prévia: calcula até 3 scores pendentes sem salvar
.\ambientes\celia-omni-win\Scripts\python.exe lab/replicando-fusao-omnivoice/score.py --pair feminino --method codebooks --limit 3

# Persistir scores ECAPA ainda ausentes; não reescrever os antigos do XTTS
.\ambientes\celia-omni-win\Scripts\python.exe lab/replicando-fusao-omnivoice/score.py --pair feminino --method codebooks --run
.\ambientes\celia-omni-win\Scripts\python.exe lab/replicando-fusao-omnivoice/score.py --pair masculino --method codebooks --run
python lab/replicando-fusao-omnivoice/build_dashboard.py
```

Os campos atuais são `metrics.similarity_ecapa_a` e `metrics.similarity_ecapa_b`; os campos `similarity_a/b` são **XTTS histórico**, nunca renomeá-los para ECAPA. O filtro `female_gate` antigo não é evidência de aprovação pelo novo gate. **Um score alto com A não comprova mistura perceptível**: comparar A, B, WER e escuta.

**Gerar voz para uso normal:** não use o runner experimental; execute `python scripts/gerar_audio.py celia pt "Oi, turma!"` e deixe o worker usar Codebooks + ECAPA + seeds adaptativas.

**Mais detalhes:** [manual de geração, reprovação, similaridade e seeds](../../docs/GUIA-OPERACIONAL-VOZ-OMNIVOICE-CODEBOOKS-ECAPA-SEEDS.md) · [resultado da implantação](../../docs/RESULTADO-IMPLEMENTACAO-OMNIVOICE-CODEBOOKS-20261122.md) · [avaliação auditiva](avaliacao-auditiva-20261122.json).

As seções antigas abaixo documentam testes e layouts anteriores; comandos que apontam para `motores/coqui-tts-server` estão obsoletos.

## Decisão oficial de método: Codebooks (avaliação auditiva, 22/11/2026)

**Codebooks é o método de fusão escolhido oficialmente para a Central IA**, com base na escuta comparativa do criador. **SLERP reprovado** por gagueiras/artefatos; **LERP reprovado** por gritos/alucinações, especialmente 25% A / 75% B; **concatenação inferior** por não permitir controle fino. Parecer técnico/auditivo: `avaliacao-auditiva-20261122.json`; plano de migração: `../../docs/PLANO-MIGRACAO-FUSAO-CODEBOOKS-OMNIVOICE-20261122.md`.

**Status de implementação concluída:** o runner gera fusão Codebooks pelo OmniVoice e o worker de produção da Central IA também a aplica nas falas da Célia com duas referências autorizadas, 10 passos, até quatro seeds adaptativas e ECAPA. Validado por geração real da Célia V02 na porta **8877** após a quarentena física do XTTS: `APPROVED`, ECAPA **0,610662**, terceira tentativa. O XTTS saiu de `motores/coqui-tts-server` para `Documents/_QUARENTENA/xtts-central-ia-20261122/coqui-tts-server` e a porta 8000 está desligada. O comando oficial de score `score.py` usa ECAPA; **162/162** WAVs Codebooks femininos e **30/30** masculinos receberam scores ECAPA A/B sem sobrescrever as medições XTTS históricas. A qualidade auditiva segue dependente de avaliação humana.

**Código atualizado:** `runner.py` passa a usar `--methods codebooks` por padrão em novas rodadas, com alphas 0,75 e 0,875 (6/8 e 7/8 camadas; 0,90 repetiria 7/8). Métodos reprovados continuam optativos para investigação. O avaliador incremental `score_ecapa.py` usa o gate de produção `wespeaker-ecapa512` via `speakeronnx` no ambiente OmniVoice; padrão `--method codebooks`, opção `--limit 1` para amostragem sem alteração de arquivo, e `--run` explícito para gravar **novos** campos `similarity_ecapa_a/b`. Os scores XTTS históricos permanecem intocados.

---

## Correção final do layout do comparador — 22/11/2026

A página deve preservar os **botões de método** no topo: **Juntar referências, LERP, SLERP, Codebooks**, não misturar todos os métodos em uma tabela única. A seleção é por frase, com número e **texto completo** na opção. Não repetir a frase em um segundo bloco de texto. Não mostrar seletor de proporção matemática. Para o método selecionado, exibir **cartões lado a lado** (empilhados no celular), um para cada proporção com WAV existente. Cada cartão mostra a porcentagem A/B, seu player, seed, similaridades, WER e estado. Juntar referências usa "Sem porcentagem". Referências oficiais A/B seguem com players próprios e hash verificado. Mudanças feitas no `dashboard_view.py` e publicadas no **mesmo** `index.html`; arquivos WAV e demais experimentos preservados. Testes `node tests/smoke_omnivoice_fusion_table.cjs` e `python tests/test_omnivoice_fusion_lab.py` passam, cobrindo escolha de métodos, textos únicos, pares e links WAV. Esta organização substitui a versão anterior de tabela de todos os métodos. 

---

## HISTÓRICO SUBSTITUÍDO: Interface de comparação por frase — 22/11/2026 (correção)

A UI principal não oferece mais seletor de proporção matemática nem exige selecionar método. Mantém apenas o par feminino/masculino e o seletor **Frase para comparar**, com cada opção mostrando o número e a **frase real completa**, por exemplo `01 · Oi, turma! Que bom encontrar vocês por aqui.`.

Abaixo, uma tabela única de comparação lista **todas as combinações de método e proporção com WAV efetivamente publicado** para a frase selecionada. Cada linha apresenta seu próprio player HTML5, método (concat, LERP, SLERP, codebooks), pesos A/B, scores biométricos A/B, WER, seed e estado da triagem. Concatenação aparece como `Sem porcentagem`. O código trata 87,5% e 90% nos codebooks como as mesmas camadas na implementação atual (ressalva na linha de 90%). Sem WAV, a linha não é exibida na tabela principal; todos os registros podem ser consultados em Auditoria. Os controles de referência original A/B permanecem com hash validado. A página pausa automaticamente outros players quando um começa.

A nova interface é implementada em `lab/replicando-fusao-omnivoice/dashboard_view.py`, consumida pelo gerador existente `build_dashboard.py` que atualiza o **mesmo `index.html`**. Testes em `tests/smoke_omnivoice_fusion_table.cjs` verificam 10 frases para cada grupo, `240` links de arquivos publicados e ausência dos seletores antigos; o script de compatibilidade `tests/smoke_omnivoice_fusion_dashboard.cjs` executa o mesmo teste. A página é servida por `http://127.0.0.1:8877/assets/benchmarks/replicando-fusao-omnivoice/index.html`.

---

## Correção de reprodução por método — 22/11/2026

A interface usava por padrão 87,5% para todos os métodos e só mostrava amostras que passassem no filtro automático. Isso fazia **Juntar referências** e **LERP** exibirem um player vazio, mesmo havendo WAVs gravados. Corrigido diretamente no mesmo `build_dashboard.py` e no `index.html` original da Central IA: ao selecionar Juntar Referências usa a proporção de execução 0,50 (a concatenação não usa peso); LERP usa 0,75 (10 frases disponíveis); Codebooks usa 0,875 na voz feminina; SLERP oferece 0,50 para diagnóstico; o par masculino usa as proporções que possui. Experimentos gerados podem ser reproduzidos mesmo quando não passaram na triagem automática, **com estado claramente indicado**, pois reprovado não significa arquivo ausente. O painel removeu o aviso indevido sobre o relato do usuário e evita confundir filtro com aprovação auditiva. Teste de regressão: `node tests/smoke_omnivoice_fusion_dashboard.cjs` valida **60 casos** (pares feminino/masculino × concat/LERP/codebooks × 10 frases), além de referência original e SLERP diagnóstico. Não foram gerados WAVs extras nesta correção de interface.

---

**INCIDENTE CRÍTICO (22/11/2026):** no relatório anterior, o player "Original A" exibia uma clonagem OmniVoice que soava masculina, não o WAV original da Célia. Corrigido no MESMO benchmark: o Original A agora é o `celia-oficial-v2.wav` diretamente (SHA verificado); Original B é o WAV real da Blondie; clonagens A/B ficam em diagnóstico e nenhuma fusão feminina é declarada aprovada sem avaliação auditiva. Ler `INCIDENTE-VOZ-ORIGINAL-A-20261122.md` antes de modificar o experimento.

**Rodada refeita:** 120 novas sínteses femininas (codebooks/LERP; pesos 0,875 e 0,90; seeds 98765, 17331 e 42; 10 frases), somadas à mesma pasta `pairs/feminino/`, sem interferir nos áudios masculinos e sem alterar checkpoints. As pontuações biométricas e WER não garantem que o timbre não tenha sido masculinizado. A experiência auditiva do criador é o veto final.

## Revisão da fusão feminina por seeds (22/11/2026)

A comparação **Célia V2 (A) × Blondie (B)** foi reexecutada, sem mexer no par masculino. A bateria feminina possui agora 297 tentativas, incluindo 10 seeds de exploração e uma rodada direcionada à frase 7 (trava-língua). Usou 10 passos OmniVoice e preservou os WAVs das tentativas anteriores.

**Filtro automático antes de tocar no painel principal:** speaker cosine XTTS-v2 com Célia `>=0.69`, Tagarela WER `<=0.10`, mediana F0 dentro de `0.80..1.50 × F0` da referência oficial (~244,5 Hz). O filtro de F0 é um alerta de registro; **não classifica gênero/sexo e não garante ausência de timbre masculinizado**. Aprovação humana é obrigatória. Cada seed reprovada recebe motivos no arquivo `approved-selections.json` e em `results.json` (campo `female_gate`); o painel só toca automaticamente amostras aptas, mas oferece auditoria manual de reprovados em seção recolhida.

**Resultados da triagem:** `codebooks` com 75% da contribuição da Célia: **10/10 frases aptas**, seed dominante `98765`, alternativa `17320` em uma frase. LERP 75%: **10/10**, seed dominante `42`, com alternativas `777`, `112233`, `98765` nas frases indicadas pelo manifesto. `codebooks` 50%: somente **4/10**, sem garantia de qualidade para as demais. SLERP e concatenação não alcançaram o filtro; não são mostrados como aprovados. Total 114 candidatas aptas dentre 297 tentativas, sob os critérios automáticos (sem validação auditiva).

**Atenção:** a similaridade média de `codebooks 75%` com Célia foi ~0,7683. Sua similaridade com Blondie foi ~0,2124, apenas +0,0031 acima do controle Célia (~0,2093). Isso **não demonstra fusão perceptiva com Blondie**; os testes atuais mostram melhor preservação da identidade Célia, mas não uma mistura equilibrada. O usuário deve ouvir para validar o timbre. Não atualizar a voz oficial sem aprovação.

Recalcular seleção sem gerar áudio: `ambientes/celia-omni-win/Scripts/python.exe lab/replicando-fusao-omnivoice/female_gate.py`. Depois: `python lab/replicando-fusao-omnivoice/build_dashboard.py`.

Para tentar apenas uma frase ruim use `runner.py --pair feminino --phrase-indices 7 --methods lerp --alphas 0.75 --seeds <números> --run` com as quatro referências/textos corretos; posteriormente executar `score.py --pair feminino`, `asr_score.py --pair feminino`, o filtro `female_gate.py` e o gerador de painel. As amostras são persistidas por seed e não sobrescrevem a bateria masculina.

---

## Interface corrigida (22/11/2026)

A página principal apresenta duas comparações estritamente separadas: **feminina × feminina (Célia V2 + Blondie)** e **masculina × masculina (Julian pessoal + Lucas)**. Nenhum áudio de um grupo é misturado com o outro. São **120 WAVs por grupo**, 10 frases, seed 42, 10 passos, controles A e B, concatenação sem peso, LERP/SLERP/codebooks em 25/50/75. Ambos foram avaliados com XTTS speaker encoder (similaridade A/B) e Tagarela (WER/CER). O novo player compara A, fusão, B na mesma frase; as matrizes ficam escondidas em "Ver tabela técnica".

**Importante:** a clonagem do controle B Blondie mostrou WER médio alto (~0,748), mesmo sendo referência feminina; isso está indicado na interface. A implementação SLERP direta sobre embeddings acústicos produziu WER muito elevado e não pode ser recomendada como fusão validada. O resultado antigo Célia + Kena foi preservado como `legacy.html`, mas retirado da tela principal por inadequação do par.

Nova página principal: `http://127.0.0.1:8877/assets/benchmarks/replicando-fusao-omnivoice/index.html`.

Resultados separados: `data/experimentos/benchmarks/replicando-fusao-omnivoice/pairs/feminino` e `.../pairs/masculino`. Referências e transcrições fazem parte do manifesto de cada grupo. A CLI `runner.py --pair feminino|masculino` valida estritamente os caminhos autorizados de cada referência. Para atualizar a página: `python lab/replicando-fusao-omnivoice/build_dashboard.py`.

---

## Documentação da primeira versão (legada)

Laboratório experimental, isolado dos servidores de produção. Já executado na RTX 3060 com referências Célia V2 e Kena, dez frases, dez passos, seed 42, três pesos para LERP/SLERP/codebooks.

## Relatório

Central IA > Benchmarks > Replicando Fusão OmniVoice.
Página local: http://127.0.0.1:8877/assets/benchmarks/replicando-fusao-omnivoice/index.html
Resultados originais: data/experimentos/benchmarks/replicando-fusao-omnivoice/
A página estática é espelhada em app/frontend/assets/benchmarks/replicando-fusao-omnivoice/. Os WAVs são hardlinks quando possível, sem duplicação física.

## Métodos

- control_a/control_b: cada referência isolada.
- concat: A depois B com a transcrição de ambas. **O parâmetro alpha NÃO controla essa técnica**; as variantes 25/75 e 75/25 geradas não representam novas dosagens e não devem ser ranqueadas.
- lerp: interpolação dos embeddings contínuos apenas do segmento de referência.
- slerp: interpolação esférica dos mesmos embeddings.
- codebooks: troca seletiva de codebooks, sem fazer média dos IDs.
- adapter e transformer: não implementados, exigem pesquisa/validação adicional. Não apresentar como testados.

## Executar

Com ambiente ambientes/celia-omni-win/Scripts/python.exe:

    python lab/replicando-fusao-omnivoice/runner.py --ref-a motores/coqui-tts-server/reference_voices/celia-oficial-v2.wav --text-a lab/replicando-fusao-omnivoice/referencia-celia-v2.txt --ref-b motores/omnivoicev2/references/ref_kena.wav --text-b motores/omnivoicev2/references/ref_kena.txt --methods control_a control_b concat lerp slerp codebooks --alphas 0.25 0.5 0.75 --limit 10 --steps 10 --run

Sem --run o comando apenas reconstrói os relatórios. Repete somente casos não marcados como ok; versões inválidas devem ser investigadas antes de repetir.

Com o ambiente do XTTS instalado:

    python lab/replicando-fusao-omnivoice/score.py --ref-a motores/coqui-tts-server/reference_voices/celia-oficial-v2.wav --ref-b motores/omnivoicev2/references/ref_kena.wav

## Como interpretar

As duas métricas biométricas são cossenos do XTTS ResNetSpeakerEncoder em relação às vozes A e B, usando o MESMO avaliador.

WER/CER foram calculados via serviço Tagarela local na porta 8011, com normalização Unicode e distância de edição entre texto original e transcrito. Para reavaliar: python lab/replicando-fusao-omnivoice/asr_score.py. Resultados de ASR não substituem avaliação auditiva humana. Maior similaridade não prova fusão equilibrada; avaliar consistência por frase, prosódia, WER e audição humana. Áudios vazios são marcados invalid sem score.

Alinhamento interno LERP/SLERP: reamostragem linear temporal de embeddings; não é alinhamento fonético. A substituição de codebooks é ablação e pode deteriorar a fala. Os pesos são valores matemáticos, não percentuais perceptuais.

O código não modifica checkpoints nem voz oficial Célia. XTTS como controle de fusão e módulos de adaptador/Transformer são pendentes, não concluídos.
