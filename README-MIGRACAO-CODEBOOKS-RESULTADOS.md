# Central IA — resultado da migração Codebooks

**Método oficial de fusão:** OmniVoice V2 Codebooks, com 10 passos e gate ECAPA-TDNN. A avaliação auditiva rejeitou SLERP e LERP por artefatos/gagueiras/gritos. A escolha inicial de produção para a Célia é A75/B25 (Célia Oficial V2 + Blondie), com duas referências catalogadas.

**Testado de verdade:** Célia V02 `TTSEngine.generate_audio` → Central IA de teste `127.0.0.1:8878` → OmniVoice Codebooks → ECAPA ≥0,60 → WAV; aprovado. Histórico de seeds persistente e seleção em até quatro tentativas. A voz oficial original foi mantida em bytes SHA-256; a fusão é aplicada em runtime.

**Quarentena XTTS: CONCLUÍDA.** A Central IA oficial 8877 reiniciou; a porta 8000 está desligada e não há XTTS listado nos motores ativos. Diretório físico movido para `Documents/_QUARENTENA/xtts-central-ia-20261122/coqui-tts-server`, preservado sem apagamento. OmniVoice 8002 ativo. Teste real nativo pós-quarentena passou com ECAPA 0,610662 na terceira tentativa. Todas as evidências e checks: `docs/RESULTADO-IMPLEMENTACAO-OMNIVOICE-CODEBOOKS-20261122.md`.

