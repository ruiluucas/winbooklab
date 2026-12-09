"""Roda a A9 real sobre um dia do banco e gera o REPLAY do app (08/12/2026).

O QUE O APP PRECISA PARA MOSTRAR ENTRADA E SAÍDA
    `indice.json.trades[]` com, por operação:
        ts_entrada, entrada, saida, direcao, resultado, motivo,
        risco_pts, mfe, mae, pontos_liquidos, origem

    O app desenha seta de entrada, linha de alvo/stop e pino de saída.

COMO A A9 É EXERCITADA
    `SessaoA9` é a MESMA classe do core ao vivo. Aqui é alimentada em ordem
    cronológica com o book e a fita do banco.

    TRÊS COISAS QUE FALTAVAM E FAZIAM O RESULTADO MENTIR (medido 07/12/2026)

      1. `passo()` NUNCA ERA CHAMADO.
         O docstring dele diz "deve ser chamado no mesmo ritmo do coletor
         (~10/s)", e nenhum ponto do código o chama. Sem ele a sessão liga,
         acumula mid e NUNCA decide — o "0 trades" não era mercado parado.

      2. PREENCHIMENTO NO MID.
         Sem `latencia_execucao_ms`, `_procura_entrada` abre no MID. Mid não é
         preço tocável: numa venda o book oferece o bid, ~2,5 pts abaixo.

      3. RELÓGIO REAL EM VEZ DO RELÓGIO DO DADO.
         A latência agenda a execução em `agora + 100 ms` usando o relógio da
         sessão. Com `time.time()`, os eventos de 08/12 ficavam meses no
         passado e o preenchimento no futuro: 659 sinais, 0 execuções.

    Efeito dos três juntos, medida sobre o banco de 08/12:
        mid  : 68 trades,  -578,3 pts,  -8,50/op, 42,6% acerto
        bid  : 65 trades, -1194,0 pts, -18,37/op, 36,9% acerto

    A diferença NÃO é um deslocamento constante: muda quais sinais disparam e
    quais stops são tocados. Por isso o resultado de cada operação muda.

ESTRUTURA
    As etapas de montagem de colunas/blocos vêm de `gerar_replay.py` — mesmo
    formato de arquivo, uma implementação só. Aqui fica o que é exclusivo: a
    rodada da A9 e a conversão dos trades.

USO
    DSN='...' python research/gerar_replay_a9.py
"""
from __future__ import annotations

import datetime
import json
import os
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import conta_absorcao_exaustao as contador  # noqa: E402
from gerar_replay import (  # noqa: E402
    BLOCO_MIN, DIA, DIA_ISO, FIM, INI, SAIDA, TZ, _blocos, _colunas,
    _perfil_dev, _snapshots, _volume_profile,
)
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio.parametros import CUSTO  # noqa: E402

# Latência de execução — MESMO valor do core ao vivo (`infra/wiring.py`).
# Replay, pesquisa e produção têm de medir o mesmo sistema.
LATENCIA_MS = 100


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


def _roda_a9(ticks, snaps) -> SessaoA9:
    """Sessão da A9 com relógio determinístico, sobre book + fita."""
    sessao = SessaoA9("WINZ26", modo="paper", latencia_execucao_ms=LATENCIA_MS)
    # Relógio = instante do evento corrente. `_procura_entrada` agenda a
    # execução em `agora + latência`; sem isto a sessão usaria `time.time()`,
    # os eventos do dia ficariam no passado e o preenchimento, no futuro.
    sessao._relogio = lambda _t=0.0: _t
    sessao.ligar("paper", None)

    merged: list[tuple[float, str, object]] = []
    for s in snaps:
        merged.append((s.ts.timestamp(), "snap", s))
    for ts, _last, vol, _lado, *_ in ticks:
        merged.append((ts.timestamp(), "tick", (_lado, vol)))
    merged.sort(key=lambda x: x[0])

    for t, tipo, obj in merged:
        sessao._relogio = lambda _t=t: _t  # noqa: B023 — default amarra o t
        if tipo == "snap":
            sessao.empurra_snapshot(obj, t)
            sessao.passo()          # quem AVALIA entrada e saída
        else:
            lado, vol = obj
            sessao.empurra_tick(t, lado or 0, vol)
    return sessao


def _para_replay(trades, fuso) -> list[dict]:
    """Converte `sessao.trades` no formato `trades` do indice.json."""
    def iso(t_ep: float) -> str:
        return datetime.datetime.fromtimestamp(t_ep, fuso).isoformat()

    saida: list[dict] = []
    for i, t in enumerate(trades, 1):
        abre, fecha = t.get("abre"), t.get("fecha")
        saida.append({
            "sessao_id": DIA_ISO,
            "ordem_na_sessao": i,
            "ts_entrada": iso(abre) if abre else None,
            "ts_saida": iso(fecha) if fecha else None,
            "entrada": t.get("entrada"),
            "saida": t.get("saida"),
            "direcao": t.get("direcao"),
            "resultado": t.get("motivo", "-"),
            "motivo": t.get("motivo", "-"),
            "risco_pts": None,      # a A9 usa alvo/stop em pct da pernada
            "mfe": 0.0,
            "mae": 0.0,
            "pontos_liquidos": t.get("pnl"),
            "bruto": t.get("bruto"),
            "dur_s": t.get("dur"),
            "reancorado": False,
            "origem": "A9",
        })
    return saida


