"""Verificacao de regime P4: DSR/MinBTL com N global atual (leitura) e
tabela por dia dos trials A1-A5. NAO grava ledger."""
import csv
import json
import sys
import numpy as np

sys.path.insert(0, 'research')
sys.path.insert(0, 'research/agentes/A')
from harness import deflacao as D  # noqa: E402


def main():
    # N global = linhas de trials_global
    rows = list(csv.DictReader(open('research/trials_global.csv')))
    n_global = len(rows)
    print('N global', n_global)
    print('sh_esperado_max', round(D.sh_esperado_max(n_global), 4))
    # DSR precisa de serie de retornos; sem serie comparavel aqui, reporto
    # o Sh[~] e o MinBTL para o IC observado (aproximacao: sr por obs).
    print('min_btl N=global sr_hat=0.001', D.min_btl(n_global, sr_hat=0.001))
    print('min_btl N=global sr_hat=0.01', D.min_btl(n_global, sr_hat=0.01))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
