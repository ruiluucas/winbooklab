"""Sensibilidade da A9 aos parâmetros de alvo e stop, sobre o dia 08/12.

POR QUE ISTO EXISTE (08/12/2026)

    A A9 em 08/12, com preenchimento correto no bid/ask:
        65 trades | -1194,0 pts | -18,37/op | 36,9% acerto
        t-stat da média = -1,78  -> NÃO distinguível de zero a 95%

    Um dia com 65 trades não sustenta conclusão. E o banco tem SÓ esse dia: não
    existe segundo dia de `tick`/`book` para rodar. Então a pergunta que resta e
    que os dados AINDA permitem responder é:

        o resultado é sensibilidade a parâmetro, ou é a estratégia?

    Se mexer em alvo/stop muda o sinal do resultado, é lá que está a fragilidade.
    Se o resultado fica negativo em toda a vizinhança dos parâmetros ATUAIS
    (ALVO_PCT=60, STOP_PCT=30), a evidência aponta para a estratégia, não para a
    calibragem.

O QUE ESTE SCRIPT **NÃO** FAZ

    Não busca a melhor configuração. Escolher o máximo de uma grade sobre 65
    trades é overfitting puro: com 25 combinações, uma vai parecer boa por sorte.
    O que se reporta é o SINAL e a FAIXA, não o ótimo.

    Também não muda `PERNADAS_MIN`, `CAMPO` nem `FATOR_AGRESSAO`: esses definem
    QUANDO entra, não quanto arrisca. Mexer neles muda a amostra inteira e exigiria
    controle próprio.

MEDIDA

    Para cada (alvo_pct, stop_pct) na grade:
        - roda a SessaoA9 real sobre o dia, com latência de execução
        - coleta trades, total, média, acerto
    Reporta quantas combinações fecham com média > 0.

USO
    DSN='...' python research/sensibilidade_a9.py
"""
from __future__ import annotations

import datetime
import os
import statistics
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import conta_absorcao_exaustao as contador  # noqa: E402
from gerar_replay import DIA_ISO, FIM, INI, _snapshots  # noqa: E402
from winbookcore.aplicacao import sessao as modulo_sessao  # noqa: E402
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio.parametros import CUSTO  # noqa: E402

LATENCIA_MS = 100

# A grade. O centro dela são os valores ATUAIS de produção (60/30, em
# `dominio/parametros.py`). Não é uma busca: é um mapa da vizinhança.
GRADE_ALVO = [40, 50, 60, 70, 80]
GRADE_STOP = [20, 30, 40, 50, 60]


def _le_banco():
    with contador._conecta() as con, con.cursor() as cur:
        cur.execute("""
            SELECT ts, last, volume, lado_inferido
            FROM tick
            WHERE ts >= %s AND ts <= %s AND last > 0 AND volume > 0
            ORDER BY ts
        """, (INI, FIM))
        ticks = cur.fetchall()
        cur.execute("""
            SELECT t_recv_ns, ts, lado, nivel, preco, volume
            FROM book WHERE ts >= %s AND ts <= %s
            ORDER BY t_recv_ns, lado DESC, nivel ASC
        """, (INI, FIM))
        brutos = cur.fetchall()
    return ticks, brutos


def _roda(ticks, snaps, alvo_pct: int, stop_pct: int) -> list[dict]:
    """Uma passada da A9 com (alvo_pct, stop_pct) fixados.

    Os percentis são CONSTANTES do módulo `sessao` (importadas no topo). Em vez
    de alterar `parametros.py`, substitui-se o valor no módulo da sessão — o
    único lugar que o consome.
    """
    antigo_alvo = modulo_sessao.ALVO_PCT
    antigo_stop = modulo_sessao.STOP_PCT
    modulo_sessao.ALVO_PCT = alvo_pct
    modulo_sessao.STOP_PCT = stop_pct
    try:
        s = SessaoA9("WINZ26", modo="paper", latencia_execucao_ms=LATENCIA_MS)
        s._relogio = lambda _t=0.0: _t
        s.ligar("paper", None)

        merged: list[tuple[float, str, object]] = []
        for snap in snaps:
            merged.append((snap.ts.timestamp(), "snap", snap))
        for ts, _last, vol, lado in ticks:
            merged.append((ts.timestamp(), "tick", (lado, vol)))
        merged.sort(key=lambda x: x[0])

        for t, tipo, obj in merged:
            s._relogio = lambda _t=t: _t  # noqa: B023 — default amarra o t
            if tipo == "snap":
                s.empurra_snapshot(obj, t)
                s.passo()
            else:
                lado, vol = obj
                s.empurra_tick(t, lado or 0, vol)
        return list(s.trades)
    finally:
        modulo_sessao.ALVO_PCT = antigo_alvo
        modulo_sessao.STOP_PCT = antigo_stop


def _resumo(trades) -> dict:
    pnls = [t.get("pnl") or 0.0 for t in trades]
    n = len(pnls)
    if not n:
        return {"n": 0, "total": 0.0, "media": 0.0, "acerto": 0.0, "t": 0.0}
    media = statistics.mean(pnls)
    dp = statistics.stdev(pnls) if n > 1 else 0.0
    t_stat = media / (dp / n ** 0.5) if dp > 0 else 0.0
    return {
        "n": n,
        "total": sum(pnls),
        "media": media,
        "acerto": 100.0 * sum(1 for x in pnls if x > 0) / n,
        "t": t_stat,
    }


def principal() -> int:
    print(f"lendo o banco ({DIA_ISO})...", flush=True)
    ticks, brutos = _le_banco()
    snaps = _snapshots(brutos)
    print(f"  {len(ticks):,} ticks, {len(snaps):,} snapshots", flush=True)
    print(f"  custo {CUSTO} pts/op, latência {LATENCIA_MS} ms", flush=True)
    print(flush=True)

    linhas = []
    for alvo in GRADE_ALVO:
        for stop in GRADE_STOP:
            r = _resumo(_roda(ticks, snaps, alvo, stop))
            linhas.append((alvo, stop, r))
            marca = "  <== ATUAL" if (alvo, stop) == (60, 30) else ""
            print(f"  alvo p{alvo:<3d} stop p{stop:<3d} | n={r['n']:3d} "
                  f"total={r['total']:+9.1f} media={r['media']:+7.2f} "
                  f"acerto={r['acerto']:4.1f}% t={r['t']:+5.2f}{marca}",
                  flush=True)

    positivas = [x for x in linhas if x[2]["media"] > 0]
    significativas = [x for x in linhas if x[2]["t"] > 2.0]

    print()
    print("=" * 70)
    print(f"GRADE {len(linhas)} combinações")
    print("=" * 70)
    print(f"  média > 0        : {len(positivas):3d} de {len(linhas)}")
    print(f"  t-stat > 2 (>0)  : {len(significativas):3d} de {len(linhas)}")
    if positivas:
        print("  melhores por média:")
        for alvo, stop, r in sorted(positivas, key=lambda x: -x[2]["media"])[:5]:
            print(f"    p{alvo}/p{stop}: media {r['media']:+.2f} "
                  f"n={r['n']} acerto {r['acerto']:.1f}% t={r['t']:+.2f}")
    print()
    print("LEITURA: se NENHUMA combinação da vizinhança fecha positivo, a")
    print("evidência aponta para a estratégia, não para a calibragem. Se ALGUMA")
    print("fecha, ela NÃO foi escolhida por ser a melhor — foi apenas vista, e")
    print("escolhê-la sobre 65 trades seria overfitting.")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
