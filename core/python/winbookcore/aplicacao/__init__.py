"""Aplicação — casos de uso. Orquestra domínio + portas. Não conhece adaptador.

REGRA DE DEPENDÊNCIA
    `aplicacao/` importa `dominio/` e `portas/`. NUNCA `adaptadores/`,
    `infra/`, `psycopg2`, `rpyc` ou `websockets`. Verificado por
    `core/tests/test_arquitetura.py`.

POR QUE O ESTADO DA SESSÃO MORA AQUI (e não no domínio)
    Janelas de memória, posição aberta, trades e modo (paper/real) são
    decisões de APLICAÇÃO sobre entidades do domínio. O domínio não sabe que
    existe uma janela de 6000 pontos; ele sabe calcular sobre a lista que
    receber.
"""
from __future__ import annotations