def _resumo(trades, fuso) -> None:
    pnls = [t.get("pnl") or 0.0 for t in trades]
    total = sum(pnls)
    n = len(trades) or 1
    acertos = sum(1 for x in pnls if x > 0)
    bruto = sum(t.get("bruto") or 0.0 for t in trades)
    print()
    print("=" * 62)
    print(f"A9 EM {DIA_ISO}   custo {CUSTO} pts/op   latência {LATENCIA_MS} ms")
    print("=" * 62)
    print(f"  trades   : {len(trades)}")
    print(f"  total    : {total:+.1f} pts")
    print(f"  por op   : {total / n:+.2f} pts")
    print(f"  bruto    : {bruto:+.1f} pts ({bruto / n:+.2f}/op)")
    print(f"  custo    : {total - bruto:+.1f} pts")
    print(f"  acerto   : {100 * acertos / n:.1f}%")
    if pnls:
        print(f"  melhor   : {max(pnls):+.1f}  pior: {min(pnls):+.1f}")


def _normaliza_ticks(ticks) -> list[tuple]:
    """(ts, last, volume, lado) -> (ts, last, volume, compra, venda).

    As funções de montagem (`_colunas`, `_perfil_dev`, `_volume_profile`) vêm
    de `gerar_replay.py` e esperam o formato de 5 campos. Esta consulta traz 4.
    Normalizar aqui deixa a assinatura das funções compartilhada com uma forma
    só — o contrário foi o `ValueError: expected 5, got 4` de 08/12/2026.
    """
    saida = []
    for linha in ticks:
        if len(linha) >= 5:
            saida.append(tuple(linha[:5]))
            continue
        ts, last, vol, lado = linha[0], linha[1], linha[2], linha[3]
        compra = float(vol) if lado == 1 else 0.0
        venda = float(vol) if lado == -1 else 0.0
        saida.append((ts, last, vol, compra, venda))
    return saida


def principal() -> int:
    print("lendo do banco...", flush=True)
    ticks_cru, brutos = _le_banco()
    ticks = _normaliza_ticks(ticks_cru)
    print(f"  {len(ticks):,} ticks, {len(brutos):,} níveis", flush=True)

    snaps = _snapshots(brutos)
    print(f"  {len(snaps):,} snapshots", flush=True)

    print(f"rodando a A9 (latência {LATENCIA_MS} ms)...", flush=True)
    # `_roda_a9` precisa do LADO (campo 4 cru) — depois de `_normaliza_ticks`
    # esse campo vira `compra`, e passar a lista normalizada faria a sessão
    # ler 4.0 como se fosse lado. Foi o que produziu 139 trades em vez de 65
    # em 08/12/2026: agressão completamente distorcida.
    sessao = _roda_a9(ticks_cru, snaps)
    trades = sessao.trades
    print(f"  {len(trades)} trades fechados", flush=True)

    print("montando colunas...", flush=True)
    ordenadas = _colunas(ticks, snaps)
    poc, hvn, lvn = _volume_profile(
        [(float(l), float(v)) for _, l, v, *_ in ticks])

    blocos = _blocos(ordenadas, SAIDA)
    trades_out = _para_replay(trades, TZ)
    indice = {
        "dia": DIA_ISO, "symbol": "WINZ26",
        "gerado": datetime.datetime.now(TZ).isoformat(timespec="seconds"),
        "refDia": {"poc": poc, "hvn": hvn, "lvn": lvn},
        "perfilDev": _perfil_dev(ticks),
        "blocos": blocos,
        "trades": trades_out,
        "origem": (f"A9 real (SessaoA9, paper) sobre o banco 08/12 09:30-16:00; "
                   f"custo {CUSTO} pts/op descontado; "
                   f"latencia_execucao_ms={LATENCIA_MS} (preenchimento no "
                   f"ask/bid, nao no mid); gerado por research/gerar_replay_a9.py"),
    }
    with open(os.path.join(SAIDA, "indice.json"), "w", encoding="utf-8") as f:
        json.dump(indice, f, separators=(",", ":"))

    _resumo(trades, TZ)
    print()
    print(f"REPLAY: {SAIDA}")
    print(f"  {len(blocos)} blocos, {sum(b['colunas'] for b in blocos):,} colunas, "
          f"{sum(b['kb'] for b in blocos):,} KB")
    print(f"  {len(trades_out)} trades da A9 marcados")
    print(f"  POC {poc:.0f} | HVN {len(hvn)} | LVN {len(lvn)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
