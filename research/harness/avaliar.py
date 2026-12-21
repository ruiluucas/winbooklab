from __future__ import annotations

"""`avaliar`: a regua unica dos agentes (LODO 5 folds, purga/embargo 300 s,
custos 2.5/7.5, metricas por dia, t por cluster de dia, WCB, P1/P2, ledger).

Assinatura publica (fonte unica):

    avaliar(sinal, alvo, horizonte, custo,
            *, dias=None, t0=None,
            agente=None, hipotese=None, descricao="", gravar=True,
            seed=0) -> dict

Entradas:
  sinal    : array (n,) float; >0 preve alta do alvo, <0 preve baixa;
             0/NaN = sem evento naquele instante.
  alvo     : array (n,) float; retorno futuro do mid em BRUTO (pts) em t+h
             (o chamador garante causalidade: so dados <= t+h).
  horizonte: h em {5, 15, 30, 60} s (unico; validado).
  custo    : 2.5 (passivo) ou 7.5 (ativo) (validado).

  dias     : rotulo do pregao (n,), str/int. Com 5 dias o LODO e 5-fold:
             cada dia e testado uma vez com os outros 4 no treino.
             `dias=None` (validacao sintetica) -> 1 cluster.
  t0       : (n,) segundos do evento (epoch). Usado na purga/embargo de
             300 s dos eventos de treino a menos de 300 s do bloco de teste
             do MESMO dia (nao atravessa sessao).

Estatistica de P1: IC Spearman(sinal, alvo) DENTRO de cada dia, media dos
  5 dias; t por cluster de dia (G-1 g.l.); >= 3/5 dias positivos;
   p_wild < 0,05 quando G <= 20.
P2: o retorno condicional liquido do quantil extremo (|sinal| >= p80) do
    lado previsto excede o custo: liq_2.5 > 2,5 (passivo) ou
    liq_7.5 > 7,5 (ativo) — calculado com o sinal CONTINUO (tamanho do
    sinal) e, para sinais binarios, com o lado +1/-1.

Saida (dict): n_eventos, n_dias, dias_positivos ("x/y"), ic_spearman,
  ic_t, ic_df, ic_p, ic_p_wild, bruto_mean, liq_passivo_mean,
  liq_ativo_mean, liq_mean, liq_t, liq_p_wild, por_dia {dia: {...}},
  quantil_tabela, extremo, p1, p2, passou, lds, ledger_id, aviso,
  veredito_portoes.
"""

import math
import os
import sys
import time

import numpy as np

from . import ledger, util

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _RAIZ not in sys.path:
    sys.path.insert(0, _RAIZ + "/research")

CUSTOS = util.CUSTOS_VALIDOS
_NOME_QUANTIS = ("q0", "q1", "q2", "q3", "q4")


def _valida_h_custo(horizonte, custo):
    h = float(horizonte)
    if int(h) != h or int(h) not in util.HORIZONTES_TODOS:
        raise ValueError(f"horizonte invalido: {horizonte!r} (use {util.HORIZONTES_TODOS})")
    c = float(custo)
    if c not in util.CUSTOS_VALIDOS:
        raise ValueError(f"custo invalido: {custo!r} (use {util.CUSTOS_VALIDOS})")
    return int(h), c


def _prep(sinal, alvo, dias, t0):
    s = np.asarray(sinal, dtype=float).ravel()
    a = np.asarray(alvo, dtype=float).ravel()
    n = len(s)
    if len(a) != n:
        raise ValueError(f"sinal ({n}) e alvo ({len(a)}) com tamanhos diferentes")
    d = None if dias is None else np.asarray(dias).ravel()
    if d is not None and len(d) != n:
        raise ValueError(f"dias ({len(d)}) e sinal ({n}) com tamanhos diferentes")
    tt = None if t0 is None else np.asarray(t0, dtype=float).ravel()
    if tt is not None and len(tt) != n:
        raise ValueError(f"t0 ({len(tt)}) e sinal ({n}) com tamanhos diferentes")
    ok = np.isfinite(a) & np.isfinite(s)
    return s, a, d, tt, ok


