"""Rotina de pós-pregão: audita o dia e acumula o controle pareado.

POR QUE UM SCRIPT E NÃO TRÊS
    Ao fim de cada pregão a mesma pergunta se repete: "o dado de hoje serve ou
    vai para o lixo?". Responder isso exige três passos que, feitos à mão,
    divergem: auditar a qualidade, rodar o controle pareado e decidir se o dia
    entra na amostra.

    Aqui é um comando. Ele imprime o veredito e ANEXA o resultado em
    `docs/historico_pareado.jsonl` — uma linha por pregão, append-only, para
    acumular os ≥10 dias sem depender de memória.

CRITÉRIO DE APTO (congelado)
    1. `flags_tick > 0` em >= 90% dos negócios
       -> sem isso a agressão é INFERÊNCIA, e toda a medição de absorção
          herda o erro do `lado_inferido`.
    2. book e tick cobrindo o dia (>= 80% de sobreposição por segundo)
       -> foi o que matou 19/11: book parado com fita correndo.
    3. nenhuma queda longa de ponte (rtt p99 < 500 ms)
       -> ponte travando distorce a janela de 1 s do OFI.
    4. pelo menos 100 eventos de absorção+exaustão no dia
       -> menos que isso não dá controle pareado com poder.

    Falhou qualquer um -> DESCARTADO. O dia continua no banco (o dado bruto
    nunca se apaga), só não entra na amostra estatística.

USO
    env -u PYTHONPATH python scripts/rotina_pos_pregao.py --data 2026-11-16
    env -u PYTHONPATH python scripts/rotina_pos_pregao.py        # hoje
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timedelta

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "core", "python"))
sys.path.insert(0, AQUI)

SYM = "WINZ26"
DSN_PADRAO = "postgresql://postgres:wbl_local_570402@127.0.0.1:5435/mercado"
HISTORICO = os.path.join(AQUI, "..", "docs", "historico_pareado.jsonl")

MIN_FLAGS_PCT = 90.0
MIN_COBERTURA = 0.80
MAX_RTT_P99_MS = 500.0
MIN_EVENTOS = 100


def _conecta():
    import psycopg2
    dsn = (os.getenv("WBL_RESEARCH_DSN") or os.getenv("DATABASE_URL")
           or DSN_PADRAO)
    return psycopg2.connect(dsn)


def _pct(dados, p):
    if not dados:
        return None
    d = sorted(dados)
    return d[min(int(len(d) * p), len(d) - 1)]


def audita(cur, dia: date, h_ini: int = 0, h_fim: int = 24) -> dict:
    """Qualidade da coleta de uma FAIXA de horas do dia.

    JANELA DE PROPÓSITO (`h_ini`/`h_fim`)
        A coleta desenhada é 1–2 h/dia por 21–28 dias (menos horas, mais dias:
        `n_eff` manda no desenho amostral — ver `docs/legado/ETAPA12_TETO.md`).
        dia inteiro quando só se capturou a manhã faz o critério de cobertura
        reprovar dia bom: o book tem 24 h de histórico e o tick só 2 h, então
        `cobertura = min/max` cairia para ~8% e todo dia seria DESCARTADO.

        O padrão 0–24 mantém o comportamento antigo (dia inteiro). Quando o
        chamador passa 9–11, os percentuais são calculados DENTRO da janela:
        cobertura, flags e latência passam a medir a sessão que existiu.

    `ts` está em horário local (BRT); `h_ini`/`h_fim` são horas locais.
    """
    ini = datetime.combine(dia, datetime.min.time()) + timedelta(hours=h_ini)
    fim = datetime.combine(dia, datetime.min.time()) + timedelta(hours=h_fim)
    r: dict[str, object] = {"data": str(dia), "janela": f"{h_ini:02d}:00-{h_fim:02d}:00"}

    cur.execute("""
        select count(*),
               count(*) filter (where flags_tick > 0),
               count(*) filter (where flags_tick & 32 > 0),
               count(*) filter (where flags_tick & 64 > 0),
               count(*) filter (where (flags_tick & 96) = 96),
               count(*) filter (where flags_tick = 0)
        from tick where symbol=%s and ts>=%s and ts<%s""", (SYM, ini, fim))
    n, com_flag, buy, sell, cross, zero = cur.fetchone()
    r["n_tick"] = n or 0
    r["pct_flags"] = round(100.0 * (com_flag or 0) / n, 1) if n else 0.0
    r["n_buy"] = buy or 0
    r["n_sell"] = sell or 0
    r["n_cross"] = cross or 0
    r["n_sem_flag"] = zero or 0

    # rajadas
    cur.execute("""
        select count(*), coalesce(max(n), 0) from (
          select time_msc, count(*) n from tick
          where symbol=%s and ts>=%s and ts<%s and time_msc is not null
          group by 1 having count(*) > 1) x""", (SYM, ini, fim))
    r["n_rajadas"], r["maior_rajada"] = cur.fetchone()

    # latência
    cur.execute("""
        select rtt_ponte_ns, (t_commit_ns - t_recv_ns) from tick
        where symbol=%s and ts>=%s and ts<%s
          and rtt_ponte_ns is not null and rtt_ponte_ns > 0""", (SYM, ini, fim))
    rows = cur.fetchall()
    rtt = [x[0] for x in rows]
    com = [x[1] for x in rows if x[1] is not None]
    for nome, dados in (("rtt", rtt), ("commit_delta", com)):
        for q in ("p50", "p95", "p99"):
            v = _pct(dados, {"p50": .5, "p95": .95, "p99": .99}[q])
            r[f"{nome}_{q}_ms"] = round(v / 1e6, 2) if v is not None else None

    # leilões
    cur.execute("""
        select count(*) from book where symbol=%s and ts>=%s and ts<%s
          and lado=1 and nivel=0 and preco <= (
            select min(preco) from book b2
            where b2.symbol=book.symbol and b2.ts=book.ts and b2.lado=2)""",
                (SYM, ini, fim))
    r["n_leilao_snap"] = cur.fetchone()[0] or 0

    # cobertura book+tick por segundo
    cur.execute("""
        select count(distinct date_trunc('second', ts)) from book
        where symbol=%s and ts>=%s and ts<%s""", (SYM, ini, fim))
    nb = cur.fetchone()[0] or 0
    r["seg_book"] = nb
    r["seg_tick"] = 0
    cur.execute("""
        select count(distinct date_trunc('second', ts)) from tick
        where symbol=%s and ts>=%s and ts<%s""", (SYM, ini, fim))
    r["seg_tick"] = cur.fetchone()[0] or 0
    if nb and r["seg_tick"]:
        r["cobertura"] = round(min(nb, r["seg_tick"]) / max(nb, r["seg_tick"]), 3)
    else:
        r["cobertura"] = 0.0
    return r


def pareado(dia: date, h_ini: int = 0, h_fim: int = 24) -> dict:
    """Roda o controle pareado só para o dia (e a janela) e devolve o consolidado.

    A janela é aplicada DEPOIS do processamento: `cp.processa` precisa do dia
    inteiro para montar o Volume Profile (POC/VAH/VAL da sessão) e para sortear
    controles válidos. Filtrar eventos por hora é o que muda o resultado — o
    perfil é contexto, não amostra.
    """
    import random
    import calibrar_microestrutura as cal
    import controle_pareado_microestrutura as cp

    cur = cal._conecta().cursor()
    data = cal._dia_alvo(cur, dia.day)
    if data is None or data != dia:
        return {"erro": "sem dado para o dia"}
    rng = random.Random(cp.SEMENTE)
    linhas = cp.processa(cur, data, rng) or []
    if (h_ini, h_fim) != (0, 24):
        # `x["ts"]` é EPOCH (float), não datetime — `cp.processa` devolve o
        # instante do disparo como segundos. Converter antes de olhar a hora.
        def dentro(x) -> bool:
            t = x.get("ts")
            if t is None:
                return False
            hora = datetime.fromtimestamp(float(t)).hour
            return h_ini <= hora < h_fim
        linhas = [x for x in linhas if dentro(x)]
    if not linhas:
        return {"n_eventos": 0}

    out = {"n_eventos": len(linhas), "por_tipo": {}}
    for tipo in ("absorcao_compra", "absorcao_venda",
                 "exaustao_alta", "exaustao_baixa"):
        sub = [x for x in linhas if x["tipo"] == tipo]
        if not sub:
            continue
        h = {}
        for hor in cp.HORIZONTES:
            pares = [x[f"ev{hor}"] - x[f"ct{hor}"] for x in sub
                     if x[f"ev{hor}"] is not None and x[f"ct{hor}"] is not None]
            if not pares:
                continue
            m = sum(pares) / len(pares)
            h[f"h{hor}"] = {"n": len(pares), "alpha": round(m, 1)}
        out["por_tipo"][tipo] = {"n": len(sub), **h}
    return out


def veredito(a: dict) -> tuple[bool, list[str]]:
    razoes = []
    if a["n_tick"] == 0:
        return False, ["sem tick no dia"]
    if a["pct_flags"] < MIN_FLAGS_PCT:
        razoes.append(
            f"flags em {a['pct_flags']}% (< {MIN_FLAGS_PCT}%) — agressão "
            f"seria inferida, não medida")
    if a["cobertura"] < MIN_COBERTURA:
        razoes.append(
            f"cobertura book/tick {a['cobertura']*100:.0f}% "
            f"(< {MIN_COBERTURA*100:.0f}%)")
    p99 = a.get("rtt_p99_ms")
    if p99 is not None and p99 > MAX_RTT_P99_MS:
        razoes.append(f"rtt p99 {p99} ms (> {MAX_RTT_P99_MS} ms) — ponte lenta")
    if a.get("n_eventos", 0) < MIN_EVENTOS:
        razoes.append(
            f"{a.get('n_eventos', 0)} eventos (< {MIN_EVENTOS}) — amostra fraca")
    return (not razoes), razoes


def anexa(a: dict) -> None:
    os.makedirs(os.path.dirname(HISTORICO), exist_ok=True)
    with open(HISTORICO, "a", encoding="utf-8") as f:
        f.write(json.dumps(a, default=str, ensure_ascii=False) + "\n")


def _grava_ancoras(simbolo: str, dia) -> dict | None:
    """Grava Ajuste/Fechamento em `sessao_ref`. Devolve a linha, ou None.

    Nunca levanta: âncora é importante, mas não pode derrubar o relatório.
    """
    try:
        import gravar_ancoras as G  # noqa: PLC0415

        info = G._le_symbol_info(simbolo)
        if info is None:
            return None
        linha = G.monta_linha(simbolo, info, dia)
        if linha["ajuste"] is None and linha["fechamento_anterior"] is None:
            return None
        G.grava(linha)
        return linha
    except Exception as e:      # noqa: BLE001 — relatório nunca cai por âncora
        print(f"   ({type(e).__name__}: {e})")
        return None


def _mostra_ancoras(simbolo: str, dia) -> None:
    """Grava e imprime as âncoras D-1. Nunca derruba o relatório.

    O ajuste do dia é a âncora do pregão SEGUINTE. Gravar aqui, depois do
    fechamento, é a última chance: o MT5 só serve ~20 min de histórico, e um
    ajuste não gravado não tem como ser reconstruído.
    """
    anc = _grava_ancoras(simbolo, dia)
    print("\n0. ÂNCORAS DE SESSÃO (D-1)")
    if anc:
        print(f"   ajuste           : {anc['ajuste']}")
        print(f"   fechamento ant.  : {anc['fechamento_anterior']}")
        print(f"   gravado em sessao_ref para {anc['chave_dia']}")
    else:
        print("   AVISO não gravadas — ponte fora, ou sem os campos de sessão.")
        print("   Este pregão ficará SEM âncora para o dia seguinte.")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="",
                    help="AAAA-MM-DD (padrão: hoje)")
    ap.add_argument("--de", type=int, default=0, metavar="H",
                    help="hora inicial local da sessão (ex.: 9). Padrão 0 = dia inteiro")
    ap.add_argument("--ate", type=int, default=24, metavar="H",
                    help="hora final local, exclusiva (ex.: 11). Padrão 24 = dia inteiro")
    ap.add_argument("--matinal", action="store_true",
                    help="atalho para --de 9 --ate 11 (janela operacional de 2 h)")
    ap.add_argument("--sem-pareado", action="store_true",
                    help="pula o controle pareado (só auditoria)")
    ap.add_argument("--forcar", action="store_true",
                    help="anexa mesmo se DESCARTADO (para registro)")
    a = ap.parse_args()

    h_ini, h_fim = (9, 11) if a.matinal else (a.de, a.ate)
    if not (0 <= h_ini < h_fim <= 24):
        print(f"janela inválida: {h_ini}h–{h_fim}h")
        return 2

    dia = (date.fromisoformat(a.data) if a.data else date.today())
    print("=" * 66)
    print(f"PÓS-PREGÃO — {dia}  ({SYM})")
    print(f"janela: {h_ini:02d}:00–{h_fim:02d}:00 (local)"
          + ("  [dia inteiro]" if (h_ini, h_fim) == (0, 24) else ""))
    print("=" * 66)

    cur = _conecta().cursor()
    aud = audita(cur, dia, h_ini, h_fim)

    # ─── ÂNCORAS D-1 (08/12/2026) — ver `_mostra_ancoras` ─────────────────
    _mostra_ancoras(SYM, dia)

    print("\n1. QUALIDADE DA COLETA")
    print(f"   ticks            : {aud['n_tick']}")
    print(f"   com flags        : {aud['pct_flags']}%"
          f"   (BUY {aud['n_buy']} | SELL {aud['n_sell']} |"
          f" cross {aud['n_cross']} | sem {aud['n_sem_flag']})")
    print(f"   rajadas no ms    : {aud['n_rajadas']}"
          f"   (maior: {aud['maior_rajada']} negócios no mesmo ms)")
    print(f"   rtt p50/p95/p99  : {aud.get('rtt_p50_ms')} / "
          f"{aud.get('rtt_p95_ms')} / {aud.get('rtt_p99_ms')} ms")
    print(f"   commit-recv p99  : {aud.get('commit_delta_p99_ms')} ms")
    print(f"   cobertura book/tk: {aud['cobertura']*100:.0f}%")
    print(f"   leilão (snaps)   : {aud['n_leilao_snap']}")

    if not a.sem_pareado:
        print("\n2. CONTROLE PAREADO (alpha por horizonte)")
        p = pareado(dia, h_ini, h_fim)
        aud["pareado"] = p
        if "erro" in p:
            print(f"   {p['erro']}")
        elif p.get("n_eventos"):
            aud["n_eventos"] = p["n_eventos"]
            print(f"   eventos: {p['n_eventos']}")
            for tipo, d in p["por_tipo"].items():
                h = " ".join(f"{k}={v['alpha']:+.1f}(n{v['n']})"
                             for k, v in d.items() if k.startswith("h"))
                print(f"   {tipo:<17} n={d['n']:>3}  {h}")

    aud.setdefault("n_eventos", 0)
    apto, razoes = veredito(aud)
    aud["apto"] = apto
    aud["razoes"] = razoes
    aud["auditado_em"] = datetime.now().isoformat(timespec="seconds")

    print("\n" + "=" * 66)
    if apto:
        print("VEREDITO: APTO para a amostra estatística")
    else:
        print("VEREDITO: DESCARTADO")
        for r in razoes:
            print(f"   - {r}")

    if apto or a.forcar:
        anexa(aud)
        print(f"\nanexado em {os.path.relpath(HISTORICO)}")
    else:
        print("\nnão anexado (use --forcar para registrar mesmo assim)")
    return 0 if apto else 1


if __name__ == "__main__":
    raise SystemExit(main())
