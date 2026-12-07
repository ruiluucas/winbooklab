"""Quanto do tape o de-dup ANTES do COPY come, com a chave que `banco.py` usa hoje.

Lê `tick` do banco de produção (read-only) e reaplica a chave do `_grava`
(posições 1,2,9 -> symbol, time_msc, t_recv_ns) POR LOTE de `lote_seg`.

POR QUE A DIVISÃO EM LOTES IMPORTA: o de-dup do `banco.py` roda em `_grava`,
sobre `LOTE_MAX=500` linhas, a cada `LOTE_SEG=0.1 s`. O tape do WINZ26 tem
rajadas de 9 mil negócios por minuto: num lote de 100 ms caem ~15 ticks, e
todos podem ter o MESMO `time_msc` do MT5. O de-dup então colapsa a rajada.

Fonte única das chaves: `winbookcore.banco` (não duplicar a tupla aqui além
do necessário).

Uso:  PYTHONPATH= .venv-audit/bin/python tools/dedup_chave_tick.py
"""
import sys

sys.path.insert(0, "/home/rui/Projetos/winbooklab/core/python")
import psycopg  # noqa: E402

from winbookcore.banco import _sem_repetidos  # noqa: E402

# Mesma chave de `banco._grava`: (symbol, time_msc, t_recv_ns) por posição.
CHAVE_TICK = (1, 2, 9)

senha = open("/home/rui/Projetos/winbooklab/.env").read() \
    .split("DB_PASSWORD=")[1].split()[0]
DSN = f"host=127.0.0.1 port=5435 dbname=mercado user=postgres password={senha}"

with psycopg.connect(DSN, autocommit=True) as c:
    linhas = c.execute("""
        SELECT date_bin('100 ms', ts, '2026-12-07 00:00:00+00') AS lote,
               symbol, time_msc, t_recv_ns, volume
        FROM tick ORDER BY ts""").fetchall()

por_lote = {}
for lote, sym, msc, tr, vol in linhas:
    por_lote.setdefault(lote, []).append((0, sym, msc, tr, 0, vol))

sofridas = total = vol_sofrido = vol_total = 0
for lote, tuplas in por_lote.items():
    mantidas = _sem_repetidos(tuplas, CHAVE_TICK)
    total += len(tuplas)
    sofridas += len(tuplas) - len(mantidas)
    vol_total += sum(t[5] for t in tuplas)
    vol_sofrido += sum(t[5] for t in tuplas) - sum(t[5] for t in mantidas)

print(f"lotes de 100 ms: {len(por_lote)}  (media {total/len(por_lote):.1f} linhas/lote)")
print(f"negocios lidos  : {total:>8}")
print(f"negocios PEDIDOS: {sofridas:>8}  ({100*sofridas/total:.2f}% do tape)")
print(f"volume perdido  : {vol_sofrido:>8.0f} / {vol_total:.0f}  "
      f"({100*vol_sofrido/vol_total:.2f}% do volume)")