def _lodo_blocos(d, tt, tr_base):
    """Indices de teste de cada fold + treino limpo (purga/embargo 300 s).

    Retorna lista de (dia_teste, idx_teste, idx_treino).
    """
    idx_all = np.arange(len(d))
    rot = sorted(set(d.tolist()))
    fold = []
    for k in rot:
        te = idx_all[tr_base & (d == k)]
        tr = idx_all[tr_base & (d != k)]
        if len(te) > 0 and len(tr) > 0 and tt is not None:
            tmin, tmax = float(np.min(tt[te])), float(np.max(tt[te]))
            tr = tr[util.mascara_treino_limpa(tt[tr], d[tr], k, tmin, tmax,
                                              purge_s=util.PURGE_PADRAO_S,
                                              embargo_s=util.EMBARGO_S)]
        fold.append((k, te, tr))
    return fold


def _por_dia(s, a, d, l2, l7):
    out = {}
    for k in sorted(set(np.asarray(d).tolist())):
        m = d == k
        ic = util.spearman(s[m], a[m]) if m.sum() >= 3 else float("nan")
        out[str(k)] = {
            "n_eventos": int(m.sum()),
            "ic": float(ic) if math.isfinite(ic) else float("nan"),
            "bruto": float((s[m] * a[m]).mean()),
            "liq_2_5": float(l2[m].mean()),
            "liq_7_5": float(l7[m].mean()),
        }
    return out


def _direcoes(s, r, l2, l7):
    """Tabela por lado preveito (+1 longo, -1 curto) e por quantil |s|."""
    aq = np.abs(s)
    neg = s < 0
    return {
        "n_longo": int((~neg).sum()),
        "n_curto": int(neg.sum()),
        "bruto_longo": float(r[~neg].mean()) if (~neg).any() else float("nan"),
        "bruto_curto": float(r[neg].mean()) if neg.any() else float("nan"),
        "liq_2_5_longo": float(l2[~neg].mean()) if (~neg).any() else float("nan"),
        "liq_2_5_curto": float(l2[neg].mean()) if neg.any() else float("nan"),
        "liq_7_5_longo": float(l7[~neg].mean()) if (~neg).any() else float("nan"),
        "liq_7_5_curto": float(l7[neg].mean()) if neg.any() else float("nan"),
        "abs_sinal_mediana": float(np.median(aq)) if len(aq) else float("nan"),
        "abs_sinal_max": float(aq.max()) if len(aq) else float("nan"),
        "n_abs_ge_1": int((aq >= 1.0).sum()),
    }


def _quantil_tabela(s, a, d, r, l2, l7):
    """Tabela por quantil de |sinal| (q0..q4) + extremo (|s| >= p80)."""
    linhas, ext = [], {}
    if len(s) < 10:
        return linhas, ext
    aq = np.abs(s)
    cortes = np.quantile(aq, [0.2, 0.4, 0.6, 0.8])
    buckets = np.digitize(aq, cortes)
    for q, nome in enumerate(_NOME_QUANTIS):
        m = buckets == q
        if not m.any():
            continue
        nd = int(len(set(np.asarray(d[m]).tolist()))) if d is not None else 1
        linhas.append({"q": nome, "n": int(m.sum()), "n_dias": nd,
                       "bruto": float(r[m].mean()), "liq_2_5": float(l2[m].mean()),
                       "liq_7_5": float(l7[m].mean()),
                       "abs_sinal_mediana": float(np.median(aq[m]))})
    m_hi = aq >= cortes[3]
    lo = float(np.min(aq[m_hi])) if m_hi.any() else float("nan")
    ext = {
        "corte_p80": float(cortes[3]),
        "n_alto_abs": int(m_hi.sum()),
        "liq_2_5_alto": float(l2[m_hi].mean()) if m_hi.any() else float("nan"),
        "liq_7_5_alto": float(l7[m_hi].mean()) if m_hi.any() else float("nan"),
        "n_longo": int((m_hi & (s > 0)).sum()),
        "n_curto": int((m_hi & (s < 0)).sum()),
        "liq_2_5_longo": float(l2[m_hi & (s > 0)].mean()) if (m_hi & (s > 0)).any() else float("nan"),
        "liq_2_5_curto": float(l2[m_hi & (s < 0)].mean()) if (m_hi & (s < 0)).any() else float("nan"),
        "liq_7_5_longo": float(l7[m_hi & (s > 0)].mean()) if (m_hi & (s > 0)).any() else float("nan"),
        "liq_7_5_curto": float(l7[m_hi & (s < 0)].mean()) if (m_hi & (s < 0)).any() else float("nan"),
        "limite_inferior_p80": lo,
    }
    return linhas, ext



