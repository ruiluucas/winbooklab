"""kill -9 no gravador: mede a perda real, não a teórica.

POR QUE (02/12/2026)
    O buffer do gravador é um `deque` em MEMÓRIA, sem WAL. Um crash de
    processo leva junto tudo que não passou pelo COPY. O `LOTE_SEG` decide
    quanto: com 1,0 s eram até ~618 linhas (≈ 1 s de tape); com 0,1 s são
    ~62 (≈ 100 ms).

    Trocar o número sem medir a perda seria trocar uma estimativa por outra.
    Este script MATA o processo num ponto conhecido, reinicia, e compara o
    que foi oferecido ao gravador com o que existe no banco.

COMO MEDE
    1. Subprocesso enche o gravador com N linhas e registra num arquivo
       QUANTAS ofereceu.
    2. O pai mata com SIGKILL — sem drain, sem `finally`, sem exceção.
    3. Conta o que o banco recebeu.
    4. Perda = oferecidas - gravadas.

    O ponto de morte é variável (`--ms`): matar em 50 ms pega um lote em voo;
    em 150 ms pega dois já gravados. Rodar vários pontos é o que mostra a
    distribuição, não um caso isolado.

O QUE ESTE TESTE NÃO COBRE
    Queda de energia do HOST. SIGKILL prova que o processo não perde além do
    buffer; não prova durabilidade em disco, que depende do
    `synchronous_commit` do PostgreSQL. São perguntas diferentes.

USO
    python research/teste_perda_kill9.py --linhas 600 --ms 150
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "core" / "python"))

FILHO = '''
import os, sys, time
sys.path.insert(0, {raiz!r} + "/core/python")
from winbookcore.banco import Gravador, LOTE_SEG
from datetime import datetime, timezone

# Descobre o DSN do mesmo jeito que o core, para o teste medir o caminho real.
dsn = sys.argv[1]
linhas_alvo = int(sys.argv[2])
marca = sys.argv[3]

_lote = float(sys.argv[4]) if len(sys.argv) > 4 else LOTE_SEG
g = Gravador("WINZ26", dsn_url=dsn, lote_seg=_lote, lote_max=100000)
g.iniciar()
ts = datetime.now(timezone.utc)

oferecidas = 0
for i in range(linhas_alvo):
    # 11 CAMPOS: `_grava` separa as linhas por `len()`. book=11, tick=14,
    # agregado=10. De errado, a linha NAO vira erro — ela e silenciosamente
    # ignorada, porque nao cai em nenhum grupo. Descobri isso aqui: minhas
    # primeiras tuplas tinham 8 campos e o banco recebia zero, sem nenhuma
    # mensagem. E um defeito do proprio gravador, vale registrar.
    # PRECO >= 900000 identifica as linhas deste teste sem depender de estado
    # interno do Gravador (a `versao` e sobrescrita por `versao_coletor()`).
    g._empurra_arquivo([(ts, "WINZ26", 1, i % 10, 900000 + i, 10, 1,
                         999, 0, 0, 0)])
    oferecidas += 1
    # grava a contagem continuamente: o pai le DEPOIS do SIGKILL
    with open(marca, "w") as f:
        f.write(str(oferecidas))
    time.sleep(0.002)


# `os._exit`: a thread do gravador e daemon=False, entao `sys.exit` esperaria
# o join e o processo ficaria pendurado. Aqui quem termina e o SIGKILL do pai;
# se ninguem matar, sai assim mesmo depois de deixar um ciclo completo.
time.sleep(5)
os._exit(0)
'''

PAI = '''
import sys
sys.path.insert(0, {raiz!r} + "/core/python")
import psycopg
dsn = sys.argv[1]
with psycopg.connect(dsn) as c:
    with c.cursor() as cur:
        cur.execute("SELECT count(*) FROM book WHERE symbol='WINZ26' AND versao='kill9'")
        print(cur.fetchone()[0])
'''


def _dsn() -> str:
    """DSN real, lido do ambiente ou do compose."""
    d = os.getenv("DSN") or os.getenv("DATABASE_URL")
    if d:
        return d
    env = RAIZ / ".env"
    campos = {}
    if env.exists():
        for linha in env.read_text().splitlines():
            if "=" in linha and not linha.strip().startswith("#"):
                k, _, v = linha.partition("=")
                campos[k.strip()] = v.strip().strip('"').strip("'")
    porta = os.getenv("WBL_DB_PORT") or campos.get("WBL_DB_PORT", "5435")
    senha = campos.get("DB_PASSWORD", "")
    return f"host=127.0.0.1 port={porta} dbname=mercado user=postgres password={senha}"


def conta_no_banco(dsn: str) -> int:
    import psycopg

    with psycopg.connect(dsn) as c, c.cursor() as cur:
        cur.execute("SELECT count(*) FROM book WHERE preco >= 900000")
        return int(cur.fetchone()[0])


def limpa(dsn: str) -> None:
    import psycopg

    with psycopg.connect(dsn) as c, c.cursor() as cur:
        cur.execute("DELETE FROM book WHERE preco >= 900000")


def roda_um(linhas: int, ms: int, dsn: str,
            lote_override: float | None = None) -> dict:
    limpa(dsn)
    with tempfile.NamedTemporaryFile("w+", suffix=".txt", delete=False) as f:
        marca = f.name
    Path(marca).write_text("0")
    codigo = FILHO.format(raiz=str(RAIZ))
    args = [sys.executable, "-c", codigo, dsn, str(linhas), marca]
    if lote_override is not None:
        args.append(str(lote_override))
    p = subprocess.Popen(args,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(ms / 1000.0)
    # SIGKILL: sem drain, sem finally, sem sinal tratado.
    p.kill()
    p.wait(timeout=10)
    time.sleep(1.0)   # deixa o COPY em voo (se houver) terminar no servidor

    oferecidas = int(Path(marca).read_text() or 0)
    gravadas = conta_no_banco(dsn)
    Path(marca).unlink(missing_ok=True)
    return {"ms": ms, "oferecidas": oferecidas, "gravadas": gravadas,
            "perdidas": oferecidas - gravadas,
            "pct": round(100.0 * (oferecidas - gravadas) / oferecidas, 2)
            if oferecidas else 0.0}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--linhas", type=int, default=600)
    ap.add_argument("--ms", type=int, nargs="+",
                    default=[50, 100, 150, 250, 400])
    args = ap.parse_args()

    dsn = _dsn()
    print(f"LOTE_SEG em uso: "
          f"{__import__('winbookcore.banco', fromlist=['x']).LOTE_SEG}s")
    print(f"oferecendo {args.linhas} linhas, matando com SIGKILL\n")
    print(f"{'mata em':>8} {'oferecidas':>11} {'gravadas':>9} "
          f"{'perdidas':>9} {'perda %':>8}")
    for ms in args.ms:
        r = roda_um(args.linhas, ms, dsn)
        print(f"{r['ms']:>7}ms {r['oferecidas']:>11} {r['gravadas']:>9} "
              f"{r['perdidas']:>9} {r['pct']:>7}%")
    limpa(dsn)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
