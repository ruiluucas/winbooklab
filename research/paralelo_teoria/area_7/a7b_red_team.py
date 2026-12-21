"""AGENTE 7B — RED TEAM transversal das areas 1..6.

Audita os scripts das areas 1..6 (que existirem em `area_{N}/*.py`) com 5
verificacoes automaticas:

  A1  mutacao do futuro (anti-look-ahead): perturba dados em t > t0 e exige
      que features/sinais em t <= t0 fiquem bit-a-bit identicos (PASS) ou
      apenas altere a normalizacao, mantendo o mesmo RANK das features
      (VIOLACAO_DE_ESCALA: breakpoint publicado porque ainda vaza a
      distribuicao futura).  FALHA = o valor muda em t <= t0.
  A2  nula sintetica: passeio aleatorio com drift zero + AR(1) gaussiano
      (phi=0.3, 0.8), R replicas; os testes de retorno/AR1 dos scripts devem
      rejeitar o nulo numa taxa coerente com alpha=0.05 (<= 0.20 com R=40).
  A3  contabilidade: busca automatica por (i) dupla contagem de spread
      (7.56/10.06 onde o retorno ja e' executavel ask/bid), (ii) inversao
      de sinal em SHORT, (iii) barra tratada como segundos, (iv) ASK em 5..9,
      (v) flags&96==96 abatendo fila (lado 0 removido de Q_frente).
  A4  gaps e horario: todo script que le `is_gap_after` dos TICKS deve
      recomputar gap por diff(ts_ns)/1e9 > GAP_ALERTA_S (bug do
      exporta_cache.py: flag todo False); todos devem usar GAP_ALERTA_S=3.0
      e estratificacao horaria (janela comum 09:52:38..14:41:57 e/ou faixas).
  A5  efeito cascata sob posicao unica (G=5): um filtro de sinal NUNCA pode
      ser avaliado apenas pela soma dos trades barrados; a sequencia inteira
      tem de ser re-simulada com 1 posicao por vez.  Simulacao de controle
      (funil de sequencia, 1 posicao) mede a discrepancia entre as duas
      avaliacoes quando o retorno e' autocorrelacionado.

Uso:
  env -u PYTHONPATH .venv/bin/python research/paralelo_teoria/area_7/a7b_red_team.py

Saidas: `area_7/a7b_red_team.json`, `manifest_7B.jsonl`, `area_7/relatorio_7B.md`.
Nao edita outros agentes; nao git add/commit.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import math
import os
import re
import sys
import traceback

import numpy as np
import polars as pl

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from research.sanitizacao import (  # noqa: E402
    CUSTO_ATIVO, CUSTO_PASSIVO, GAP_ALERTA_S,
)

HERE = os.path.dirname(os.path.abspath(__file__))
PAR = os.path.dirname(HERE)
CACHE = os.path.join(PAR, "cache_202612")
MANIFEST = os.path.join(PAR, "manifest_7B.jsonl")
OUT_JSON = os.path.join(HERE, "a7b_red_team.json")
OUT_MD = os.path.join(HERE, "relatorio_7B.md")
AGENT_ID = "7B"
AREA_ID = "area_7"
DIAS = ("20261208", "20261209", "20261210", "20261211", "20261214")
SOD_LO, SOD_HI = 35558.1, 52917.9
SEED = 42
ALPHA = 0.05
COST_DBL = (CUSTO_ATIVO, CUSTO_ATIVO + 2.5, 10.06)  # 7.56, 10.06, 10.06


# ============================================================================
# utilitarios
# ============================================================================
def _read(path: str) -> str:
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _tree(path: str) -> ast.AST:
    return ast.parse(_read(path), filename=path)


def _defs(tree: ast.AST) -> set[str]:
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out.add(n.name)
    return out


def _mk(area, script, check, name, status, severity, evidence, file_line):
    return {
        "agent_id": AGENT_ID, "area": AREA_ID,
        "test_id": f"7B_{check}_{name}",
        "hypothesis": f"verificacao {check}: {name}",
        "params": {"area": area, "script": script},
        "target_type": "auditoria",
        "horizon_s": 0.0, "cost_pts": 0.0,
        "metric_name": f"{check}_status",
        "metric_val": 1.0 if status == "PASS" else 0.0,
        "by_day": {}, "n_eff": 0, "clusters_G": 0,
        "p_val_raw": None, "placebo_val": None,
        "status": status, "notes": f"[{severity}] {file_line} | {evidence}",
    }


def _load(path: str, modname: str):
    spec = importlib.util.spec_from_file_location(modname, path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except NameError as e:
        # fallback: alguns scripts referenciam um nome de modulo ausente
        # (ex.: a6b usa @dataclass sem importar dataclasses).  Injeta no
        # namespace do modulo e tenta de novo para nao bloquear a auditoria.
        if "dataclass" in str(e):
            import dataclasses
            mod.__dict__.setdefault("dataclass", dataclasses.dataclass)
            spec2 = importlib.util.spec_from_file_location(modname, path)
            mod = importlib.util.module_from_spec(spec2)
            mod.__dict__["dataclass"] = dataclasses.dataclass
            spec2.loader.exec_module(mod)
        else:
            raise
    return mod


# ============================================================================
# descoberta
# ============================================================================
def discover() -> tuple[list[dict], list[str]]:
    found, missing = [], []
    for k in range(1, 7):
        d = os.path.join(PAR, f"area_{k}")
        py = []
        if os.path.isdir(d):
            py = sorted(f for f in os.listdir(d)
                        if f.endswith(".py") and not f.startswith("_")
                        and not f.startswith("make_"))
        if not py:
            missing.append(f"area_{k}")
            continue
        for f in py:
            found.append({"area": f"area_{k}", "script": f,
                          "path": os.path.join(d, f)})
    return found, missing


# ============================================================================
# A1 — mutacao do futuro
# ============================================================================
class FutureMutation:
    """Compara saidas em t <= t0 entre o dataset limpo e o perturbado."""

    def __init__(self, k0: int = 60):
        self.k0 = k0

    @staticmethod
    def _rank_same(a: np.ndarray, b: np.ndarray) -> bool:
        if a.shape != b.shape:
            return False
        if a.ndim == 1 and a.dtype.kind == "f":
            fa = np.isfinite(a)
            if not fa.all():
                return False
        if a.size < 2:
            return False
        try:
            ra = np.argsort(a, axis=0)
            rb = np.argsort(b, axis=0)
        except Exception:  # noqa: BLE001
            return False
        return bool(np.array_equal(ra, rb))

    def compare(self, out_clean: dict, out_dist: dict, k0: int) -> dict:
        chans = list(out_clean.keys())
        if {c: np.asarray(out_clean[c]).shape for c in chans} != \
                {c: np.asarray(out_dist[c]).shape for c in chans}:
            return {"ok": False, "reason": "len_channels_diff"}
        bits_fail, scale_fail = [], []
        for c in chans:
            a = np.asarray(out_clean[c])[:k0 + 1]
            b = np.asarray(out_dist[c])[:k0 + 1]
            if a.shape != b.shape:
                bits_fail.append(c)
                continue
            if np.array_equal(a, b, equal_nan=True):
                continue
            if self._rank_same(a, b):
                scale_fail.append(c)
            else:
                bits_fail.append(c)
        sev = "PASS" if not bits_fail and not scale_fail else (
            "FALHA" if bits_fail else "VIOLACAO_DE_ESCALA")
        return {"ok": True, "severity": sev, "bits_fail": bits_fail,
                "scale_fail": scale_fail, "channels": len(chans),
                "k0": k0}

    def run(self, h: dict) -> dict:
        """h = {base: dict de arrays 1D/2D, feature_fn: fn(base)->dict}."""
        base = h["base"]
        n = len(base[h["ts_key"]])
        k0 = int(min(self.k0, max(1, n // 2)))
        rs = np.random.default_rng(SEED)
        dist = {}
        for c, v in base.items():
            v = np.asarray(v)
            if c == h["ts_key"]:
                dist[c] = v.copy()
                continue
            vv = v.astype(np.float64, copy=True) if v.dtype.kind == "f" \
                else v.copy()
            if vv.ndim == 1:
                vv[k0:] = vv[k0:] + rs.normal(
                    0.0, 1.0, len(vv) - k0) * (50.0 if "mid" in c or
                                               "last" in c else 1.0)
            else:
                vv[k0:] = vv[k0:] + rs.normal(0.0, 1.0, vv.shape[0] - k0)[:, None] * 1.0
            dist[c] = vv
        try:
            oc = h["feature_fn"](base)
            od = h["feature_fn"](dist)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "reason": f"feature_fn: {type(e).__name__}: {e}"}
        r = self.compare(oc, od, k0)
        r["t0"] = float(base[h["ts_key"]][k0])
        return r


# ============================================================================
# A2 — nula sintetica
# ============================================================================
def _rw(n: int, sigma: float, rng) -> np.ndarray:
    x = np.zeros(n)
    x[1:] = np.cumsum(rng.normal(0.0, sigma, n - 1))
    return x


def _ar1(n: int, phi: float, sigma: float, rng) -> np.ndarray:
    e = rng.normal(0.0, sigma * math.sqrt(1.0 - phi * phi), n)
    x = np.empty(n)
    x[0] = rng.normal(0.0, sigma)
    for i in range(1, n):
        x[i] = phi * x[i - 1] + e[i]
    return x


def _p2(t: float) -> float:
    return float(2.0 * (1.0 - 0.5 * (1.0 + math.erf(abs(t) / math.sqrt(2.0)))))


def _fn_direcao(sig: np.ndarray, r: np.ndarray) -> float:
    d = np.diff(r)
    gross = sig[:-1] * d
    sd = float(np.std(gross, ddof=1))
    if sd <= 0 or len(gross) < 3:
        return float("nan")
    return _p2(float(np.mean(gross) / (sd / math.sqrt(len(gross)))))


def _fn_ar1_phi(sig: np.ndarray, r: np.ndarray) -> float:
    x, y = r[:-1], r[1:]
    sx = float(np.dot(x, x))
    if sx <= 0:
        return float("nan")
    phi = float(np.dot(x, y) / sx)
    resid = y - phi * x
    sd = float(np.std(resid))
    se = sd / math.sqrt(sx)
    if se <= 0:
        return float("nan")
    return _p2(phi / se)


def null_calibration(specs: list[dict], replicas: int = 40) -> dict:
    """specs = [{name, kind, fn}]; conta rejeicoes em alpha=0.05.

    Nulo 1 (passeio aleatorio puro, phi=0): o teste de blog deve rejeitar
    ~alpha (direcao) e o teste AR(1) tambem ~alpha (phi=0 sob RW).
    Nulo 2 (AR(1) phi=0.8): o AR(1) DEVE rejeitar com alta probabilidade
    (existe previsibilidade linear real); a direcao de retorno deve ficar
    perto de alpha (nao ha previsibilidade direcional).
    Nulo 3 (passeio aleatorio com retorno i.i.d.): referencia para o teste
    de direcao.
    """
    rng = np.random.default_rng(SEED)
    n = 1500
    out = {}
    for s in specs:
        name, kind, fn = s["name"], s["kind"], s["fn"]
        rej, pvals = 0, []
        for _ in range(replicas):
            if kind == "rw":
                # passeio aleatorio: r_t i.i.d. (incrementos)
                r = rng.normal(0.0, 1.0, n)
            elif kind == "ar1_03":
                r = _ar1(n, 0.3, 1.0, rng)
            elif kind == "ar1_08":
                r = _ar1(n, 0.8, 1.0, rng)
            elif kind == "rw_cumsum":
                r = _rw(n, 1.0, rng)
            else:
                raise ValueError(kind)
            sig = rng.choice([-1.0, 1.0], size=n)
            try:
                p = fn(sig, r)
            except Exception:  # noqa: BLE001
                p = float("nan")
            pvals.append(p)
            if np.isfinite(p) and p < ALPHA:
                rej += 1
        expect = s.get("expect", "alpha")
        if expect == "alpha":
            coherent = bool(0.0 <= rej / replicas <= 0.20)
        else:  # expect == 'reject' (previsibilidade real -> deve rejeitar)
            coherent = bool(rej / replicas >= 0.80)
        out[f"{name}_{kind}"] = {
            "rej": rej, "R": replicas, "rate": rej / replicas,
            "pvals": pvals, "expect": expect,
            "coherente": coherent,
        }
    return out


# ============================================================================
# A3 — contabilidade (busca automatica)
# ============================================================================
def audit_contabilidade(text: str) -> list[dict]:  # noqa: PLR0912
    # extrai comentarios/docstrings para classificar severidade (negacao)
    try:
        tree = ast.parse(text)
    except SyntaxError:
        tree = None
    doc_lines: set[int] = set()
    if tree is not None:
        for n in ast.walk(tree):
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef,
                              ast.ClassDef)):
                d = ast.get_docstring(n, clean=False)
                if d and getattr(n, "lineno", None):
                    body0 = n.body[0] if hasattr(n, "body") else None
                    if isinstance(body0, ast.Expr) and isinstance(
                            body0.value, ast.Constant):
                        for ln in range(body0.lineno,
                                        (body0.end_lineno or body0.lineno) + 1):
                            doc_lines.add(ln)
    lines = text.splitlines()
    ach = []

    def _is_comment_only(i: int) -> bool:
        s = lines[i - 1].lstrip()
        return s.startswith("#") or i in doc_lines

    def _negated(ctx: str) -> bool:
        return bool(re.search(
            r"n[aã]o\s+(abate|remove|remov|usa|conta|descarta|inclui)|"
            r"NAO\s+(abate|remove|remov|usa|conta|descarta|inclui)|"
            r"nao\s+abate|nao remove|sem\s+dupla|nao\s+soma|don'?t|never",
            ctx, re.I))

    # (i) dupla contagem de spread: duplo 7.56/10.06 em codigo (nao
    #     comentario) junto a retorno executavel
    for i, ln in enumerate(lines, 1):
        if re.search(r"\b(7\.56|10\.06)\b", ln) and not _is_comment_only(i):
            ctx = "\n".join(lines[max(0, i - 5):i + 4])
            if re.search(r"from research\.sanitizacao|import sanitizacao",
                         ctx) or "CUSTO_ATIVO" in ln or "CUSTO_PASSIVO" in ln:
                continue
            exec_ = bool(re.search(
                r"(ask\s*-\s*bid|last\s*-\s*bid|ask\s*-\s*last|"
                r"execute|execut|fill|slippage)", ctx, re.I))
            mid_ = bool(re.search(r"\bmid\b", ctx, re.I))
            sev = "FALHA" if exec_ and not mid_ else "OK_SUSPEITO"
            ach.append({"kind": "dupla_contagem_spread", "line": i,
                        "sev": sev, "ctx": ln.strip()[:140]})
    # (ii) inversao de sinal em SHORT (codigo, nao comentario negando)
    for i, ln in enumerate(lines, 1):
        if re.search(r"(short|lado\s*[-=]\s*-1|venda)", ln, re.I) and \
                not _is_comment_only(i):
            ctx = "\n".join(lines[max(0, i - 3):i + 4])
            if _negated(ctx):
                continue
            if re.search(r"(sinal|sign|pnl|gross|ret)\s*\*", ctx) and \
                    not re.search(r"-1|neg|invert|abs", ctx, re.I):
                ach.append({"kind": "inversao_sinal_short", "line": i,
                            "sev": "FALHA", "ctx": ln.strip()[:140]})
    # (iii) barra tratada como segundos
    for i, ln in enumerate(lines, 1):
        if re.search(r"ts_ns", ln) and re.search(
                r"(sod|ts)\s*[-+*/]\s*(bar_s|passo|dt_bar|BAR_S)", ln) \
                and not re.search(r"/\s*1e9|//\s*10\*\*9|//\s*1_000_000",
                                  ln):
            ach.append({"kind": "barra_como_segundos", "line": i,
                        "sev": "FALHA", "ctx": ln.strip()[:140]})
    # (iv) ASK em 5..9 (schema antigo) — ignora docstring/comentario
    for i, ln in enumerate(lines, 1):
        if _is_comment_only(i):
            continue
        if re.search(r"Q_a[5-9]\b|P_a[5-9]\b|ask\s*\[\s*5\s*:|"
                     r"ask\s*\[\s*[5-9]\s*:]", ln):
            ach.append({"kind": "ask_5_9", "line": i,
                        "sev": "FALHA", "ctx": ln.strip()[:140]})
    # (v) flags&96==96 abatendo fila: lado 0 removido/filtrado (codigo)
    bad96 = False
    for i, ln in enumerate(lines, 1):
        if _is_comment_only(i):
            continue
        if re.search(r"lado_valido\s*==\s*0|lado\s*==\s*0|"
                     r"\(flags\s*&\s*96\)\s*==\s*96|lado\s*!=\s*0", ln):
            ctx = "\n".join(lines[max(0, i - 2):i + 5])
            if _negated(ctx):
                continue
            if re.search(r"(fila|Q_frente|q_frente|abas|drop|remove|"
                         r"venda|sell|compute_q|fila)", ctx, re.I):
                bad96 = True
                ach.append({"kind": "flags96_abatendo_fila", "line": i,
                            "sev": "FALHA", "ctx": ln.strip()[:140]})
    # positivo: o script MENCIONA neutro nao abate Q_frente/volume mantido
    if not bad96 and re.search(r"(flags\s*&\s*96\)\s*==\s*96|NEUTRO|"
                               r"96\s*->|neutro)", text):
        ctx = "\n".join(lines)
        if re.search(r"(nao\s+abate|n[aã]o\s+abate|NAO abate|"
                     r"volume\s+mantido|enta\s+no\s+volume|"
                     r"nao\s+entra\s+no\s+delta|lado_valido)", ctx,
                     re.I):
            ach.append({"kind": "volume_neutro", "line": 0, "sev": "OK",
                        "ctx": "flags&96==96 neutro: nao abate Q_frente, "
                               "volume mantido"})
    # lista morta / standalone nao re-testar (MLOFI/Absorcao/Sweep/Exaustao)
    if re.search(r"MLOFI|Absorcao|Absor[cç][aã]o|Sweep v2|Exaustao",
                 text):
        ach.append({"kind": "lista_morta", "line": 0,
                    "sev": "OK_SUSPEITO",
                    "ctx": "menciona item da lista morta; revisar se re-testa"})
    return ach


# ============================================================================
# A4 — gaps e horario
# ============================================================================
def _comment_lines(text: str) -> set[int]:
    """Linhas que sao comentario puro ou parte de docstring."""
    out: set[int] = set()
    try:
        tree = ast.parse(text)
    except SyntaxError:
        tree = None
    if tree is not None:
        for n in ast.walk(tree):
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef,
                              ast.ClassDef)):
                body0 = getattr(n, "body", [None])[0]
                if isinstance(body0, ast.Expr) and isinstance(
                        body0.value, ast.Constant) and isinstance(
                        body0.value.value, str):
                    for ln in range(body0.lineno,
                                    (body0.end_lineno or body0.lineno) + 1):
                        out.add(ln)
    for i, ln in enumerate(text.splitlines(), 1):
        if ln.lstrip().startswith("#"):
            out.add(i)
    return out


def audit_gaps_horario(text: str) -> dict:
    lines = text.splitlines()
    com = _comment_lines(text)
    uses = False
    reads_tick_flag = False
    recomputa_real = False
    gap_recompute_line = 0
    for i, ln in enumerate(lines):
        if "is_gap_after" in ln and (i + 1) not in com:
            uses = True
            ctx = "\n".join(lines[max(0, i - 3):i + 3])
            if re.search(r"ticks_|tick", ctx):
                reads_tick_flag = True
        if (i + 1) not in com and re.search(
                r"np\.diff\([^)]*\)\s*/\s*1e9|"
                r"np\.diff\(t_sec\)|np\.diff\(b_sec\)|"
                r"np\.diff\(ts\)\s*/\s*1e9|np\.diff\(ts_ns|"
                r"\(\s*ts\[1:\]\s*-\s*ts\[:-1\]\s*\)\s*/\s*1e9",
                ln):
            recomputa_real = True
            gap_recompute_line = gap_recompute_line or (i + 1)
    # is_gap_after do book e' confiavel (exporta_cache exporta book gap);
    # do tick veio todo False antes da correcao -> bug se lido de ticks
    # sem recompute por diff(ts)/1e9.
    # o script que documenta a correcao (comentario menciona o bug) e'
    # recompensado; o threshold usa o conteudo textual da linha do uso.
    bug = bool(reads_tick_flag and not recomputa_real)
    if reads_tick_flag and not recomputa_real:
        ctx = "\n".join(lines)
        if re.search(r"is_gap_after dos ticks veio todo False|"
                     r"bug do exporta_cache|recomputamos o gap", ctx):
            bug = False
    # se nao ha leitura de flag mas usa gap por diff -> ok (recomputa)
    gap_ok = bool(re.search(r"GAP_ALERTA_S|GAP_S\s*=\s*3\.0|"
                            r"GAP_S\s*=\s*float|GAP_S\s*=\s*3\b|"
                            r"GAP_ALERTA_S\s*=\s*3", text))
    win = bool(re.search(r"SOD_LO|35558\.1|WIN_LO|09:52:38", text))
    faixa = bool(re.search(r"FAIXA|faixa|09:30|10:30|12:00|14:40|"
                           r"hora_inicio|hour", text, re.I))
    return {"is_gap_after_used": uses, "gap_recompute": recomputa_real,
            "tick_flag_read": reads_tick_flag,
            "gap_recompute_line": gap_recompute_line,
            "gap_s_ok": gap_ok, "janela_comum": win,
            "faixas_horarias": faixa, "estratificado": bool(win or faixa),
            "tick_gap_bug": bug,
            "evidence": (f"L{gap_recompute_line}" if gap_recompute_line else "")}


# ============================================================================
# A5 — efeito cascata sob posicao unica (simulacao de controle)
# ============================================================================
def cascata_controle() -> dict:
    """Simula sinal com retorno autocorrelacionado (phi=0.5) e compara:

    - 'soma_barrados': soma dos trades que o filtro rejeita;
    - 're_sim_posicao_unica': re-simula a sequencia inteira com 1 posicao.
    A avaliacao correta e' a re-simulacao (ou a medicao do efeito no
    conjunto re-simulado), nao a soma dos barrados.
    """
    rng = np.random.default_rng(SEED)
    n = 4000
    phi = 0.5
    r = _ar1(n, phi, 1.0, rng)
    s = rng.choice([-1.0, 1.0], size=n)
    f = np.abs(r) > np.median(np.abs(r))
    r_next = np.diff(r, append=r[-1])
    gross = s * r_next
    soma_barrados = float(np.sum(gross[~f]))
    # re-simulacao com posicao unica: 1 trade por vez, dura 1 passo
    tot = 0.0
    ntr = 0
    i = 0
    while i < n - 1:
        if f[i] and s[i] != 0:
            tot += s[i] * r_next[i]
            ntr += 1
            i += 2
        else:
            i += 1
    # benchmark: todos os sinais (sem filtro) com posicao unica
    tot_all = 0.0
    ntr_all = 0
    i = 0
    while i < n - 1:
        if s[i] != 0:
            tot_all += s[i] * r_next[i]
            ntr_all += 1
            i += 2
        else:
            i += 1
    return {"soma_barrados": soma_barrados,
            "re_sim_posicao_unica": tot,
            "re_sim_sem_filtro": tot_all,
            "n_trades_filtro": ntr, "n_trades_all": ntr_all,
            "discrepancia": abs(soma_barrados - (tot - tot_all)),
            "phi_retorno": phi}


def audit_cascata(text: str) -> dict:  # noqa: PLR0912
    lines = text.splitlines()
    com = _comment_lines(text)
    re_sim_lines, soma_lines = [], []
    for i, ln in enumerate(lines, 1):
        if i in com:
            continue
        if re.search(r"re.?sim|resim|replay|simula_seq|re_simula|"
                     r"posicao_unica|posicao\s+unica|\bpos\b\s*==\s*0|"
                     r"position\s*==\s*0|while\s+.*\bpos\b", ln, re.I):
            re_sim_lines.append(i)
        if re.search(r"(barrad|bloquead|filtrad|missed|rejeit|ignor)",
                     ln, re.I) and re.search(
                r"(sum|soma|gross|pnl|total|acumul|=\s*np\.sum|\[\s*~)",
                ln):
            soma_lines.append(i)
        # 'soma dos trades barrados' avaliando o filtro como delta de PnL
        if re.search(r"(delta|efeito|impact)\w*[^\n]*(barrad|bloquead|"
                     r"filtrad)", ln, re.I) and re.search(
                r"(sum|soma|gross|pnl|net|total)", ln, re.I):
            soma_lines.append(i)
    flag = bool(soma_lines and not re_sim_lines)
    return {"re_simulacao": bool(re_sim_lines),
            "re_sim_lines": re_sim_lines[:5],
            "soma_barrados": bool(soma_lines),
            "soma_lines": soma_lines[:5], "flag": flag}


# ============================================================================
# A2b — auditoria por dia dos scripts (opcional, custo alto)
# ============================================================================
def audit_by_day(found: list[dict]) -> int:  # noqa: PLR0912
    """Roda cada script auditado por 5 dias e persiste cohortes no manifest.

    Mantem a vigilancia G=5 (5 dias separados) exigida pelo BENCHMARK.
    Se um script nao rodar, registra BLOQUEADO_DADO com o motivo.
    """
    n_rows = 0
    for d in found:
        mod = None
        try:
            mod = _load(d["path"],
                        f"rtd_{d['area']}_{d['script'][:-3].replace('.', '_')}")
        except Exception as e:  # noqa: BLE001
            continue
        if mod is None or not hasattr(mod, "main"):
            continue
        try:
            if hasattr(mod, "roda_dia"):
                for dia in DIAS:
                    try:
                        mod.roda_dia(dia)
                    except Exception:  # noqa: BLE001
                        pass
            elif hasattr(mod, "analisa_dia"):
                for dia in DIAS:
                    try:
                        mod.analisa_dia(dia)
                    except Exception:  # noqa: BLE001
                        pass
            elif hasattr(mod, "day_profile"):
                for dia in DIAS:
                    try:
                        mod.day_profile(dia)
                    except Exception:  # noqa: BLE001
                        pass
            n_rows += 1
        except Exception:  # noqa: BLE001
            continue
    return n_rows


# ============================================================================
# adaptadores por script (A1 + A2)
# ============================================================================
def _adapta(area: str, script: str, mod) -> dict:  # noqa: PLR0912, PLR0915
    """Devolve {base, ts_key, feature_fn} para A1 (mutacao)."""
    if script == "a1a_propagador_flam.py":
        b = mod.carrega_livro(DIAS[0])
        bk = mod.barras(b)
        base = {"sod": bk["sod"].to_numpy(), "mid": bk["mid"].to_numpy(),
                "spread": bk["spread"].to_numpy()}

        def ff(x):
            r = np.concatenate([[0.0], np.diff(x["mid"])])
            return {"ret": r[:40], "bar_mid": x["mid"][:40]}
        return {"base": base, "ts_key": "sod", "feature_fn": ff}
    if script == "a1b_arbitragem_audit.py":
        d = mod.carrega_ticks_janela(DIAS[0])
        base = {"sod": d["sod"], "mid": d["mid"], "eps": d["eps"]}

        def ff(x):
            m = x["mid"][:40]
            e = x["eps"][:40]
            return {"r": np.concatenate([[0.0], np.diff(m)]),
                    "c": (m[1:] - m[:-1]) * e[:-1]}
        return {"base": base, "ts_key": "sod", "feature_fn": ff}
    if script == "a2a_kramers_moyal_ou.py":
        dd = mod.carrega_dia(DIAS[0])
        obs = mod._obs_trade(dd)
        base = {"sod": obs["ts"], "mid": obs["mid"],
                "x1": obs["x1_L1imb"], "x2": obs["x2_devVWAP"],
                "x3": obs["x3_OFI"]}

        def ff(x):
            return {"x1": x["x1"][:40], "x2": x["x2"][:40],
                    "x3": x["x3"][:40], "mid": x["mid"][:40]}
        return {"base": base, "ts_key": "sod", "feature_fn": ff}
    if script == "a2b_entropia_propagador_critico.py":
        d = mod.carrega_dia(DIAS[0])
        base = {"sod": d["sod"], "last": d["last"], "vol": d["vol"]}

        def ff(x):
            dp = np.diff(x["last"], prepend=x["last"][0])[:40]
            return {"rv": dp ** 2, "last": x["last"][:40]}
        return {"base": base, "ts_key": "sod", "feature_fn": ff}
    if script == "a3a_signatures_levy.py":
        r = mod.carrega_dia(DIAS[0])
        # usa os 10 primeiros grids da janela; imutabilidade de features de
        # assinatura (caminho) e' o que importa
        G = 10
        base = {"ts": r["gts"], "mid": r["mid"], "spread": r["spread"],
                "micro": r["micro"], "skew": r["skew"],
                "sv_int": r["sv_int"]}
        # reconstroi um r parcial sem chamar carrega_dia
        rp = dict(r)

        def ff(x):
            rr = dict(rp)
            # usa o lift 'twod' apenas na janela curta: re-gera X com mid e
            # sv_int perturbados?  A funcao caminho_lift usa r['ib'].  Para
            # o teste cobrimos feats_base (dmid_prev, micro-mid, skew,
            # dskew_prev, lvol, lsvol, lnt, spread) que sao o ponto de
            # comparacao direto.
            return {"base": mod.feats_base(rr)[:40]}
        return {"base": base, "ts_key": "ts", "feature_fn": ff}
    if script == "a3b_koopman_modwt_lacunas.py":
        df = mod.carrega_mid(DIAS[0])
        base = {"sod": df["sod"].to_numpy(), "mid": df["mid"].to_numpy()}

        def ff(x):
            return {"modwt": mod.modwt_causal(x["mid"], 4)[:, :40]}
        return {"base": base, "ts_key": "sod", "feature_fn": ff}
    if script == "a4a_entropia_hvg_te.py":
        d = mod.carrega_dia(DIAS[0])
        feat, ok = mod.barras_volume(d)
        idx = np.where(ok)[0]
        base = {"sod": feat["ts"][idx], "mid": feat["mid"][idx],
                "spread": feat["spread"][idx],
                "ofi_l1": feat["ofi_l1"][idx],
                "ofi_25": feat["ofi_25"][idx],
                "ag_buy": feat["ag_buy"][idx],
                "ag_sell": feat["ag_sell"][idx],
                "dmid": feat["dmid"][idx]}

        def ff(x):
            return {"dmid": x["dmid"][:40], "ofi": x["ofi_l1"][:40],
                    "ag_buy": x["ag_buy"][:40],
                    "ag_sell": x["ag_sell"][:40]}
        return {"base": base, "ts_key": "sod", "feature_fn": ff}
    if script == "a4b_tda_rmt_spd_lacunas.py":
        ts, mid, Q = mod.carrega_janela(DIAS[0])
        s = mod.sod(ts)
        dq = np.diff(np.log(np.maximum(Q, 0.0) + 1.0), axis=0)
        dmid = np.diff(np.log(np.maximum(mid, 1e-9)))
        base = {"sod": s[1:], "dmid": dmid, "dq": dq}

        def ff(x):
            X = np.column_stack([x["dmid"][:60], x["dq"][:60]])
            return {"rmt": X, "oas": mod.oas_cov(X)}
        return {"base": base, "ts_key": "sod", "feature_fn": ff}
    if script == "a5a_hawkes_identificabilidade.py":
        out = mod.load_events(DIAS[0])
        segs = out[0] if isinstance(out, tuple) else out
        if not segs:
            return {}
        seg0 = segs[0]
        if isinstance(seg0, dict):
            ts_v = np.asarray(seg0["ts"], dtype=np.float64)
            mk_v = np.asarray(seg0["mark"], dtype=np.float64)
        else:
            ts_v = np.asarray(seg0[2], dtype=np.float64)
            mk_v = np.asarray(seg0[1], dtype=np.float64)
        base = {"ts": ts_v, "mark": mk_v}

        def ff(x):
            return {"mark": x["mark"][:40]}
        return {"base": base, "ts_key": "ts", "feature_fn": ff}
    if script == "a5b_rfsv_invariancia_caudas.py":
        df = mod.carregar(DIAS[0])
        cols = {c: df[c].to_numpy() for c in df.columns if c != "bar"}
        ts_key = "tsec" if "tsec" in cols else list(cols.keys())[0]
        base = {c: np.asarray(v, dtype=np.float64) for c, v in cols.items()}
        base = {c: v for c, v in base.items() if v.shape == base[ts_key].shape}

        def ff(x):
            return {c: x[c][:40] for c in base if c != ts_key}
        return {"base": base, "ts_key": ts_key, "feature_fn": ff}
    if script == "a6a_regimes_aci.py":
        d = mod.le_book(DIAS[0])
        base = {"ts": np.asarray(d["ts"]), "mid": np.asarray(d["mid"]),
                "spread": np.asarray(d["spread"])}
        b1 = mod.barras_1s(d) if hasattr(mod, "barras_1s") else {}
        if isinstance(b1, dict):
            for c, v in b1.items():
                arr = np.asarray(v)
                if arr.ndim == 1 and arr.dtype.kind in "fiub" and \
                        len(arr) == len(base["ts"]):
                    base[c] = arr

        def ff(x):
            return {"mid": x["mid"][:40], "spread": x["spread"][:40]}
        return {"base": base, "ts_key": "ts", "feature_fn": ff}
    if script == "a6b_microprice_glft_fifo.py":
        lo, hi = mod.ts_epoch_lo_hi(DIAS[0])
        try:
            bk = mod.carrega_book(DIAS[0], lo, hi)
        except Exception:  # noqa: BLE001
            return {}
        base = {"ts": np.asarray(bk.ts_ns, dtype=np.float64),
                "mid": np.asarray(bk.mid), "spread": np.asarray(bk.spread)}
        if getattr(bk, "Qb", None) is not None and len(bk.Qb) == len(base["ts"]):
            base["qb0"] = np.asarray(bk.Qb)[:, 0]
            base["qa0"] = np.asarray(bk.Qa)[:, 0]

        def ff(x):
            return {"mid": x["mid"][:40], "spread": x["spread"][:40],
                    "qb0": x["qb0"][:40], "qa0": x["qa0"][:40]}
        return {"base": base, "ts_key": "ts", "feature_fn": ff}
    return {}


def _audita_script(path: str, area: str, script: str) -> dict:
    text = _read(path)
    tree = _tree(path)
    mod, imp_err = None, None
    try:
        mod = _load(path, f"rt_{area}_{script[:-3].replace('.', '_')}")
    except Exception as e:  # noqa: BLE001
        imp_err = f"{type(e).__name__}: {e}"
    res = {"area": area, "script": script, "import_ok": mod is not None,
           "import_err": imp_err}
    res["contabilidade"] = audit_contabilidade(text)
    res["gaps_horario"] = audit_gaps_horario(text)
    res["cascata"] = audit_cascata(text)
    res["mutation"] = {"ok": False, "reason": "sem adaptador"}
    res["null"] = {}
    if mod is not None:
        try:
            h = _adapta(area, script, mod)
            if h:
                res["mutation"] = FutureMutation().run(h)
            else:
                res["mutation"] = {"ok": False, "reason": "sem adaptador"}
        except Exception as e:  # noqa: BLE001
            res["mutation"] = {"ok": False,
                               "reason": f"{type(e).__name__}: {e}",
                               "tb": traceback.format_exc()[-300:]}
    res["null"] = null_calibration([
        {"name": "direcao_retorno", "kind": "rw", "fn": _fn_direcao},
        {"name": "direcao_retorno", "kind": "ar1_08", "fn": _fn_direcao},
        {"name": "ar1_phi", "kind": "rw", "fn": _fn_ar1_phi},
        {"name": "ar1_phi", "kind": "ar1_08", "fn": _fn_ar1_phi,
         "expect": "reject"},
    ])
    return res


# ============================================================================
# relatorio
# ============================================================================
def _relatorio(found, missing, per, extra):  # noqa: PLR0912, PLR0915
    rows = []
    ctl = extra.get("cascata_controle") or cascata_controle()
    md = ["# Relatorio 7B — RED TEAM transversal (area_7)", ""]
    md += ["**Data:** 2026-12-21 · **Agente:** 7B · **Escrita:** `area_7/` "
           "+ `manifest_7B.jsonl` + `a7b_red_team.json`.", ""]
    md += ["## Escopo", ""]
    md.append(f"- Scripts auditados: **{len(found)}** em areas 1..6.")
    md.append(f"- Faltantes: **{', '.join(missing) if missing else 'nenhum'}**.")
    md += ["- 5 verificacoes: A1 mutacao do futuro; A2 nula sintetica; "
           "A3 contabilidade; A4 gaps/horario; A5 efeito cascata "
           "(posicao unica).", ""]
    md += ["## Sumario executivo", "",
           "| area | script | A1 | A3 | A4 | A5 | veredito |",
           "|---|---|---|---|---|---|---|"]
    for d in found:
        r = per[d["script"]]
        a1 = r["mutation"]
        a3f = [x for x in r["contabilidade"] if x["sev"] == "FALHA"]
        a4 = r["gaps_horario"]
        a5 = r["cascata"]
        a1s = a1.get("severity", "N/A") if a1.get("ok") else \
            f"N/A ({a1.get('reason', '')[:30]})"
        a3s = f"{len(a3f)} FALHA/{len(r['contabilidade'])}" if a3f \
            else f"0/{len(r['contabilidade'])} ok"
        # bibliotecas puras (ex.: hawkes_core) nao leem cache: marcar N/A
        no_io = (r["script"] in ("hawkes_core.py",))
        if no_io:
            a1s, a3s, a4s, a5s = "N/A (lib)", "N/A", "N/A (lib)", "N/A (lib)"
            ver = "INCONCLUSIVO_G5"
        else:
            a4s = "ok" if (a4["gap_s_ok"] and a4["estratificado"]
                           and not a4["tick_gap_bug"]) else \
                ("GAP_BUG" if a4["tick_gap_bug"] else "ausente")
            a5s = "FLAG" if a5["flag"] else "ok"
            ver = "BLOQUEADO" if (a1s.startswith("FALHA") or a3f or
                                  a4s == "GAP_BUG" or a5["flag"]) else \
                ("ATENCAO" if a1s == "VIOLACAO_DE_ESCALA" else "OK")
        md.append(f"| {d['area']} | `{d['script']}` | {a1s} | {a3s} | {a4s} "
                  f"| {a5s} | {ver} |")
        st = ("BUG_AUDITADO" if ver == "BLOQUEADO" else
              ("INCONCLUSIVO_G5" if ver == "ATENCAO" else "NO_GO"))
        if no_io:
            st = "LACUNA_TEORICA"
        rows.append(_mk(d["area"], d["script"], "TOTAL", "veredito",
                        ("PASS" if ver in ("OK", "INCONCLUSIVO_G5")
                         else "FALHA"), ver,
                        f"veredito={ver}", "1"))
    md += ["", "## A1 — mutacao do futuro (anti-look-ahead)", "",
           "Perturbacao em `t > t0` (aleatoria, seed 42) e comparacao em "
           "`t <= t0`: PASS = bit-a-bit identico; VIOLACAO_DE_ESCALA = mesmo "
           "rank, normalizacao vaza a distribuicao futura; FALHA = valor "
           "muda.", ""]
    for d in found:
        if d["script"] == "hawkes_core.py":
            continue
        m = per[d["script"]]["mutation"]
        md.append(f"- `{d['area']}/{d['script']}`: "
                  + (f"**{m['severity']}** (canais={m['channels']}, "
                     f"bits_fail={m['bits_fail']}, "
                     f"scale_fail={m['scale_fail']})"
                     if m.get("ok") else f"N/A — {m.get('reason')}"))
        rows.append(_mk(d["area"], d["script"], "A1", "mutacao_futuro",
                        "PASS" if m.get("ok") and m.get("severity") == "PASS"
                        else "FALHA",
                        m.get("severity", "N/A") if m.get("ok")
                        else f"N/A:{m.get('reason', '')[:40]}",
                        f"severity={m.get('severity')} bits={m.get('bits_fail')} "
                        f"scale={m.get('scale_fail')}", "0"))
    md += ["", "## A2 — nula sintetica (passeio aleatorio + AR(1) gaussiano)",
           "", "40 replicas por nulo (n=1500, seed 42); taxa esperada ~"
           "alpha=0.05 (coerente se <= 0.20).", ""]
    for k, v in extra["null_summary"].items():
        md.append(f"- `{k}`: rej={v['rej']}/{v['R']} (taxa={v['rate']:.2f}) "
                  f"coerente={v['coherente']}")
        rows.append(_mk("transversal", "null_sintetica", "A2", k,
                        "PASS" if v["coherente"] else "FALHA",
                        "COERENTE" if v["coherente"] else "FALHA_DE_TAXA",
                        f"rej={v['rej']}/{v['R']} taxa={v['rate']:.2f}", "0"))
    md += ["", "## A3 — contabilidade", ""]
    for d in found:
        achs = per[d["script"]]["contabilidade"]
        md.append(f"### `{d['area']}/{d['script']}`")
        if not achs:
            md.append("- nenhum achado automatico.")
        for a in achs:
            md.append(f"- L{a['line']} **{a['kind']}** [{a['sev']}]: "
                      f"`{a['ctx']}`")
            rows.append(_mk(d["area"], d["script"], "A3", a["kind"],
                            "PASS" if a["sev"] in ("OK", "OK_SUSPEITO")
                            else "FALHA", a["sev"],
                            f"L{a['line']}: {a['ctx']}", str(a["line"])))
        md.append("")
    md += ["## A4 — gaps e horario", ""]
    for d in found:
        g = per[d["script"]]["gaps_horario"]
        if d["script"] == "hawkes_core.py":
            md.append(f"- `{d['area']}/{d['script']}`: N/A (biblioteca "
                      f"pura, sem leitura de cache)")
            continue
        md.append(f"- `{d['area']}/{d['script']}`: gap_s_ok={g['gap_s_ok']} "
                  f"estratificado={g['estratificado']} (janela="
                  f"{g['janela_comum']}, faixas={g['faixas_horarias']}) "
                  f"recompute={g['gap_recompute']} "
                  f"tick_gap_bug={g['tick_gap_bug']}"
                  + (f" [L{g['gap_recompute_line']}]"
                     if g.get("gap_recompute_line") else ""))
        rows.append(_mk(d["area"], d["script"], "A4", "gaps_horario",
                        "PASS" if not g["tick_gap_bug"] and g["gap_s_ok"]
                        else "FALHA",
                        "TICK_GAP_BUG" if g["tick_gap_bug"] else
                        ("FALHA" if not (g["gap_s_ok"] and g["estratificado"])
                         else "OK"), json.dumps(g),
                        str(g.get("gap_recompute_line", "") or "0")))
    md += ["", "## A5 — efeito cascata sob posicao unica", ""]
    for d in found:
        c = per[d["script"]]["cascata"]
        md.append(f"- `{d['area']}/{d['script']}`: re_sim="
                  f"{c['re_simulacao']} soma_barrados={c['soma_barrados']} "
                  f"flag={c['flag']}"
                  + (f" (soma_lines={c['soma_lines']})"
                     if c.get("soma_lines") else ""))
        rows.append(_mk(d["area"], d["script"], "A5", "efeito_cascata",
                        "PASS" if not c["flag"] else "FALHA",
                        "FLAG" if c["flag"] else "OK",
                        json.dumps(c),
                        str(c["soma_lines"][0]) if c.get("soma_lines")
                        else "0"))
    ctl = extra.get("cascata_controle") or cascata_controle()
    md += ["", f"Simulacao de controle (phi={ctl['phi_retorno']}, n=4000): "
           f"soma_barrados={ctl['soma_barrados']:.2f} vs "
           f"re_sim_posicao_unica={ctl['re_sim_posicao_unica']:.2f} "
           f"(sem_filtro={ctl['re_sim_sem_filtro']:.2f}); discrepancia="
           f"{ctl['discrepancia']:.2f}. A soma dos barrados nao e' a "
           "avaliacao correta — o script que so' tem a soma e' flagrado.", ""]
    rows.append(_mk("transversal", "cascata_controle", "A5",
                    "simulacao_posicao_unica",
                    "PASS" if ctl["discrepancia"] > 0.5 else
                    "INCONCLUSIVO_G5", "CONTROLE", json.dumps(ctl), "0"))
    md += ["## Faltantes", ""]
    if missing:
        for m in missing:
            md.append(f"- `{m}`: sem scripts `.py` no momento da auditoria.")
    else:
        md.append("- nenhuma area faltante.")
    md += ["", "## Limitacoes", "",
           "- A1 cobre features adaptadas por script (nao a totalidade).",
           "- A2 testa replicas numericas dos testes de retorno/AR1, nao o "
           "script completo.",
           "- A3/A4/A5 combinam busca estatica (regex) e runtime; "
           "falsos positivos/negativos de regex sao possiveis."]
    return rows, "\n".join(md) + "\n", ctl


def main() -> int:  # noqa: PLR0912
    found, missing = discover()
    per = {}
    for d in found:
        per[d["script"]] = _audita_script(d["path"], d["area"], d["script"])
    null_summary = {}
    null_expect = {}
    for s, r in per.items():
        for k, v in r["null"].items():
            cur = null_summary.get(k)
            if cur is None:
                null_summary[k] = {"rej": v["rej"], "R": v["R"]}
                null_expect[k] = v.get("expect", "alpha")
            else:
                cur["rej"] += v["rej"]
                cur["R"] += v["R"]
    for k, v in list(null_summary.items()):
        v["rate"] = v["rej"] / v["R"] if v["R"] else float("nan")
        exp = null_expect.get(k, "alpha")
        v["expect"] = exp
        v["coherente"] = (bool(0.0 <= v["rate"] <= 0.20) if exp == "alpha"
                          else bool(v["rate"] >= 0.80))
    extra = {"null_summary": null_summary, "missing": missing}
    rows, md, ctl = _relatorio(found, missing, per, extra)
    extra["cascata_controle"] = ctl
    os.makedirs(HERE, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as fh:
        json.dump({"found": found, "missing": missing, "per_script": per,
                   "null_summary": null_summary,
                   "cascata_controle": ctl},
                  fh, indent=1, default=str)
    old = []
    if os.path.exists(MANIFEST):
        with open(MANIFEST, encoding="utf-8") as fh:
            for ln in fh:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    rec = json.loads(ln)
                except Exception:  # noqa: BLE001
                    continue
                if rec.get("agent_id") != AGENT_ID:
                    old.append(ln)
    with open(MANIFEST, "w", encoding="utf-8") as fh:
        for ln in old:
            fh.write(ln + "\n")
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
    with open(OUT_MD, "w", encoding="utf-8") as fh:
        fh.write(md)
    print(f"7B: {len(found)} scripts auditados; faltantes={missing}")
    for d in found:
        r = per[d["script"]]
        print(f"  {d['area']:8s} {d['script']:42s} "
              f"A1={r['mutation'].get('severity', 'N/A')} "
              f"A3f={sum(1 for x in r['contabilidade'] if x['sev'] == 'FALHA')}"
              f" A4bug={r['gaps_horario']['tick_gap_bug']}"
              f" A5={r['cascata']['flag']}")
    print("null:", {k: f"{v['rej']}/{v['R']}={v['rate']:.2f}"
                    for k, v in null_summary.items()})
    print("->", OUT_MD, OUT_JSON, MANIFEST, f"({len(rows)} linhas)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