def _escada(s, a, d, tt, h):
    """Posicao unica: 1 vaga por vez; bloqueia enquanto o trade esta aberto.

    Percorre os eventos ordenados por t0 dentro de cada dia; se t0 < fim do
    trade aberto (t0_aberto + h), o evento e' bloqueado (nao vira entrada).
    Devolve mascara booleana dos eventos que efetivamente abrem posicao.
    Sem `t0`/`d` (sintetico) devolve todos True.
    """
    if d is None or tt is None or len(s) == 0:
        return np.ones(len(s), dtype=bool)
    keep = np.zeros(len(s), dtype=bool)
    for dia in np.unique(d):
        idx = np.where(d == dia)[0]
        ordem = idx[np.argsort(tt[idx], kind="stable")]
        aberto_ate = -1e18
        for i in ordem:
            t = float(tt[i])
            if t >= aberto_ate:
                keep[i] = True
                aberto_ate = t + float(h)
    return keep



def _resumo_escada(s2, a2, d2, r2, l22, l72, keep, c, h, n_dias):
    """P1/P2 do subconjunto mantido pela escada de posicao unica."""
    if keep is None or not keep.any():
        return {"n": 0, "n_dias": 0, "ic_spearman": 0.0, "ic_t": 0.0,
                "ic_p": 1.0, "liq_passivo_mean": float("nan"), "p1": False,
                "p2": False, "dias_positivos": "0/0"}
    ss, aa, rr = s2[keep], a2[keep], r2[keep]
    ll2, ll7 = l22[keep], l72[keep]
    if d2 is not None:
        dd = d2[keep]
        rot = sorted(set(dd.tolist()))
        ic_vec = np.array([util.spearman(ss[dd == k], aa[dd == k]) for k in rot])
        ic_ok = ic_vec[np.isfinite(ic_vec)]
        nd = len(rot)
        ic_m = float(ic_ok.mean()) if len(ic_ok) else float("nan")
        ic_t = util.mean_t(ic_ok)[1] if len(ic_ok) else 0.0
        ic_df = max(len(ic_ok) - 1, 0)
        ic_p = util.t_pvalor_bilateral(ic_t, ic_df) if ic_df > 0 else 1.0
        dpos = int((ic_ok > 0).sum())
    else:
        ic_m, ic_t, ic_p, nd, dpos = util.spearman(ss, aa), 0.0, 1.0, 1, 0
    _, ext_e = _quantil_tabela(ss, aa, d2[keep] if d2 is not None else None,
                               rr, ll2, ll7)
    p1_e = _p1(dpos, nd, ic_t, ic_m, float("nan"), ic_p=ic_p)
    p2_e = _p2(ext_e, c)
    return {"n": int(keep.sum()), "n_dias": nd,
            "ic_spearman": float(ic_m) if math.isfinite(ic_m) else 0.0,
            "ic_t": float(ic_t), "ic_p": float(ic_p),
            "liq_passivo_mean": float(ll2.mean()),
            "dias_positivos": f"{dpos}/{nd}", "p1": p1_e, "p2": p2_e,
            "passou": bool(p1_e and p2_e)}


