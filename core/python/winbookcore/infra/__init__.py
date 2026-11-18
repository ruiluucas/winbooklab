"""Infra — configuração, logging e wiring. O único lugar que conhece tudo.

É a camada mais externa: monta adaptadores concretos e injeta nas portas da
aplicação. É por isso que `main.py` pode ter 40 linhas legíveis.

REGRA
    `infra/` pode importar qualquer coisa. Ninguém importa `infra/`, exceto o
    entrypoint (`main.py`).
"""
from __future__ import annotations
