"""Adaptadores — implementações das portas. É aqui que o mundo real entra.

REGRA DE DEPENDÊNCIA
    `adaptadores/` importa `portas/`, `dominio/` e bibliotecas externas
    (`rpyc`, `psycopg2`, `websockets`). Nada importa `adaptadores/` de volta,
    exceto `infra/` (que é o wiring). O domínio e a aplicação nunca sabem que
    este pacote existe.

    Consequência prática: trocar MT5 por outra corretora, ou Postgres por
    arquivo, é escrever um adaptador novo — não mexer na regra.
"""
from __future__ import annotations
