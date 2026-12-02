"""Decomposição da perda em crash: buffer × transação em voo × recuperação.

POR QUE (02/12/2026, revisão do usuário)
    A primeira versão deste teste reportava um número só — "5, 24, 25
    eventos perdidos" — e eu concluí que o lote de 100 ms tinha resolvido.
    Está errado. Três coisas diferentes produzem perda e elas precisam ser
    separadas, porque cada uma tem uma correção diferente:

      1. BUFFER      o que está no `deque` e nunca foi enviado ao servidor.
                     Corrige com lote menor, ou WAL local.
      2. EM VOO      o COPY já enviado mas a transação não comitada. O
                     SIGKILL faz o PostgreSQL dar ROLLBACK: some no servidor,
                     não no cliente. Corrige com commit mais frequente
                     (autocommit) ou WAL — reconectar NÃO recupera.
      3. RECUPERAÇÃO o que some depois, por WAL/checkpoint/religação do
                     banco. Só se mede esperando o banco voltar e conferindo.

    E uma quarta coisa que eu NÃO medi e não posso afirmar:
      A. "COPY não é durável só porque `_grava` retornou" — correto. Aqui o
         servidor está com `synchronous_commit=on` e `fsync=on` (verificado
         com SHOW), então o commit É durável no disco dele. Isso vale para
         este servidor, esta configuração, hoje. Não é uma propriedade do
         código do projeto.

COMO MEDE
    Cada linha oferecida leva um `id` único e crescente (codificado no preço).
    Depois do crash:
      - oferecidas = último id escrito na marca (antes do SIGKILL)
      - no banco   = ids presentes após o banco estar acessível e estável
      - perdidas   = oferecidas - no_banco
    A diferença entre "gravadas segundo o cliente" e "no banco depois" é
    exatamente a perda em voo.

USO
    python research/teste_perda_decomposta.py --linhas 400 --ms 350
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

#: Faixa de preço usada como identificador. Preço real do WINZ26 é ~178000,
#: então >= 900000 não colide com dado real nem com outro teste.
BASE_ID = 900_000

FILHO = '''
import os, sys, time
sys.path.insert(0, {raiz!r} + "/core/python")
from winbookcore.banco import Gravador, LOTE_SEG
from datetime import datetime, timezone

dsn = sys.argv[1]
linhas_alvo = int(sys.argv[2])
marca = sys.argv[3]
lote = float(sys.argv[4]) if len(sys.argv) > 4 else LOTE_SEG

g = Gravador("WINZ26", dsn_url=dsn, lote_seg=lote, lote_max=100000)

# MARCA O QUE O CLIENTE ACHOU QUE GRAVOU.
#   Envolve `_grava` para contar as linhas que o cliente ENTREGOU ao
#   servidor. Sem isso não dá para separar "nunca enviado" (buffer) de
#   "enviado mas não comitado" (em voo) — os dois aparecem como perda.
_grava_orig = g._grava
entregues = [0]
def _grava_contando(arq, decs):
    n = _grava_orig(arq, decs)
    entregues[0] += int(n or 0)
    with open(marca + ".entregues", "w") as f:
        f.write(str(entregues[0]))
    return n
g._grava = _grava_contando

g.iniciar()
ts = datetime.now(timezone.utc)
for i in range(linhas_alvo):
    g._empurra_arquivo([(ts, "WINZ26", 1, i % 10, {base} + i, 10, 1,
                         999, 0, 0, 0)])
    with open(marca, "w") as f:
        f.write(str(i + 1))
    time.sleep(0.002)

time.sleep(5)
os._exit(0)
'''


def _dsn() -> str:
    d = os.getenv("DSN") or os.getenv("DATABASE_URL")
    if d:
        return d
    campos = {}
    env = RAIZ / ".env"
    if env.exists():
        for linha in env.read_text().splitlines():
            if "=" in linha and not linha.strip().startswith("#"):
                k, _, v = linha.partition("=")
                campos[k.strip()] = v.strip().strip('"').strip("'")
    porta = os.getenv("WBL_DB_PORT") or campos.get("WBL_DB_PORT", "5435")
    return (f"host=127.0.0.1 port={porta} dbname=mercado user=postgres "
            f"password={campos.get('DB_PASSWORD', '')}")


def _conta(dsn: str) -> int:
    import psycopg

    with psycopg.connect(dsn, autocommit=True) as c, c.cursor() as cur:
        cur.execute("SELECT count(*) FROM book WHERE preco >= %s", (BASE_ID,))
        return int(cur.fetchone()[0])


def _limpa(dsn: str) -> None:
    import psycopg

    with psycopg.connect(dsn, autocommit=True) as c, c.cursor() as cur:
        cur.execute("DELETE FROM book WHERE preco >= %s", (BASE_ID,))


def _espera_estavel(dsn: str, quieto_s: float = 1.0,
                    limite_s: float = 15.0) -> int:
    """Espera a contagem parar de mudar — o banco concluiu a recuperação.

    Contar logo após o crash mede o estado transitório: WAL em replay, ou
    checkpoint ainda pendente. O número que importa é o de DEPOIS que a
    contagem estabiliza — por isso espera, não dorme um tempo fixo.
    """
    anterior, estavel = -1, 0.0
    t0 = time.time()
    while time.time() - t0 < limite_s:
        atual = _conta(dsn)
        if atual == anterior:
            estavel += 0.25
            if estavel >= quieto_s:
                return atual
        else:
            anterior, estavel = atual, 0.0
        time.sleep(0.25)
    return _conta(dsn)


def roda_um(linhas: int, ms: int, dsn: str, lote: float) -> dict:
    _limpa(dsn)
    with tempfile.NamedTemporaryFile("w+", suffix=".txt", delete=False) as f:
        marca = f.name
    Path(marca).write_text("0")
    Path(marca + ".entregues").write_text("0")

    codigo = FILHO.format(raiz=str(RAIZ), base=BASE_ID)
    p = subprocess.Popen([sys.executable, "-c", codigo, dsn, str(linhas),
                          marca, str(lote)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(ms / 1000.0)
    # ESPERA O FILHO COMECAR A PRODUZIR, depois conta `ms`.
    #   `time.sleep(ms)` logo apos o Popen mede o startup do interpretador
    #   (import psycopg + winbookcore ~200 ms) e nao a coleta: com --ms 200 o
    #   filho nem tinha oferecido uma linha. Esperar a marca sair de zero
    #   alinha o relogio com o que se quer medir.
    t_espera = time.time()
    while time.time() - t_espera < 10:
        try:
            if int(Path(marca).read_text() or 0) > 0:
                break
        except (OSError, ValueError):
            pass
        time.sleep(0.005)
    time.sleep(ms / 1000.0)       # agora sim: ms de producao real
    p.kill()                      # SIGKILL: sem drain, sem finally
    p.wait(timeout=10)

    oferecidas = int(Path(marca).read_text() or 0)
    # O que o CLIENTE entregou ao servidor antes de morrer.
    entregues = int((Path(marca + ".entregues").read_text() or "0")
                    if Path(marca + ".entregues").exists() else 0)
    no_banco = _espera_estavel(dsn)   # após a recuperação, não no transiente

    Path(marca).unlink(missing_ok=True)
    Path(marca + ".entregues").unlink(missing_ok=True)
    return {
        "ms": ms, "lote": lote,
        "oferecidas": oferecidas,
        "no_buffer": oferecidas - entregues,   # nunca saiu do cliente
        "entregues": entregues,                # COPY enviado
        "em_voo": entregues - no_banco,        # enviado, rollback no crash
        "no_banco": no_banco,                  # sobreviveu à recuperação
        "perda_total": oferecidas - no_banco,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--linhas", type=int, default=400)
    ap.add_argument("--ms", type=int, nargs="+", default=[200, 350, 500, 800])
    ap.add_argument("--lotes", type=float, nargs="+", default=[1.0, 0.1])
    args = ap.parse_args()

    dsn = _dsn()
    print(f"{'lote':>6} {'mata':>6} {'oferec':>7} {'buffer':>7} "
          f"{'enviado':>8} {'voo':>6} {'no banco':>9} {'perda':>6}")
    for lote in args.lotes:
        for ms in args.ms:
            r = roda_um(args.linhas, ms, dsn, lote)
            print(f"{r['lote']:>5}s {r['ms']:>5}ms {r['oferecidas']:>7} "
                  f"{r['no_buffer']:>7} {r['entregues']:>8} "
                  f"{r['em_voo']:>6} {r['no_banco']:>9} {r['perda_total']:>6}")
    _limpa(dsn)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
