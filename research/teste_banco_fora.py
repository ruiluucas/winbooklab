"""P1: PostgreSQL indisponível por tempo prolongado — o gravador sobrevive?

POR QUE (02/12/2026, pedido da revisão)
    O gravador devolve ao buffer quando o COPY falha. Mas `_empurra_arquivo`
    aplica `TETO_LINHAS` e DESCARTA o excedente. Então "devolve ao buffer" e
    "não perde" são coisas diferentes quando a indisponibilidade dura o
    bastante para encher o teto.

    A pergunta que decide a arquitetura: o gravador sobrevive a uma queda
    PROLONGADA do PostgreSQL, ou depende de o banco voltar antes do teto?

ETAPAS (as seis da revisão)
    1. banco funcionando, gravador ativo
    2. banco para (container parado)
    3. eventos continuam chegando — o caminho crítico NÃO pode bloquear
    4. banco volta
    5. mede recuperação: tempo até zerar o backlog
    6. compara origem × banco por identificador

CRITÉRIOS DE APROVAÇÃO
    - nenhum descarte silencioso  -> `descartados` tem de ser contado
    - nenhuma duplicação          -> cardinalidade de ids igual ao enviado
    - ordem temporal preservada   -> ids em ordem crescente no banco
    - backpressure explícito      -> teto respeitado e contado
    - recuperação não bloqueia    -> ingestão continua durante a queda
    - métricas de backlog e tempo de recuperação

MODO DE USO
    python research/teste_banco_fora.py --segundos 60
    python research/teste_banco_fora.py --segundos 60 --teto 5000   # teste de
        capacidade: força o teto a ser atingido para ver a política de descarte

    O script PARA e RELIGA o container `wbl-db`. É uma operação sobre
    infraestrutura local desta máquina — não roda em CI sem `docker`.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "core" / "python"))

#: Faixa de preço como identificador. Preço real do WINZ26 ~178000; nenhum
#: dado real ou de outro teste cai aqui.
BASE_ID = 950_000


def _dsn() -> str:
    import os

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


def _docker(*args: str, timeout: int = 120) -> tuple[int, str]:
    r = subprocess.run(["docker", "compose", *args], cwd=RAIZ,
                       capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr).strip()


def _ids_no_banco(dsn: str) -> list[int]:
    """Ids presentes, em ordem. `id = preco - BASE_ID`."""
    import psycopg

    with psycopg.connect(dsn, autocommit=True, connect_timeout=5) as c:
        with c.cursor() as cur:
            cur.execute("SELECT preco FROM book WHERE preco >= %s "
                        "ORDER BY preco", (BASE_ID,))
            return [int(p) - BASE_ID for (p,) in cur.fetchall()]


def _limpa(dsn: str) -> None:
    import psycopg

    with psycopg.connect(dsn, autocommit=True, connect_timeout=5) as c:
        with c.cursor() as cur:
            cur.execute("DELETE FROM book WHERE preco >= %s", (BASE_ID,))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--segundos", type=int, default=60,
                    help="duração da indisponibilidade")
    ap.add_argument("--teto", type=int, default=None,
                    help="força TETO_LINHAS para testar a política de descarte")
    args = ap.parse_args()

    import winbookcore.banco as B
    from winbookcore.banco import Gravador

    # O TETO VAI COMO ARGUMENTO, não por `B.TETO_LINHAS`.
    #   `teto=TETO_LINHAS` é DEFAULT DE PARÂMETRO: o valor é avaliado UMA vez,
    #   na definição da função. Setar `B.TETO_LINHAS = 5000` depois não muda
    #   nada — medido: `self.teto` continuava 200000. O primeiro teste de
    #   capacidade rodou com teto de 200k e "passou" sem testar capacidade
    #   nenhuma.
    if args.teto:
        print(f"TETO_LINHAS forçado para {args.teto:,} (teste de capacidade)")

    dsn = _dsn()
    _limpa(dsn)

    g = Gravador("WINZ26", dsn_url=dsn, lote_seg=0.1, lote_max=100_000,
                 teto=args.teto if args.teto else B.TETO_LINHAS)
    print(f"gravador: teto={g.teto:,} linhas (confirmado no objeto)")
    g.iniciar()
    ts = datetime.now(timezone.utc)

    oferecidos = 0
    bloqueios: list[float] = []
    parar = threading.Event()

    def produz() -> None:
        """Ingestão contínua a ~500 linhas/s. Mede o tempo de cada `empurra`."""
        nonlocal oferecidos
        while not parar.is_set():
            t0 = time.perf_counter()
            g._empurra_arquivo([(ts, "WINZ26", 1, 0, BASE_ID + oferecidos, 10,
                                 1, 999, 0, 0, 0)])
            bloqueios.append((time.perf_counter() - t0) * 1000)
            oferecidos += 1
            time.sleep(0.002)

    prod = threading.Thread(target=produz, daemon=True)
    prod.start()

    # --- ETAPA 1: banco no ar ---
    time.sleep(2)
    antes_queda = oferecidos
    print(f"\n[1] banco no ar: {antes_queda} linhas oferecidas")

    # --- ETAPA 2: derruba ---
    print(f"[2] parando wbl-db por {args.segundos}s...")
    rc, out = _docker("stop", "db")
    print(f"    docker stop -> rc={rc} {out[:80] if out else ''}")

    # --- ETAPA 3: continua recebendo ---
    t_queda = time.perf_counter()
    time.sleep(args.segundos)
    durante = oferecidos - antes_queda
    pior_bloqueio = max(bloqueios) if bloqueios else 0.0
    print(f"[3] durante a queda: +{durante} linhas, "
          f"maior bloqueio num empurra = {pior_bloqueio:.3f} ms")
    print(f"    descartados ate agora: {g.descartados:,}")

    # --- ETAPA 4: volta ---
    print("[4] religando wbl-db...")
    t_volta = time.perf_counter()
    rc, out = _docker("start", "db")
    print(f"    docker start -> rc={rc}")

    # --- ETAPA 5: recuperação ---
    print("[5] aguardando recuperação...")
    recuperado_s = None
    for _ in range(180):
        time.sleep(1.0)
        try:
            _ids_no_banco(dsn)
            recuperado_s = time.perf_counter() - t_volta
            break
        except Exception:  # noqa: BLE001 — banco ainda subindo
            continue
    print(f"    banco aceitou conexão em {recuperado_s}s" if recuperado_s
          else "    banco NAO voltou em 180s")

    # DRENAGEM DO BACKLOG — pelo GAP, nao pela contagem absoluta.
    #   A primeira versao esperava a contagem do banco "estabilizar". Com o
    #   produtor ativo (500 linhas/s) isso NUNCA acontece: o banco cresce a
    #   mesma taxa e o gap fica constante. O teste concluia "backlog nao
    #   drenou em 300s" com tudo ja gravado — falso negativo do instrumento.
    #   O que importa e `oferecidos - no_banco` chegar perto de zero.
    backlog_zerado_s = None
    for _ in range(300):
        time.sleep(1.0)
        try:
            juntos = len(_ids_no_banco(dsn))
        except Exception:  # noqa: BLE001
            continue
        # DESCONTA O DESCARTE. Linha descartada pelo teto nunca chega ao
        # banco — esperar `oferecidos - no_banco` perto de zero seria esperar
        # o impossível. O que se quer saber é se o que NÃO foi descartado
        # chegou: `(oferecidos - descartados) - no_banco`.
        pendente = (oferecidos - g.descartados) - juntos
        if pendente <= 100:   # gap residual de 1 lote
            backlog_zerado_s = time.perf_counter() - t_volta
            break
    print(f"    backlog drenado em {backlog_zerado_s}s"
          if backlog_zerado_s else "    backlog NAO drenou em 300s")

    parar.set()
    prod.join(timeout=5)
    time.sleep(1.0)

    # --- ETAPA 6: compara origem × banco ---
    ids = _ids_no_banco(dsn)
    perdidos = oferecidos - len(ids)
    duplicados = len(ids) - len(set(ids))
    fora_de_ordem = sum(1 for a, b in zip(ids, ids[1:]) if b <= a)

    print("\n" + "=" * 62)
    print(f"  oferecidos           {oferecidos:>10,}")
    print(f"  no banco             {len(ids):>10,}")
    print(f"  PERDIDOS             {perdidos:>10,}")
    print(f"  duplicados           {duplicados:>10,}")
    print(f"  fora de ordem        {fora_de_ordem:>10,}")
    print(f"  descartados (cliente){g.descartados:>10,}")
    print(f"  maior bloqueio       {pior_bloqueio:>10.3f} ms")
    print(f"  queda durou          {args.segundos:>10,} s")
    print(f"  drenagem             {backlog_zerado_s or 0:>10.1f} s")
    print("=" * 62)

    # Critérios de aprovação
    falhas = []
    if duplicados:
        falhas.append(f"DUPLICAÇÃO: {duplicados} registros repetidos")
    if fora_de_ordem:
        falhas.append(f"INVERSÃO TEMPORAL: {fora_de_ordem} pares fora de ordem")
    if perdidos != g.descartados:
        falhas.append(
            f"DESCARTE NÃO EXPLICADO: {perdidos} perdidos mas o contador "
            f"registra {g.descartados} — perda silenciosa")
    if pior_bloqueio > 100:
        falhas.append(f"BLOQUEIO DO CAMINHO CRÍTICO: {pior_bloqueio:.1f} ms "
                      f"num empurra (orçamento do ciclo é 100 ms)")

    if falhas:
        print("\nREPROVADO:")
        for f in falhas:
            print(f"  - {f}")
    else:
        print("\nAPROVADO nos critérios medidos.")
        if perdidos:
            print(f"  ({perdidos} linhas descartadas pelo TETO, todas "
                  f"CONTADAS — backpressure explícito, não silencioso)")
    _limpa(dsn)
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(main())
