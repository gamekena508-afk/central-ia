"""Entrada oficial para score de fusão: ECAPA-TDNN (sem XTTS).

Uso:
  ambientes/celia-omni-win/Scripts/python.exe lab/replicando-fusao-omnivoice/score.py --pair feminino --method codebooks --run

Sem --run é apenas prévia; métricas XTTS históricas permanecem preservadas no JSON.
Script XTTS anterior arquivado em Documents/_QUARENTENA/xtts-central-ia-20261122/historico-codigo.
"""
from score_ecapa import main, process

if __name__ == "__main__":
    main()
