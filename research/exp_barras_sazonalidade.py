from __future__ import annotations

"""Barras de informacao (Time/Tick/Volume/Range) e sazonalidade amplitude/custo.

Compara 9 relogios de barra no WINZ26 (5 pregoes, janela comum 09:52:38-14:41:57):
  Time  : 15s, 60s
  Tick  : 100, 300 ticks
  Volume: 500, 1500 contratos
  Range : 25, 50 pts (fechamento em last, sobre o caminho de ticks)

Metricas por relogio, global e por faixa horaria (09:30-10:30, 10:30-12:00,
12:00-14:40):
  n, amplitude mediana (|close_t - close_{t-1}| em pts), amplitude p75,
  curtose excessiva e Jarque-Bera (p-valor chi2_2), ACF(1,2,5),
  razao amplitude mediana / CUSTO_PASSIVO (2.56) e / CUSTO_ATIVO (7.56).

Regras congeladas:
  - custo SOMENTE de sanitizacao.py (CUSTO_PASSIVO, CUSTO_ATIVO, GAP_ALERTA_S).
  - barra nao cruza lacuna > GAP_ALERTA_S (fronteira de sessao) nem troca de
    dia: em cada lacuna a barra corrente e' fechada e zera o acumulador.
  - fim do pregao: barra residual e' fechada (nao descarta volume).
  - amplitude = |close_t - close_{t-1}| dentro do mesmo bloco continuo;
    primeiro fechamento apos lacuna nao tem barra anterior valida.
  - retornos padronizados por hora (z = r / MAD_da_hora) para o diagnostico de
    forma; o Jarque-Bera e' reportado tanto na serie bruta (r) quanto na
    normalizada por faixa. ACF e' reportado em r (bruta) e z (normalizada).
  - Jarque-Bera exato com p-valor chi2_2 = exp(-JB/2) (sem scipy).
  - fechamento de barra de tempo = mid (ultimo snapshot <= corte, book de
    100 ms); barras de tick/volume/range fecham em last (preco negociado).

Uso: env -u PYTHONPATH .venv/bin/python research/exp_barras_sazonalidade.py
Saida: research/exp_barras_sazonalidade.json
"""
import json
import math
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import cache_loader as C  # noqa: E402
import sanitizacao as S  # noqa: E402

DIAS = C.DIAS
FAIXAS = (
    ("0930_1030", 9 * 3600 + 30 * 60, 10 * 3600 + 30 * 60),
    ("1030_1200", 10 * 3600 + 30 * 60, 12 * 3600),
    ("1200_1440", 12 * 3600, 14 * 3600 + 40 * 60),
)
RELOGIOS = (
    ("time_15s", "time", 15.0),
    ("time_60s", "time", 60.0),
    ("tick_100", "tick", 100.0),
    ("tick_300", "tick", 100.0 * 3),
    ("vol_500", "vol", 500.0),
    ("vol_1500", "vol", 1500.0),
    ("range_25", "range", 25.0),
    ("range_50", "range", 50.0),
)
SAIDA = os.path.join(RAIZ, "research", "exp_barras_sazonalidade.json")


# --------------------------------------------------------------------------
# Distribuicao: curtose, Jarque-Bera, ACF
# --------------------------------------------------------------------------
def curtose_exc(x):
    x = np.asarray(x, dtype=float)
    if len(x) < 4:
        return float("nan")
    m = x.mean()
    s = x.std()
    if s == 0:
        return float("nan")
    return float(((x - m) ** 4).mean() / s ** 4 - 3.0)


def jarque_bera(x):
    """(JB, p) exatos; p da chi2_2 = exp(-JB/2)."""
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < 4:
        return float("nan"), float("nan")
    m = x.mean()
    s = x.std()
    if s == 0:
        return float("nan"), float("nan")
    z = (x - m) / s
    skew = float((z ** 3).mean())
    kurt = float((z ** 4).mean() - 3.0)
    jb = n / 6.0 * (skew ** 2 + kurt ** 2 / 4.0)
    return float(jb), float(math.exp(-jb / 2.0))


def acf_lag(x, lag):
    x = np.asarray(x, dtype=float)
    if len(x) <= lag + 2:
        return float("nan")
    x = x - x.mean()
    d = (x * x).sum()
    if d == 0:
        return float("nan")
    return float((x[lag:] * x[:-lag]).sum() / d)


