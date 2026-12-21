from __future__ import annotations

"""Agente 4 — Sobrevivente 2: calibracao da execucao passiva B (5 dias).

DIAGNOSTICO DE DESENHO DE EXECUCAO (calibracao do simulador B e da selecao
adversa), NAO e' teste da hipotese H1. H1 esta' pre-registrada em
research/pre_registro_H1.md e so' sera avaliada no bloco novo de 20-50
pregoes (ver research/historico_pesquisa.md secao 21/12/2026 (10)).

Cinco tarefas:
  (a) re-medir B vs A com catch-up de +100 ms (o catch-up anterior entrava
      exactly em t0+100ms+EXPIRA, sem o +100 ms — otimista na cauda);
  (b) Q_frente no topo real (BID0 para compra / ASK0 para venda), abatido
      SOMENTE por ticks com (flags & 96) IN (32, 64) do lado oposto;
  (c) decompor C_SA (selecao adversa do passivo em +1 s, +5 s, +30 s) por
      quartil de rajada de mensagens (100 ms e 1 s) antes da ordem; quartis
      ajustados no treino LODO (4 dias -> limiar no treino, aplica no dia);
  (d) sensibilidade a expiracao: 2 s, 5 s, 10 s, 15 s.

Grade neutra: a cada 30 s na janela comum, alternando COMPRA/VENDA (k % 2),
1 posicao por vez (cooldown 30 s), nunca cruza gap > GAP_ALERTA_S.
Controle pareado por horario: sinal aleatorio por ordem (semente 42).

Custo congelado em sanitizacao.py: CUSTO_ATIVO=7.56, CUSTO_PASSIVO=2.56.
Aqui so' reportamos bruto (mid->mid) e liquido A/B; o spread de execucao
nao e' somado duas vezes.

Uso: env -u PYTHONPATH .venv/bin/python research/audita_passiva_b_csa.py
Saida: research/audita_passiva_b_csa.json
"""
import datetime as dt
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import cache_loader as C  # noqa: E402
import sanitizacao as S  # noqa: E402

DIAS = C.DIAS
SOD_LO = C.SOD_LO
CUSTO_A = S.CUSTO_ATIVO
CUSTO_B = S.CUSTO_PASSIVO
GAP_S = S.GAP_ALERTA_S
LAT = 0.1
CD = 30.0
EXPIRACOES = (2.0, 5.0, 10.0, 15.0)
EXPIRA_BASE = 5.0
HORIZ_SA = (1.0, 5.0, 30.0)
RAJADAS = (0.1, 1.0)
N_QUARTIS = 4
SEED_CTRL = 42
F_BUY = S.TICK_FLAG_BUY
F_SELL = S.TICK_FLAG_SELL
F_MASK = F_BUY | F_SELL
TZ = dt.timezone(dt.timedelta(hours=-3))


def _sod(ts):
    d = dt.datetime.fromtimestamp(float(ts), TZ)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


