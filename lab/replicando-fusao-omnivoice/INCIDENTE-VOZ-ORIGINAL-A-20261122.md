# Incidente: "Original A" era uma síntese OmniVoice, não o WAV original

Data: 22/11/2026. Projeto: Central IA → Benchmarks → Replicando Fusão OmniVoice.

## Feedback recebido
O criador ouviu uma voz grave/masculinizada no player intitulado **Original A**, apesar de esse player alegar representar a Célia V2. Considerou os resultados femininos inadequados e exigiu refazer a avaliação.

## Causa verificada
O runner **de fato carregava** como referência de entrada `motores/coqui-tts-server/reference_voices/celia-oficial-v2.wav` e a transcrição do arquivo `lab/replicando-fusao-omnivoice/referencia-celia-v2.txt`, mas o frontend exibia `control_a_1.00_42_01.wav` — uma **nova fala sintetizada pelo OmniVoice** — no cartão chamado "Original A". A síntese podia sofrer desvio de timbre. O próprio usuário percebeu a masculinização. Portanto, a interface mascarava a distinção essencial entre **referência gravada** e **clone gerado**.

Foi verificado por SHA-256 que `app/frontend/assets/benchmarks/replicando-fusao-omnivoice/pairs/feminino/reference_a.wav` e `celia-oficial-v2.wav` são byte a byte o mesmo arquivo (SHA-256 `578ff1ec7a7f26c60be866053e8c01d1e023d7e29b44a2c0dfbd5284b6a6b6ba`). A referência B Blondie também coincide por hash com seu WAV publicado.

## Erros de avaliação associados
- Similaridade do encoder XTTS, WER e mediana de F0 não garantem que o **timbre percebido** seja o da Célia, nem descartam uma voz masculinizada.
- O estado "apto_para_escuta" era **filtro automático**, não aprovação humana. Apresentá-lo como sucesso da fusão foi indevido.
- Os áudios de referência original e os áudios de controle sintético falavam textos diferentes/iguais conforme a origem; dizer que todos os três players usavam o mesmo texto era falso.
- Controlar 75%/87,5% de codebooks significa escolher contribuições/camadas, **não** 75%/87,5% de identidade de voz.
- Mesmo síntese com alta similaridade da Célia não é necessariamente fusão com Blondie.

## Correções no mesmo benchmark
1. O cartão **Original A** toca diretamente `pairs/feminino/reference_a.wav`, sem sintetizar. **Original B** toca `reference_b.wav`.
2. Os controles `control_a` e `control_b` ficam apenas em **Diagnóstico: clonagens OmniVoice (NÃO originais)**.
3. O gerador de HTML valida os hashes dos WAVs oficiais contra as cópias publicadas, bloqueando o relatório se divergirem.
4. A fusão feminina é explicitamente **experimental/não aprovada auditivamente**. A seção de auditoria permite consultar rejeições e ouvir os arquivos para diagnóstico.
5. As referências femininas foram reutilizadas para **uma nova rodada de 120 sínteses**, com codebooks/LERP, pesos 0,875 e 0,90, seeds 98765, 17331 e 42, dez frases. Todos esses resultados permanecem no par feminino dentro do **mesmo relatório**; nenhum resultado masculino foi refeito.
6. A cópia anterior do relatório ficou preservada como `legacy.html`; nenhuma referência oficial ou checkpoint foi alterado.
7. Testes `tests/smoke_omnivoice_fusion_dashboard.cjs` garantem que A/B tocam os WAVs oficiais, que controles clonados são secundários e que o par masculino não recebe o áudio feminino. `tests/test_omnivoice_fusion_lab.py` verifica os arquivos e a seleção de seeds.

## Regra permanente deste benchmark
**Nunca usar uma saída sintética como gravação original.** Em cada teste mostrar a origem verificável e usar os rótulos: **Referência original A**, **Geração experimental**, **Referência original B**. A similaridade é só um indicador auxiliar; não declarar fidelidade de identidade nem sucesso da fusão sem escuta humana e evidências complementares. Relatos de voz masculinizada invalidam a aprovação perceptiva, independentemente dos scores biométricos.

## Situação
Código e nova rodada executados; integridade dos WAVs verificada; avaliação biométrica e ASR realizada. **A aprovação auditiva continua pendente**. Em especial, não afirmar que as novas seeds definitivamente eliminaram a masculinização sem ouvir e validar com o criador.
