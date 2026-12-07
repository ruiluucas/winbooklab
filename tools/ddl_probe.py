"""Mede o custo real do DDL de boot de `banco.py` contra o banco de produção.

Read-only do ponto de vista de dados: só cria SAVEPOINTs, faz SELECTs e
`ROLLBACK` no fim. Nenhum DDL é efetivamente aplicado.

Uso:  .venv-audit/bin/python ddl_probe.py
"""
import os
import re
import sys
import time

sys.path.insert(0, "/home/rui/Projetos/winbooklab/core/python")
import psycopg

from winbookcore import banco

senha = open("/home/rui/Projetos/winbooklab/.env").read().split("DB_PASSWORD=")[1].split()[0]
DSN = f"host=127.0.0.1 port=5435 dbname=mercado user=postgres password={senha}"

conn = psycopg.connect(DSN)
cur = conn.cursor()

t0 = time.perf_counter()
pulados = 0
for cmd in banco.DDL_COMANDOS:
    if banco._ja_aplicado(cur, cmd):
        pulados += 1
t_pre = (time.perf_counter() - t0) * 1000
print(f"{len(banco.DDL_COMANDOS)} comandos: {pulados} pulados por _ja_aplicado em {t_pre:.1f} ms")

# custo de um ADD COLUMN IF NOT EXISTS sobre tabela que JÁ tem a coluna
# (é o caminho que o laço tomava antes da correção de 07/12)
t0 = time.perf_counter()
for cmd in [c for c in banco.DDL_COMANDOS if "ADD COLUMN IF NOT EXISTS" in c][:6]:
    cur.execute("SAVEPOINT p")
    try:
        cur.execute(cmd)
        cur.execute("RELEASE SAVEPOINT p")
    except Exception as e:
        print("  falhou:", str(e).splitlines()[0][:80])
        cur.execute("ROLLBACK TO SAVEPOINT p")
t_add = (time.perf_counter() - t0) * 1000
print(f"6x ADD COLUMN IF NOT EXISTS (nada a fazer) = {t_add:.1f} ms")

# custo de consultar o catálogo para os 2 índices únicos
for cmd in banco.DDL_INDICES_UNICOS:
    nome = cmd.split("IF NOT EXISTS")[1].split("ON")[0].strip()
    t0 = time.perf_counter()
    cur.execute("SELECT 1 FROM pg_indexes WHERE schemaname = current_schema() "
                "AND indexname = %s", (nome,))
    existe = cur.fetchone() is not None
    print(f"pg_indexes({nome}) = {existe} em {(time.perf_counter()-t0)*1000:.2f} ms")

conn.rollback()
print(f"TOTAL do DDL de boot hoje: {t_pre:.1f} ms (sem aplicar nada)")
