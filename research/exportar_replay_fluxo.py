"""Exporta replay do app com os trades da Fluxo Estrutural marcados.

MEDIÇÃO (09/12/2026)

    Reproduz a MESMA sequência de `gerar_replay.principal()` chamando as
    funções reais do módulo (`_snapshots(brutos)`, `_colunas(ticks, snaps)`,
    `_blocos(ordenadas, SAIDA)`, `_perfil_dev(ticks)`) — não reescreve o
    formato do app, que depende de `indice.json` + `bloco_XX.json` com
    colunas por segundo.

    Tentativa anterior: assumi `gerar_replay._principal_corpo(cur, ...)`.
    Não existe — `principal()` é monolítica com `DIA`/`INI`/`FIM` globais.
    Assumir a assinatura em vez de ler custou uma rodada.

    Os `trades` do `indice.json` recebem DUAS séries:
        origem "fluxo_estrutural"  os trades reais da estrategia
        origem "aleatorio"         o controle pareado, para comparacao visual

    O controle entra no replay de proposito: ver as entradas aleatorias ao
    lado das da estrategia e o teste mais direto de "isto e edge ou e o dia".

USO
    DSN='...' python research/exportar_replay_fluxo.py --data 2026-12-08
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import fluxo_estrutural as FE  # noqa: E402
import gerar_replay as G  # noqa: E402
import motor_v2_microestrutura as M  # noqa: E402


def _consulta(cur, ini, fim):
    """Ticks no formato de `M.carrega_ticks` (ts, last, volume, lado) e book
    no formato de `M.carrega_book` (t_recv_ns, ts, lado, nivel, preco, volume).

    MEDIDO (09/12/2026): a versão anterior devolvia `compra`/`venda` no lugar
    de `lado` — formato de `gerar_replay`, não do motor. `monta_sensores` faz
    `ticks["lado"]` e caía em `KeyError: 'lado'` sempre que o exportador
    tentava montar os sensores. O erro nunca apareceu antes porque o exportador
    só chamava `FE.carrega`, que usa `M.carrega_ticks` (correto).
    """
    # 5 colunas no formato de `gerar_replay._colunas` (ts, last, volume,
    # compra, venda) MAIS `lado` para `monta_sensores`. Os dois consumidores
    # querem formatos diferentes; servir os dois numa query só é barato e
    # evita a classe de erro que já custou uma rodada (KeyError 'lado').
    cur.execute("""
        SELECT ts, last, volume,
               CASE WHEN lado_inferido = 1 THEN volume ELSE 0 END,
               CASE WHEN lado_inferido = -1 THEN volume ELSE 0 END,
               CASE WHEN lado_inferido = 1 THEN 1
                    WHEN lado_inferido = -1 THEN -1
                    ELSE 0 END AS lado
        FROM tick WHERE ts >= %s AND ts <= %s AND last > 0 AND volume > 0
        ORDER BY ts
    """, (ini, fim))
    ticks = cur.fetchall()
    cur.execute("""
        SELECT t_recv_ns, ts, lado, nivel, preco, volume
        FROM book WHERE ts >= %s AND ts <= %s
        ORDER BY t_recv_ns, lado DESC, nivel ASC
    """, (ini, fim))
    brutos = cur.fetchall()
    return ticks, brutos


def trade_para_replay(t: dict, ordem: int) -> dict:
    """Converte um trade da estrategia no formato `trades` do indice.json.

    CONTRATO MEDIDO EM `app/data/replay/20261123/indice.json` (o que o app
    renderiza), nao suposto. Tres divergencias faziam o app DESCARTAR todos
    os trades silenciosamente (medido 09/12/2026: replay com 75 trades no
    JSON e ZERO no grafico):

        campo        novembro (funciona)   eu escrevia (quebrava)
        direcao      -1 / 1 (numero)       "compra" / "venda"
        resultado    "stop" / "alvo"       "gain" / "loss"
        ts_saida     presente              AUSENTE

    `direcao` numerica e a mesma convencao do dominio (`LADO_BID`/`LADO_ASK`,
    2 e 1 no MT5) — o app usa o sinal para escolher a cor e o lado da seta.
    `resultado` e o MOTIVO da saida, nao lucro/prejuizo: e o que rotula a
    marca no grafico.
    """
    d = t["direcao"]
    return {
        "sessao_id": t["ts_sinal"].strftime("%Y-%m-%d"),
        "ordem_na_sessao": ordem,
        "ts_entrada": t["ts_sinal"].isoformat(),
        "ts_saida": t["ts_fill"].isoformat(),
        "entrada": float(t["preco_fill"]),
        "saida": float(t["preco_fill"] + t["bruto"] * d),
        # -1 venda / +1 compra — convencao do app (ver docstring)
        "direcao": int(d),
        "resultado": str(t["motivo"]),
        "motivo": str(t["motivo"]),
        "risco_pts": round(float(t["alvo"]), 1),
        "mfe": round(float(t["mfe"]), 1),
        "mae": round(float(t["mae"]), 1),
        "pontos_liquidos": round(float(t["bruto"]) - FE.C_PASSIVO, 2),
        "nivel": round(float(t["nivel"]), 1) if t["nivel"] is not None else None,
        "estado_book": int(t["estado"]),
        "reancorado": False,
        "origem": "fluxo_estrutural",
    }


def controle_para_replay(s, p, gaps, limite=40) -> list[dict]:
    """Entradas aleatorias, mesma geometria, para ver no grafico."""
    rng = np.random.default_rng(20261209)
    idx = list(range(10, len(s) - 2))
    out = []
    for k in range(limite):
        d = 1 if k % 2 == 0 else -1
        i = int(rng.choice(idx))
        r = FE.saida(s, i, d, p.stop_pts, 60.0, 900, gaps)
        if r is None:
            continue
        ts = s.index[i]
        out.append({
            "sessao_id": ts.strftime("%Y-%m-%d"),
            "ordem_na_sessao": 1000 + k,
            "ts_entrada": ts.isoformat(),
            "entrada": float(s["mid"].iloc[i]),
            "saida": float(s["mid"].iloc[r["i_sai"]]),
            "direcao": int(d),          # -1/+1, igual a estrategia
            "resultado": str(r["motivo"]),
            "motivo": str(r["motivo"]),
            "ts_saida": s.index[r["i_sai"]].isoformat(),
            "risco_pts": 60.0,
            "mfe": round(float(r["mfe"]), 1),
            "mae": round(float(r["mae"]), 1),
            "pontos_liquidos": round(float(r["bruto"]) - FE.C_PASSIVO, 2),
            "nivel": None,
            "estado_book": None,
            "reancorado": False,
            "origem": "aleatorio",
        })
    return out


def _janela_real(cur, iso) -> tuple:
    """Primeiro e último tick do dia, com 1 min de folga em cada ponta.

    O relatório de simulação roda sobre o dia inteiro; o replay tem de usar
    a MESMA janela, senão a contagem diverge (medido 3× em 09/12/2026).
    """
    cur.execute("SELECT min(ts), max(ts) FROM tick WHERE ts::date = %s",
                (iso,))
    lo, hi = cur.fetchone()
    if lo is None:
        raise SystemExit(f"sem ticks em {iso}")
    return (lo - datetime.timedelta(minutes=1),
            hi + datetime.timedelta(minutes=1))


def _confere_sem_sobreposicao(tr: list[dict], data: str) -> None:
    """Uma posição por vez: o próximo fill não pode ser antes do anterior sair.

    O motor já garante (`ocupado`). A guarda existe porque o replay e o
    relatório têm de contar A MESMA coisa — foi a divergência 22 vs 20 de
    09/12 que motivou isto.
    """
    for a, b in zip(tr, tr[1:]):
        if b["ts_fill"] < a["ts_sinal"]:
            raise SystemExit(
                f"{data}: sobreposição detectada — fill de {b['ts_fill']} "
                f"antes do sinal de {a['ts_sinal']}. Rejeitando o replay.")


def principal() -> int:  # noqa: PLR0915
    ap = argparse.ArgumentParser(description="Replay + trades da Fluxo Estrutural.")
    ap.add_argument("--data", required=True)
    ap.add_argument("--fech-d1", type=float, default=168100.0)
    a = ap.parse_args()

    iso = datetime.date.fromisoformat(a.data)
    DIA, DIA_ISO = iso.strftime("%Y%m%d"), iso.isoformat()
    # Janela = o DIA REAL no banco, nao 09:30-16:00 fixo.
    #
    # MEDIDO (09/12/2026): o pregao de 09/12 comecou 09:04:16 e terminou
    # 14:33:44. A janela fixa 09:30-16:00 descartava os trades de 09:34-09:42
    # (o warm-up de 30 min do motor comeca a contar do primeiro sensor), e o
    # replay saia com 17 trades contra os 20 do relatorio. A terceira
    # divergencia de contagem na mesma funcao, por tres causas diferentes.
    saida = os.path.join(RAIZ, "app", "data", "replay", DIA)

    cur = M.conecta().cursor()
    ini, fim = _janela_real(cur, iso)
    print(f"  janela real {ini:%H:%M:%S} – {fim:%H:%M:%S}", flush=True)
    print(f"lendo {a.data}…", flush=True)
    ticks, brutos = _consulta(cur, ini, fim)
    print(f"  {len(ticks):,} ticks, {len(brutos):,} níveis", flush=True)

    snaps = G._snapshots(brutos)  # noqa: SLF001
    zonas = G.contador._zonas([(s.bid + s.ask) / 2.0 for s in snaps])  # noqa: SLF001
    print(f"  {len(snaps):,} snapshots, {len(zonas)} zonas", flush=True)

    print("montando colunas…", flush=True)
    # `_colunas`/`_volume_profile` esperam 5 campos (formato replay); a query
    # devolve 6 (acrescentou `lado`). Fatiamos aqui, uma vez.
    ticks5 = [t[:5] for t in ticks]
    ordenadas = G._colunas(ticks5, snaps)  # noqa: SLF001
    poc_dia, hvn, lvn = G._volume_profile(  # noqa: SLF001
        [(float(lin), float(v)) for _, lin, v, _, _ in ticks5])
    print(f"  {len(ordenadas):,} colunas | POC={poc_dia:.0f}", flush=True)

    # `_blocos` fatia pelos globais INI/FIM do módulo gerar_replay (medido:
    # não recebe a janela por parâmetro). Sem setar, o dia 09 sai com 0
    # blocos — o replay abre vazio.
    G.INI = ini.isoformat()
    G.FIM = fim.isoformat()
    G.DIA, G.DIA_ISO, G.SAIDA = DIA, DIA_ISO, saida
    blocos = G._blocos(ordenadas, saida)  # noqa: SLF001

    # ── estrategia
    #
    # CONSISTENCIA (09/12/2026): `ticks` vem de `_consulta(cur, ini, fim)` —
    # janela 09:30-16:00 — enquanto `FE.carrega(cur, dia)` le o DIA INTEIRO,
    # em dois SELECTs SEPARADOS. Com a coleta ao vivo o banco cresce entre
    # eles, e o replay de `d1ccc6a` saiu com 22 trades contra os 20 do
    # relatorio, com timestamps deslocados em segundos e ordem diferente.
    #
    # Nao era filtro errado nem sobreposicao (medido: 0 nos dois dias). Era
    # leitura em instantes diferentes. Agora: lemos `ticks` e `book` UMA vez
    # na mesma janela, e o resto sai daí.
    print("rodando estrategia…", flush=True)
    # `ticks` vem com 6 colunas: 5 do formato replay + `lado` no fim.
    # `_colunas`/`_volume_profile` desempacotam 5 (por isso acima o fatiar);
    # `monta_sensores` precisa das 4 primeiras + `lado`.
    df_ticks = pd.DataFrame(ticks, columns=["ts", "last", "volume",
                                            "compra", "venda", "lado"])
    df_ticks["lado"] = df_ticks["lado"].astype("int8")
    df_book = pd.DataFrame(brutos, columns=["t_recv_ns", "ts", "lado",
                                            "nivel", "preco", "volume"])
    s = M.monta_sensores(df_ticks, M.pivot_book(df_book))
    gaps = FE.gaps_de(s)
    from fluxo_estrutural import estrutura_de_ticks  # noqa: PLC0415

    poc_s, vah_s, val_s = estrutura_de_ticks(df_ticks, s)
    p = FE.Parametros()
    tr = FE.roda(s, poc_s, vah_s, val_s, a.fech_d1, p, gaps)
    print(f"  {len(tr)} trade(s)", flush=True)

    # GUARDA: o motor ja garante 1 posicao por vez; conferimos aqui para nao
    # entregar replay de uma coisa e relatorio de outra.
    _confere_sem_sobreposicao(tr, a.data)

    reais = [trade_para_replay(t, k + 1) for k, t in enumerate(tr)]
    ctrl = controle_para_replay(s, p, gaps)

    indice = {
        "dia": DIA_ISO, "symbol": "WINZ26",
        "gerado": datetime.datetime.now(G.TZ).isoformat(timespec="seconds"),
        "refDia": {"poc": poc_dia, "hvn": hvn, "lvn": lvn},
        "perfilDev": G._perfil_dev(ticks),  # noqa: SLF001
        "blocos": blocos,
        "trades": reais + ctrl,
        "origem": ("banco mercado via research/exportar_replay_fluxo.py — "
                   f"{len(reais)} trades fluxo_estrutural + {len(ctrl)} "
                   "aleatorio (controle), NAO aprovados"),
    }
    caminho = os.path.join(saida, "indice.json")
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(indice, f, separators=(",", ":"), ensure_ascii=False)

    print()
    print("=" * 60)
    print(f"REPLAY: {saida}")
    print(f"  {len(blocos)} blocos, "
          f"{sum(b['colunas'] for b in blocos):,} colunas")
    print(f"  trades: {len(reais)} fluxo_estrutural + {len(ctrl)} aleatorio")
    print(f"  POC {poc_dia:.0f} | indice {caminho}")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