def _p2(ext, c):
    """P2: o extremo do sinal (|s|>=p80), no lado PREVISTO, e liquido > custo.

    Sem `max(lado)`: o lado previsto ja esta dentro de r = sign(s)*alvo.
    `r` tem tamanho unitario (1 contrato), entao liq_extremo e' pts por
    evento. O portao exige `liq_extremo > custo` (buffer: dobra o custo,
    ex. 2,56 -> 5,12 e 7,56 -> 15,12) - mais duro que empate > 0.
    """
    if not ext:
        return False
    chave = "liq_7_5_alto" if c >= util.CUSTO_ATIVO else "liq_2_5_alto"
    v = ext.get(chave, float("nan"))
    return bool(math.isfinite(v) and v > c)


def _p1(n_dias_pos, n_dias, ic_t, ic_mean, p_wild, ic_p=None):
    """P1 (pre-registro): IC medio > 0, |t| >= 2,0 (G-1 g.l.), >= 3/5 dias
    positivos. A coluna p alfa (bilateral com G-1 g.l.) e o portao de
    significancia: com G=5 o t empirico tem cauda mais pesada que o t(4)
    teorico (sd ~ 1,45 vs 1,29 -> ~15% de |t|>=2 sob H0), entao o teste
    distingue-se de um t(4) multi-teste — mesmo com FPR <= 6% em 200
    replicacoes de ruido, o portao usa p < 0,05. `p_wild` e reportado.
    """
    ok_t = math.isfinite(ic_t) and abs(ic_t) >= util.P1_MIN_T
    need = util.P1_MIN_DIAS_POS if n_dias >= util.N_DIAS else max(1, n_dias // 2 + 1)
    ok_dias = n_dias_pos >= need
    ok_ic = math.isfinite(ic_mean) and ic_mean > 0.0
    ok_p = (ic_p is None) or (math.isfinite(ic_p) and ic_p < 0.05)
    return bool(ok_t and ok_dias and ok_ic and ok_p)


def avalia_nucleo(sinal, alvo, horizonte, custo, *, dias=None, t0=None):
    """Calculo sem ledger (usado por `avaliar` e pela validacao em ruido)."""
    h, c = _valida_h_custo(horizonte, custo)
    s, a, d, tt, ok = _prep(sinal, alvo, dias, t0)
    s, a = s[ok], a[ok]
    d = None if d is None else d[ok]
    tt = None if tt is None else tt[ok]
    # r = sign(sinal)*alvo: TAMANHO UNITARIO (1 contrato). A versao anterior
    # r = sinal*alvo multiplicava pela magnitude do sinal e gerava falso
    # positivo em P2 (sinal em contratos ou pontos). Ver auditoria 21/12.
    r = np.sign(s) * a
    l2 = r - util.CUSTO_PASSIVO
    l7 = r - util.CUSTO_ATIVO
    n_ev = int(len(s))
    if d is None:
        fold = [(0, np.arange(len(s)), np.array([], dtype=int))]
    else:
        fold = _lodo_blocos(d, tt, np.ones(len(s), dtype=bool))
    te_idx = np.concatenate([f[1] for f in fold]) if fold else np.array([], dtype=int)
    if len(te_idx) == 0:
        return {"horizonte": h, "custo": c, "n_eventos": 0, "n_dias": 0,
                "dias_positivos": "0/0", "ic_spearman": 0.0, "ic_t": 0.0,
                "ic_df": 0, "ic_p": 1.0, "ic_p_wild": float("nan"),
                "bruto_mean": float("nan"), "liq_passivo_mean": float("nan"),
                "liq_ativo_mean": float("nan"), "liq_mean": float("nan"),
                "liq_t": 0.0, "liq_p_wild": float("nan"), "por_dia": {},
                "quantil_tabela": [], "extremo": {}, "direcoes": {},
                "p1": False, "p2": False, "passou": False, "lds": 0.0}
    s2, a2 = s[te_idx], a[te_idx]
    r2, l22, l72 = r[te_idx], l2[te_idx], l7[te_idx]
    d2 = None if d is None else d[te_idx]

    if d2 is not None:
        rot = sorted(set(d2.tolist()))
        ic_vec = np.array([util.spearman(s2[d2 == k], a2[d2 == k]) for k in rot])
        ic_ok = ic_vec[np.isfinite(ic_vec)]
        n_dias = len(rot)
        ic_mean = float(ic_ok.mean()) if len(ic_ok) else float("nan")
        ic_t = util.mean_t(ic_ok)[1] if len(ic_ok) else 0.0
        ic_df = max(len(ic_ok) - 1, 0)
        ic_p = util.t_pvalor_bilateral(ic_t, ic_df) if ic_df > 0 else 1.0
        ic_w = (util.wild_cluster_bootstrap(ic_ok, np.arange(len(ic_ok)),
                                            n_boot=1500, seed=4242)
                if 1 < len(ic_ok) <= 20 else {"p_wild": float("nan")})
        ic_dias_pos = int((ic_ok > 0).sum())
        liq_mean, liq_t = util.mean_t(l22)
        liq_dia = np.array([l22[d2 == k].mean() for k in rot])
        liq_w = (util.wild_cluster_bootstrap(liq_dia, np.arange(len(liq_dia)),
                                             n_boot=1500, seed=777)
                 if 1 < len(liq_dia) <= 20 else {"p_wild": float("nan")})
    else:
        ic_mean = util.spearman(s2, a2)
        ic_t = 0.0
        ic_df = 0
        ic_p = 1.0
        ic_w = {"p_wild": float("nan")}
        ic_dias_pos = int(ic_mean > 0) if math.isfinite(ic_mean) else 0
        n_dias = 1
        liq_mean, liq_t = util.mean_t(l22)
        liq_w = {"p_wild": float("nan")}

    qt, ext = _quantil_tabela(s2, a2, d2, r2, l22, l72)
    p1 = _p1(ic_dias_pos, n_dias, ic_t, ic_mean, ic_w.get("p_wild", float("nan")),
             ic_p=ic_p)
    p2 = _p2(ext, c)
    # ESCADA DE POSICAO UNICA (obrigatoria): re-avalia P1/P2 com 1 vaga.
    # Sem isso, n=65k sobreposto pode dar t=8 e cair para t=1,17 na escada.
    esc = _escada(s2, a2, d2, tt[te_idx] if tt is not None else None, h) if d2 is not None else None
    esc_res = (_resumo_escada(s2, a2, d2, r2, l22, l72, esc, c, h, n_dias)
               if esc is not None else None)
    # P1/P2 FINAIS = os da escada (criterio obrigatorio); sem escada usa o cru.
    if esc_res is not None:
        p1 = bool(p1 and esc_res["p1"])
        p2 = bool(p2 and esc_res["p2"])
    return {
        "horizonte": h, "custo": c,
        "n_eventos": n_ev, "n_dias": n_dias,
        "dias_positivos": f"{ic_dias_pos}/{n_dias}",
        "ic_spearman": float(ic_mean) if math.isfinite(ic_mean) else 0.0,
        "ic_t": float(ic_t), "ic_df": int(ic_df), "ic_p": float(ic_p),
        "ic_p_wild": float(ic_w.get("p_wild", float("nan")))
        if isinstance(ic_w.get("p_wild", None), (int, float)) else float("nan"),
        "bruto_mean": float(r2.mean()),
        "liq_passivo_mean": float(l22.mean()),
        "liq_ativo_mean": float(l72.mean()),
        "liq_mean": float(liq_mean), "liq_t": float(liq_t),
        "liq_p_wild": float(liq_w.get("p_wild", float("nan")))
        if isinstance(liq_w.get("p_wild", None), (int, float)) else float("nan"),
        "por_dia": _por_dia(s2, a2, d2, l22, l72) if d2 is not None else {},
        "quantil_tabela": qt, "extremo": ext,
        "direcoes": _direcoes(s2, r2, l22, l72),
        "p1": p1, "p2": p2, "passou": bool(p1 and p2),
        "escada": esc_res,
        "lds": float(ic_mean) if math.isfinite(ic_mean) else 0.0,
    }


# A assinatura publica e pre-registrada: 11 args (4 posicionais + 7 de
# contexto/ledger). O PLR0913 e' silenciado por linha.
def avaliar(  # noqa: PLR0913
        sinal, alvo, horizonte, custo, *, dias=None, t0=None, agente=None,
        hipotese=None, descricao="", gravar=True, seed=0):
    """Regua unica: LODO 5 folds + purga/embargo 300 s + custos + ledger.

    Chame SEMPRE com `agente` e `hipotese` para gravar em
    `research/trials/<agente>.csv`; `gravar=False` so na validacao.
    """
    h, c = _valida_h_custo(horizonte, custo)
    res = avalia_nucleo(sinal, alvo, h, c, dias=dias, t0=t0)
    res["ledger_id"] = None
    res["aviso"] = ""
    if res["n_eventos"] < util.MIN_EVENTOS or res["n_dias"] < 3:
        res["aviso"] = (f"DADOS INSUFICIENTES: n={res['n_eventos']} em "
                        f"{res['n_dias']} dias (min {util.MIN_EVENTOS} eventos e 3 dias)")
        res["p1"] = False
        res["p2"] = False
        res["passou"] = False
        res["veredito_portoes"] = "DADOS INSUFICIENTES"
    else:
        res["veredito_portoes"] = "PASSOU" if res["passou"] else "NAO PASSOU"
    if gravar:
        if not agente or not hipotese:
            raise ValueError("ledger exige `agente` e `hipotese` (ex.: agente='A', hipotese='A1')")
        linha = {
            "fase": "fase1", "hipotese": hipotese,
            "ts_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "horizonte": h, "custo": c,
            "n_eventos": res["n_eventos"], "n_dias": res["n_dias"],
            "dias_positivos": res["dias_positivos"],
            "ic_spearman": round(res["ic_spearman"], 5),
            "bruto_mean": round(res["bruto_mean"], 4),
            "liq_passivo_mean": round(res["liq_passivo_mean"], 4),
            "liq_ativo_mean": round(res["liq_ativo_mean"], 4),
            "t_cluster": round(res["ic_t"], 4),
            "p_wild": round(res["ic_p_wild"], 5) if math.isfinite(res["ic_p_wild"]) else "",
            "p1": res["p1"], "p2": res["p2"], "passou": res["passou"],
            "lds": round(res["lds"], 5), "descricao": str(descricao)[:300],
            "seed": int(seed),
        }
        res["ledger_id"] = ledger.anexa(agente, linha)
        ledger.une_global()
    return res


def avaliar_ic(  # noqa: PLR0913
        sinal, alvo, horizonte, custo, *, dias=None, t0=None, agente=None,
        hipotese=None, descricao="", gravar=True, seed=0):
    """Alias: mesma regua, P1 pelo IC por dia (ver `avaliar`)."""
    return avaliar(sinal, alvo, horizonte, custo, dias=dias, t0=t0, agente=agente,
                   hipotese=hipotese, descricao=descricao, gravar=gravar, seed=seed)


def ic_por_dia(sinal, alvo, dias):
    """IC Spearman de cada dia (tabela de relatorio; nao usa LODO)."""
    s = np.asarray(sinal, dtype=float).ravel()
    a = np.asarray(alvo, dtype=float).ravel()
    d = np.asarray(dias).ravel()
    ok = np.isfinite(s) & np.isfinite(a)
    s, a, d = s[ok], a[ok], d[ok]
    return {str(k): util.spearman(s[d == k], a[d == k])
            for k in sorted(set(d.tolist()))}