class Dia:
    """Pregao do cache + grade neutra 30 s + simulador passivo B.

    Arrays ficam identicos aos de cache_loader.Dia (mesma janela comum):
      bts, pb, qb, pa, qa (n x 10), mid, n, ts, last, vol, flags.
    lado_flags: +1/-1/0 por (flags & 96) IN (32, 64) -- unica fonte de
    lado de agressao para o abate da fila (tarefa b).
    """

    def __init__(self, dia):
        d = C.carrega(dia)
        self.dia = dia
        self.bts = d.bts
        self.pb, self.qb, self.pa, self.qa = d.pb, d.qb, d.pa, d.qa
        self.mid = d.mid
        self.n = d.n
        self.ts, self.last, self.vol = d.ts, d.last, d.vol
        f = d.flags
        self.lado = np.where((f & F_MASK) == F_BUY, 1,
                             np.where((f & F_MASK) == F_SELL, -1, 0)).astype(np.int8)
        sb = np.array([_sod(t) for t in self.bts])
        self.sod = sb
        self.gap_dt = np.diff(self.bts) > GAP_S
        self.grade = self._monta_grade()
        self._raj_cache = {}

    def _monta_grade(self):
        """(idx_snap, lado, k) do primeiro snapshot de cada bin de 30 s.

        Alternancia k % 2 (k=0 compra). Descarta bins cujo snapshot esteja
        imediatamente antes de uma lacuna > GAP_S (regra: nao cruzar gap).
        """
        out = []
        vistos = set()
        for i in range(self.n):
            b = int((self.sod[i] - SOD_LO) // CD)
            if b in vistos:
                continue
            vistos.add(b)
            if i < self.n - 1 and self.gap_dt[i]:
                continue
            k = len(out)
            lado = 1 if (k % 2 == 0) else -1
            out.append((i, lado, k))
        return out

    def mid_h(self, t_exec, h):
        j = int(np.searchsorted(self.bts, t_exec + h))
        return None if j >= self.n else float(self.mid[j])

    def gap_cruza(self, t0, t1):
        """True se [t0, t1] atravessa lacuna > GAP_S entre snapshots."""
        j0 = int(np.searchsorted(self.bts, t0))
        j1 = int(np.searchsorted(self.bts, t1))
        if j1 <= j0:
            return False
        return bool(self.gap_dt[j0:j1].any())

    def exec_a(self, i, lado):
        """Cruzar sempre em t0+LAT: (preco, t_exec)."""
        j0 = min(int(np.searchsorted(self.bts, float(self.bts[i]) + LAT)), self.n - 1)
        px = float(self.pa[j0, 0] if lado > 0 else self.pb[j0, 0])
        return px, float(self.bts[j0])

    def exec_b(self, i, lado, expira=EXPIRA_BASE, catch_lat=LAT):
        """Passivo no topo real em i -> (preco_exec, t_exec, fill).

        p_ent = BID0 (compra) / ASK0 (venda) em t0+LAT; Q_frente = qtd do topo
        nesse instante. Abate SO' por tick com lado oposto ((flags & 96) IN
        (32, 64)), last == p_ent. Fill tambem por cruzamento do preco.
        Se nao preenche em t0+LAT+expira: catch-up a mercado em
        t0+LAT+expira+catch_lat (tarefa a: +100 ms de latencia).
        """
        n = self.n
        t0 = float(self.bts[i])
        j0 = min(int(np.searchsorted(self.bts, t0 + LAT)), n - 1)
        p_ent = float(self.pb[j0, 0] if lado > 0 else self.pa[j0, 0])
        q = float(self.qb[j0, 0] if lado > 0 else self.qa[j0, 0])
        if p_ent <= 0 or q <= 0:
            px = float(self.pa[j0, 0] if lado > 0 else self.pb[j0, 0])
            return px, float(self.bts[j0]), 0
        t_ini = t0 + LAT
        t_fim = t_ini + expira
        if self.gap_cruza(t_ini, t_fim + catch_lat):
            return None, None, 0
        a = int(np.searchsorted(self.ts, t_ini))
        b = int(np.searchsorted(self.ts, t_fim))
        for m in range(a, min(b, len(self.ts))):
            j = min(int(np.searchsorted(self.bts, self.ts[m])), n - 1)
            if (lado > 0 and self.pb[j, 0] < p_ent) or (lado < 0 and self.pa[j, 0] > p_ent):
                return p_ent, float(self.ts[m]), 1
            if self.last[m] == p_ent:
                lm = self.lado[m]
                if (lado > 0 and lm < 0) or (lado < 0 and lm > 0):
                    q -= self.vol[m]
                if q <= 0:
                    return p_ent, float(self.ts[m]), 1
        jc = min(int(np.searchsorted(self.bts, t_fim + catch_lat)), n - 1)
        px = float(self.pa[jc, 0] if lado > 0 else self.pb[jc, 0])
        return px, float(self.bts[jc]), 0

    def rajada(self, i, w):
        """N ticks em [t0-w, t0) (causal), cache por (i,w)."""
        key = (i, w)
        v = self._raj_cache.get(key)
        if v is None:
            t0 = float(self.bts[i])
            a = int(np.searchsorted(self.ts, t0 - w))
            b = int(np.searchsorted(self.ts, t0))
            v = b - a
            self._raj_cache[key] = v
        return v


def _resumo(vals):
    v = [x for x in vals if x is not None]
    if len(v) < 3:
        return {"n": len(v), "med": None, "mean": None, "acerto": None}
    a = np.asarray(v, dtype=float)
    return {"n": int(len(a)), "med": float(np.median(a)),
            "mean": float(a.mean()), "acerto": float((a > 0).mean())}


def _avalia_dia(dia, expira):
    """Linhas por ordem da grade para uma expiracao.

    bruto = (mid(t_exec_B) - p_ent) se passivo executado, mas para comparar
    com A no mesmo prazo usamos o mid em t_exec de cada perna.
    """
    rows = []
    for (i, lado, k) in dia.grade:
        t0 = float(dia.bts[i])
        px_a, ta = dia.exec_a(i, lado)
        px_b, tb, fill = dia.exec_b(i, lado, expira=expira)
        if px_b is None or tb is None:
            continue
        m_a = dia.mid_h(ta, EXPIRA_BASE)
        m_b = dia.mid_h(tb, EXPIRA_BASE)
        bruto = None if m_a is None else (m_a - px_a) * lado
        liq_a = None if bruto is None else bruto - CUSTO_A
        liq_b = None if m_b is None else (m_b - px_b) * lado - CUSTO_B
        rows.append({"k": k, "i": i, "lado": lado, "t0": t0,
                     "m0": float(dia.mid[i]),
                     "px_A": px_a, "px_B": px_b, "fill": fill,
                     "ta": ta, "tb": tb, "bruto": bruto,
                     "liq_A": liq_a, "liq_B": liq_b})
    return rows


def _ctrl(dia, rows, seed=SEED_CTRL):
    """Controle pareado por horario: lado aleatorio por semente 42.

    Mesma grade (horario), sinal sorteado 50/50; mede a referencia zero de
    bruto/liqA/liqB no mesmo desenho.
    """
    rng = np.random.default_rng(seed)
    br, la, lb = [], [], []
    for r in rows:
        lado = 1 if rng.random() < 0.5 else -1
        px_a, ta = dia.exec_a(r["i"], lado)
        px_b, tb, _fill = dia.exec_b(r["i"], lado, expira=EXPIRA_BASE)
        if px_b is None or tb is None:
            continue
        m_a = dia.mid_h(ta, EXPIRA_BASE)
        m_b = dia.mid_h(tb, EXPIRA_BASE)
        if m_a is not None:
            br.append((m_a - px_a) * lado)
            la.append((m_a - px_a) * lado - CUSTO_A)
        if m_b is not None:
            lb.append((m_b - px_b) * lado - CUSTO_B)
    return {"bruto": _resumo(br), "liq_A": _resumo(la), "liq_B": _resumo(lb)}


def _tabela_dia(rows, dia):
    br = [r["bruto"] for r in rows]
    la = [r["liq_A"] for r in rows]
    lb = [r["liq_B"] for r in rows]
    ba = [r["liq_B"] - r["liq_A"] for r in rows
          if r["liq_B"] is not None and r["liq_A"] is not None]
    s_br = _resumo(br)
    s_la = _resumo(la)
    s_lb = _resumo(lb)
    ctrl = _ctrl(dia, rows)
    alpha = None
    if s_br["mean"] is not None and ctrl["bruto"]["mean"] is not None:
        alpha = s_br["mean"] - ctrl["bruto"]["mean"]
    return {"n": len(rows),
            "fill": float(np.mean([r["fill"] for r in rows])) if rows else None,
            "n_compra": int(sum(1 for r in rows if r["lado"] > 0)),
            "bruto": s_br, "liq_A": s_la, "liq_B": s_lb,
            "B_menos_A": _resumo(ba),
            "ctrl_bruto": ctrl["bruto"], "ctrl_liq_A": ctrl["liq_A"],
            "ctrl_liq_B": ctrl["liq_B"], "alpha": alpha}


def _sens_expira(por_exp):
    out = {}
    for exp, rows in por_exp.items():
        out[str(int(exp))] = {
            "n": len(rows),
            "fill": float(np.mean([r["fill"] for r in rows])) if rows else None,
            "bruto": _resumo([r["bruto"] for r in rows]),
            "liq_B": _resumo([r["liq_B"] for r in rows]),
            "liq_A": _resumo([r["liq_A"] for r in rows]),
        }
    return out


def _old_catchup_liqB(dia, rows, expira=EXPIRA_BASE):
    """liq_B com o catch-up ANTIGO (sem +100 ms: t0+LAT+expira)."""
    out = []
    for r in rows:
        px, tb, _f = dia.exec_b(r["i"], r["lado"], expira=expira, catch_lat=0.0)
        if px is None or tb is None:
            continue
        mb = dia.mid_h(tb, EXPIRA_BASE)
        if mb is not None:
            out.append((mb - px) * r["lado"] - CUSTO_B)
    return _resumo(out)


def _sa_quartil(dia, rows, q_arr, w):
    """C_SA do passivo por quartil de rajada w e horizonte +1/+5/+30 s.

    C_SA_h = -(mid(t_exec+h) - mid(t0)) * lado  (positivo = mid anda contra
    a ordem passiva depois de executada -> a perna fica a descoberto).
    """
    out = {}
    for q in range(N_QUARTIS):
        sel = [r for r in rows if int(q_arr[r["k"]]) == q]
        if not sel:
            out[str(q)] = {"n": 0}
            continue
        hvals = {}
        for h in HORIZ_SA:
            vals = []
            for r in sel:
                m_e = dia.mid_h(r["tb"], h)
                if m_e is not None:
                    vals.append(-(m_e - r["m0"]) * r["lado"])
            hvals[str(int(h))] = _resumo(vals)
        out[str(q)] = {
            "n": len(sel),
            "fill": float(np.mean([r["fill"] for r in sel])),
            "sa": hvals,
        }
    return out


def _qmap_lodo(dias, dd, w):
    """Quartis de rajada w ajustados no treino LODO (4 dias) e aplicados no dia.

    Retorna (limiares, quartil por ordem da grade do dia).
    """
    d = dias[dd]
    vals = []
    for odd in DIAS:
        if odd == dd:
            continue
        od = dias[odd]
        for (i, _l, _k) in od.grade:
            vals.append(od.rajada(i, w))
    qs = np.percentile(np.asarray(vals, dtype=float), [25, 50, 75])
    q_arr = np.zeros(len(d.grade), dtype=np.int8)
    for k, (i, _l, _kk) in enumerate(d.grade):
        c = d.rajada(i, w)
        q_arr[k] = (0 if c <= qs[0] else 1 if c <= qs[1] else
                    2 if c <= qs[2] else 3)
    return qs, q_arr


def _agrega(res):
    """Tabela agregada dos 5 dias (media simples das medias diarias)."""
    dias = list(res["por_dia"])
    ag = {}
    for dd in dias:
        t = res["por_dia"][dd]
        ag[dd] = {
            "n": t["n"], "fill": t["fill"],
            "bruto_med": t["bruto"]["mean"], "liqA_mean": t["liq_A"]["mean"],
            "liqB_mean": t["liq_B"]["mean"], "B_menos_A": t["B_menos_A"]["mean"],
            "alpha": t["alpha"],
            "acerto_B": t["liq_B"]["acerto"], "acerto_A": t["liq_A"]["acerto"],
        }
    med = {}
    for k in ("bruto_med", "liqA_mean", "liqB_mean", "B_menos_A", "alpha"):
        vals = [ag[dd][k] for dd in dias if ag[dd][k] is not None]
        med[k] = float(np.mean(vals)) if vals else None
    tot_n = sum(ag[dd]["n"] for dd in dias)
    med["n_total"] = tot_n
    med["fill_mean"] = float(np.mean([ag[dd]["fill"] for dd in dias]))
    return {"por_dia": ag, "media_5d": med}


def _agrega_lodo(res):
    """Media dos 5 dias de C_SA por quartil de rajada e horizonte."""
    out = {}
    for w in (f"{x:.1f}s" for x in RAJADAS):
        bl = {}
        for q in (str(x) for x in range(N_QUARTIS)):
            n = [res["lodo"][dd][w]["quartis"][q]["n"] for dd in res["lodo"]]
            fill = [res["lodo"][dd][w]["quartis"][q]["fill"] for dd in res["lodo"]
                    if res["lodo"][dd][w]["quartis"][q]["n"]]
            sa = {}
            for h in HORIZ_SA:
                v = [res["lodo"][dd][w]["quartis"][q]["sa"][str(int(h))]["mean"]
                     for dd in res["lodo"] if res["lodo"][dd][w]["quartis"][q]["n"]]
                sa[str(int(h))] = float(np.mean(v)) if v else None
            bl[q] = {"n_medio": float(np.mean(n)),
                     "fill_medio": float(np.mean(fill)) if fill else None,
                     "sa_medio": sa}
        out[w] = bl
    return out


def main(argv=None):  # noqa: PLR0915
    dias = {}
    for dd in DIAS:
        dias[dd] = Dia(dd)
        print(f"carregado {dd}: n={dias[dd].n} snaps, grade={len(dias[dd].grade)}",
              flush=True)

    res = {"nota": ("diagnostico de desenho de execucao (calibracao B e "
                    "selecao adversa); NAO e' teste da H1 pre-registrada "
                    "(research/pre_registro_H1.md, bloco novo 20-50 pregoes)"),
           "custo": {"ativo": CUSTO_A, "passivo": CUSTO_B, "gap_s": GAP_S},
           "por_dia": {}, "lodo": {}}

    rows_exp = {}
    for dd in DIAS:
        d = dias[dd]
        por_exp = {exp: _avalia_dia(d, exp) for exp in EXPIRACOES}
        rows_exp[dd] = por_exp
        base = por_exp[EXPIRA_BASE]
        tab = _tabela_dia(base, d)
        tab["sens_expira"] = _sens_expira(por_exp)
        tab["catch_antigo_sem100ms"] = _old_catchup_liqB(d, base)
        res["por_dia"][dd] = tab
        print(f"(a) {dd} n={tab['n']} fill={tab['fill']:.3f} "
              f"bruto={tab['bruto']['mean']:+.2f} "
              f"liqA={tab['liq_A']['mean']:+.2f} liqB={tab['liq_B']['mean']:+.2f} "
              f"B-A={tab['B_menos_A']['mean']:+.2f} alpha={tab['alpha']:+.2f}",
              flush=True)

    # ---------- (c) C_SA por quartil de rajada, quartis LODO ----------
    for dd in DIAS:
        d = dias[dd]
        rows = rows_exp[dd][EXPIRA_BASE]
        blo = {}
        for w in RAJADAS:
            qs, q_arr = _qmap_lodo(dias, dd, w)
            blo[f"{w:.1f}s"] = {"limiares": [float(x) for x in qs],
                                "quartis": _sa_quartil(d, rows, q_arr, w)}
        res["lodo"][dd] = blo
        print(f"(c) {dd} quartis ok", flush=True)

    # ---------- meio da grade inteira ----------
    meio = {}
    for dd in DIAS:
        d = dias[dd]
        ks = [k for (_i, _l, k) in d.grade]
        km = ks[len(ks) // 2] if ks else None
        r = next((x for x in rows_exp[dd][EXPIRA_BASE] if x["k"] == km), None)
        meio[dd] = {"k": km, "liq_A": None if r is None else r["liq_A"],
                    "liq_B": None if r is None else r["liq_B"],
                    "fill": None if r is None else r["fill"],
                    "n_grade": len(ks)}
    res["meio"] = meio
    res["agregado"] = _agrega(res)
    res["csa_agregado"] = _agrega_lodo(res)

    with open(os.path.join(RAIZ, "research",
                           "audita_passiva_b_csa.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/audita_passiva_b_csa.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