def _mad_por_hora(sod, r):
    """Retorno padronizado por hora: z = r / MAD da hora (0.6745*MAD ~ sigma)."""
    z = np.full(len(r), np.nan)
    h = (sod // 3600).astype(int)
    for hh in np.unique(h):
        m = h == hh
        rr = r[m]
        if len(rr) < 3:
            continue
        mad = float(np.median(np.abs(rr - np.median(rr))))
        esc = 0.6745 * mad if mad > 0 else float(rr.std())
        if esc > 0:
            z[m] = rr / esc
    return z


# --------------------------------------------------------------------------
# Barras: cada retorno de barra e' um dict (t_fim, sod_fim, close, r, bloco)
# --------------------------------------------------------------------------
def _blocos(ts):
    """Quebra o caminho de ticks em blocos continuos (lacuna <= GAP_ALERTA_S)."""
    ts = np.asarray(ts, dtype=float)
    corte = np.where(np.diff(ts) > S.GAP_ALERTA_S)[0] + 1
    return np.split(np.arange(len(ts)), corte)


def _conta_sod(ts):
    """SOD (America/Sao_Paulo, UTC-3) de um array de epoch s, vetorizado."""
    ts = np.asarray(ts, dtype=float)
    return (ts - 3.0 * 3600.0) % 86400.0


def barras_time(d, passo):
    """Barras de tempo (passo s) com fechamento no mid do ultimo snap <= fim."""
    bts = np.asarray(d.bts, dtype=float)
    mid = np.asarray(d.mid, dtype=float)
    sod_b = _conta_sod(bts)
    out = []
    for bloco in _blocos(bts):
        t0, t1 = bts[bloco[0]], bts[bloco[-1]]
        k = math.ceil(t0 / passo) * passo
        prev = None
        while k <= t1 + 1e-9:
            j = int(np.searchsorted(bts, k, side="right")) - 1
            if j >= 0:
                close = float(mid[j])
                out.append({"t": float(k), "sod": float(sod_b[j]),
                            "close": close,
                            "r": (close - prev) if prev is not None else float("nan")})
                prev = close
            k += passo
    return out


def _barras_por_regra(d, regra, alvo):
    """Barras de tick (regra=tick, alvo=ticks) e volume (regra=vol, alvo=contr)."""
    ts = np.asarray(d.ts, dtype=float)
    last = np.asarray(d.last, dtype=float)
    vol = np.asarray(d.vol, dtype=float)
    sod = _conta_sod(ts)
    out = []
    for bloco in _blocos(ts):
        acc = 0.0
        n = 0
        prev = None
        for i in bloco:
            acc += 1.0 if regra == "tick" else float(vol[i])
            n += 1
            if acc >= alvo:
                close = float(last[i])
                out.append({"t": float(ts[i]), "sod": float(sod[i]),
                            "close": close, "n": n,
                            "r": (close - prev) if prev is not None else float("nan")})
                prev = close
                acc = 0.0
                n = 0
        if n > 0:
            i = int(bloco[-1])
            close = float(last[i])
            out.append({"t": float(ts[i]), "sod": float(sod[i]), "close": close,
                        "n": n, "r": (close - prev) if prev is not None else float("nan")})
    return out


def _barras_range_burst(d, alvo, janela_s=1.0):
    """Range bars: burst de >= alvo pts em <= janela_s (ultimo movimento).

    Vetorizado: para cada tick i, j(i) = ultimo tick com t <= t_i + janela_s
    (busca com two-pointer); a barra dispara quando o range do burst
    [i, j(i)] >= alvo e o burst anterior (ultimo disparo) ja terminou.
    """
    ts = np.asarray(d.ts, dtype=float)
    last = np.asarray(d.last, dtype=float)
    sod = _conta_sod(ts)
    out = []
    for bloco in _blocos(ts):
        tb = ts[bloco]
        lb = last[bloco]
        j = np.searchsorted(tb, tb + janela_s, side="right") - 1
        j = np.minimum(j, len(tb) - 1)
        # max/min do burst [i, j(i)] -> rolling via listas curtas (burst ~ 1s)
        i = 0
        prev = None
        while i < len(tb):
            k = int(j[i])
            seg = lb[i:k + 1]
            move = float(seg.max() - seg.min())
            if move >= alvo:
                idx = int(bloco[k])
                close = float(last[idx])
                out.append({"t": float(tb[k]), "sod": float(sod[idx]),
                            "close": close, "move": move,
                            "r": (close - prev) if prev is not None else float("nan")})
                prev = close
                i = k + 1
            else:
                i += 1
    return out


def barras(d, relogio):
    """Lista de barras (dict) para o relogio (tipo, alvo)."""
    _, tipo, alvo = relogio
    if tipo == "time":
        return barras_time(d, alvo)
    if tipo in ("tick", "vol"):
        return _barras_por_regra(d, tipo, alvo)
    return _barras_range_burst(d, alvo)


# --------------------------------------------------------------------------
# Metricas de uma serie de barras
# --------------------------------------------------------------------------
def _metricas_ret(r, sod, z=None):
    """Forma, ACF e custo para uma janela de retornos r (ja finitos).

    `z` e' o retorno padronizado por hora (MAD), com mesmo comprimento de r.
    """
    r = np.asarray(r, dtype=float)
    out = _metricas_vazias()
    if len(r) < 4:
        return out
    absr = np.abs(r)
    out["amp_med"] = float(np.median(absr))
    out["amp_p75"] = float(np.percentile(absr, 75))
    out["kurt"] = curtose_exc(r)
    out["jb"], out["jb_p"] = jarque_bera(r)
    out["acf1"] = acf_lag(r, 1)
    out["acf2"] = acf_lag(r, 2)
    out["acf5"] = acf_lag(r, 5)
    out["razao_passivo"] = out["amp_med"] / S.CUSTO_PASSIVO
    out["razao_ativo"] = out["amp_med"] / S.CUSTO_ATIVO
    out["n"] = int(len(r))
    if z is not None and len(z) == len(r):
        rz = np.asarray(z, dtype=float)
        rz = rz[np.isfinite(rz)]
        out["kurt_z"] = curtose_exc(rz)
        out["jb_z"], out["jb_p_z"] = jarque_bera(rz)
        out["acf1_z"] = acf_lag(rz, 1)
    return out


def _metricas_vazias():
    return {"n": 0, "amp_med": None, "amp_p75": None, "kurt": None,
            "kurt_z": None, "jb": None, "jb_p": None, "jb_z": None, "jb_p_z": None,
            "acf1": None, "acf2": None, "acf5": None, "acf1_z": None,
            "razao_passivo": None, "razao_ativo": None}


def analisa_relogio(bs):
    """Metricas globais e por faixa horaria para uma lista de barras."""
    sod = np.array([b["sod"] for b in bs], dtype=float)
    r = np.array([b["r"] for b in bs], dtype=float)
    ok = np.isfinite(r) & np.isfinite(sod)
    z = _mad_por_hora(sod[ok], r[ok]) if ok.sum() >= 4 else None
    res = {"global": _metricas_ret(r[ok], sod[ok], z) if ok.sum() >= 4
           else _metricas_vazias(), "faixas": {}, "ret": (r, sod, ok)}
    for nome, lo, hi in FAIXAS:
        m = ok & (sod >= lo) & (sod < hi)
        zz = _mad_por_hora(sod[m], r[m]) if m.sum() >= 4 else None
        res["faixas"][nome] = _metricas_ret(r[m], sod[m], zz)
    return res


def analisa_dia(dia):
    d = C.carrega(dia)
    res = {"dia": dia, "n_snaps": int(d.n), "n_ticks": int(len(d.ts)),
           "relogios": {}}
    for rel in RELOGIOS:
        bs = barras(d, rel)
        met = analisa_relogio(bs)
        met.pop("ret", None)
        met["n_barras"] = int(len(bs))
        met["n_validos"] = int(sum(1 for b in bs if np.isfinite(b["r"])))
        met["n_faixa"] = {k: met["faixas"][k]["n"] for k, _, _ in FAIXAS}
        res["relogios"][rel[0]] = met
    return res


# --------------------------------------------------------------------------
# Tabela comparativa (agrega os 5 dias por mediana e por dia)
# --------------------------------------------------------------------------
def _med(vals):
    v = [x for x in vals if x is not None and np.isfinite(x)]
    return float(np.median(v)) if v else None


def tabela(por_dia):
    """Tabela comparativa: mediana entre dias de cada metrica, por relogio."""
    dias = [x for x in por_dia.values() if "relogios" in x]
    out = {"relogios": {}, "faixas": {}}
    for rel in RELOGIOS:
        nome = rel[0]
        linhas = [x["relogios"][nome]["global"] for x in dias]
        if not linhas:
            continue
        out["relogios"][nome] = _linha_agregada(linhas)
    for faixa, _, _ in FAIXAS:
        bloco = {}
        for rel in RELOGIOS:
            nome = rel[0]
            linhas = [x["relogios"][nome]["faixas"][faixa]
                      for x in dias if "relogios" in x]
            bloco[nome] = _linha_agregada(linhas)
        out["faixas"][faixa] = bloco
    return out


def _linha_agregada(linhas):
    campos = ("n", "amp_med", "amp_p75", "kurt", "kurt_z", "jb", "jb_p",
              "acf1", "acf2", "acf5", "acf1_z", "razao_passivo", "razao_ativo")
    out = {c: _med([ln.get(c) for ln in linhas]) for c in campos}
    out["n_dias"] = int(sum(1 for ln in linhas if (ln.get("n") or 0) >= 4))
    return out


def _campo(ln, c):
    if c == "razao_pas":
        return ln.get("razao_passivo")
    if c == "razao_at":
        return ln.get("razao_ativo")
    return ln.get(c)


def _fmt(v, casas=3):
    if v is None:
        return "   -  "
    if not np.isfinite(v):
        return "   -  "
    if abs(v) >= 1e4:
        return f"{v:8.1e}"
    return f"{v:8.{casas}f}"


def imprime(por_dia, tab):
    print("=" * 100)
    print("BARRAS DE INFORMACAO (Time/Tick/Volume/Range) x SAZONALIDADE")
    print(f"custos: passivo={S.CUSTO_PASSIVO:.2f} ativo={S.CUSTO_ATIVO:.2f} "
          f"gap={S.GAP_ALERTA_S:.1f}s | janela 09:52:38-14:41:57 | 5 dias")
    print("=" * 100)
    cab = ("n", "amp_med", "kurt", "jb", "jb_p", "acf1", "acf2", "acf5",
           "razao_pas", "razao_at")
    for nome, rel in ((r[0], r) for r in RELOGIOS):
        print(f"\n--- {nome} ({rel[1]}, alvo={rel[2]:g}) ---")
        print(f"{'dia/faixa':14s}" + "".join(f"{c:>10s}" for c in cab))
        for dia, x in por_dia.items():
            if "relogios" not in x:
                continue
            ln = x["relogios"][nome]["global"]
            print(f"{dia:14s}" + "".join(
                _fmt(_campo(ln, c)) for c in cab))
        print(f"{'MEDIANA':14s}" + "".join(
            _fmt(_campo(tab["relogios"][nome], c)) for c in cab))
        for faixa, _, _ in FAIXAS:
            ln = tab["faixas"][faixa][nome]
            print(f"{faixa:14s}" + "".join(_fmt(_campo(ln, c)) for c in cab))


def _limpa(x):
    """Converte NaN/inf em None (JSON valido) recursivamente."""
    if isinstance(x, dict):
        return {k: _limpa(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_limpa(v) for v in x]
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def main(argv=None):
    del argv
    por_dia = {}
    for dia in DIAS:
        print(f"carregando {dia}...", flush=True)
        por_dia[dia] = analisa_dia(dia)
    tab = tabela(por_dia)
    imprime(por_dia, tab)
    saida = {"dias": DIAS, "custos": {"passivo": S.CUSTO_PASSIVO,
                                      "ativo": S.CUSTO_ATIVO,
                                      "gap_alertas": S.GAP_ALERTA_S},
             "faixas": [(n, lo, hi) for n, lo, hi in FAIXAS],
             "por_dia": por_dia, "tabela": tab}
    with open(SAIDA, "w") as fh:
        json.dump(_limpa(saida), fh, default=float, indent=1, ensure_ascii=False)
    print(f"\n-> {os.path.relpath(SAIDA, RAIZ)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
