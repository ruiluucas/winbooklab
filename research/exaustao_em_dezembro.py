from __future__ import annotations

import datetime
import os
import statistics
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import motor_v2_microestrutura as M  # noqa: E402

DIA = "2026-12-08"
CUSTO = None

def _carrega():
    cur = M.conecta().cursor()
    ticks = M.carrega_ticks(cur, DIA)
    book = M.carrega_book(cur, DIA)
    if book.empty or book["lado"].nunique() < 2:
        raise SystemExit(
            "book sem os DOIS lados — é o bug do mapeamento (ASK 10..19). "
            "Corrija `carrega_book` antes de medir; medir aqui daria "
            "'0 eventos' por falta de dado, não por falta de sinal.")
    return ticks, book

def _roda(s, eventos) -> list[dict]:
    trades: list[dict] = []
    ocupado_ate = None
    idx = s.index
    mids = s["mid"]

    for ev in eventos:
        t0 = ev["ts"]
        if ocupado_ate is not None and t0 <= ocupado_ate:
            continue
        direcao = ev["lado"]
        p0 = ev["mid"]
        fim = t0 + datetime.timedelta(seconds=M.HORIZONTE_S)
        i0 = idx.searchsorted(t0)
        i1 = idx.searchsorted(fim, side="right")
        if i1 <= i0:
            continue
        jan = mids.iloc[i0:i1].to_numpy()
        mov = (jan - p0) * direcao

        ia = next((k for k, v in enumerate(mov) if v >= M.ALVO_PTS), None)
        is_ = next((k for k, v in enumerate(mov) if v <= -M.STOP_TECNICO), None)
        if ia is not None and (is_ is None or ia < is_):
            bruto, motivo, k = float(M.ALVO_PTS), "alvo", ia
        elif is_ is not None:
            bruto, motivo, k = float(-M.STOP_TECNICO), "stop", is_
        else:
            bruto, motivo, k = float(mov[-1]), "horizonte", len(mov) - 1

        trades.append({
            "ts": t0, "lado": direcao, "entrada": p0, "bruto": bruto,
            "motivo": motivo,
            "mfe": float(mov[:k + 1].max()) if k >= 0 else 0.0,
            "mae": float(mov[:k + 1].min()) if k >= 0 else 0.0,
            "dur": float((idx[i0 + k] - t0).total_seconds()),
        })
        ocupado_ate = idx[min(i0 + k, len(idx) - 1)]
    return trades

def _razao(s, ev) -> float | None:
    r = s.iloc[ev["i"]]
    c, v = float(r["agr_2s_c"]), float(r["agr_2s_v"])
    if min(c, v) <= 0:
        return None
    return max(c, v) / min(c, v)

def _resumo(nome: str, tr: list[dict]) -> None:
    if not tr:
        print(f"  {nome:22s}  n=  0")
        return
    p = [t["bruto"] - CUSTO for t in tr]
    ac = sum(1 for x in p if x > 0)
    mfe = [t["mfe"] for t in tr]
    mae = [t["mae"] for t in tr]
    print(f"  {nome:22s}  n={len(tr):3d}  bruto={sum(t['bruto'] for t in tr):+8.1f}"
          f"  liq={sum(p):+8.1f}  acerto={100*ac/len(p):5.1f}%"
          f"  mfe_med={statistics.median(mfe):+6.1f}  mae_med={statistics.median(mae):+6.1f}")

def principal() -> int:
    global CUSTO
    from winbookcore.dominio.parametros import CUSTO_SEM_SPREAD
    CUSTO = float(CUSTO_SEM_SPREAD)

    print(f"carregando {DIA}…", flush=True)
    ticks, book = _carrega()
    print(f"  ticks {len(ticks):,} | book {len(book):,} "
          f"(lados: {sorted(book['lado'].unique())})", flush=True)

    pb = M.pivot_book(book)
    print(f"  snapshots utilizáveis: {len(pb):,}", flush=True)

    s = M.monta_sensores(ticks, pb)
    print(f"  sensores: {len(s):,} linhas", flush=True)

    ev = M.gatilho_exaustao(s)
    print(f"  eventos do gatilho: {len(ev)}", flush=True)
    if not ev:
        print("\nZERO eventos com o book COMPLETO. É sinal ausente, não bug de "
              "mapeamento (os dois lados estão aqui).")
        return 0

    tr = _roda(s, ev)
    print()
    print("=" * 78)
    print(f"EXAUSTÃO v2 EM {DIA} — mecânica congelada")
    print(f"geometria -{M.STOP_TECNICO:.0f}/+{M.ALVO_PTS:.0f} · horizonte "
          f"{M.HORIZONTE_S}s · custo {CUSTO:.2f} · uma posição por vez")
    print("=" * 78)
    print(f"  eventos            : {len(ev)}")
    print(f"  trades (1 por vez) : {len(tr)}")
    if not tr:
        return 0
    p = [t["bruto"] - CUSTO for t in tr]
    ac = sum(1 for x in p if x > 0)
    print(f"  bruto              : {sum(t['bruto'] for t in tr):+.1f} pts "
          f"({sum(t['bruto'] for t in tr)/len(tr):+.2f}/op)")
    print(f"  líquido            : {sum(p):+.1f} pts ({sum(p)/len(tr):+.2f}/op)")
    print(f"  acerto             : {100*ac/len(tr):.1f}%  ({ac}/{len(tr)})")
    print(f"  mfe mediano        : {statistics.median(t['mfe'] for t in tr):+.1f} pts")
    print(f"  mae mediano        : {statistics.median(t['mae'] for t in tr):+.1f} pts")
    print(f"  duração mediana    : {statistics.median(t['dur'] for t in tr):.0f} s")
    motivos: dict[str, int] = {}
    for t in tr:
        motivos[t["motivo"]] = motivos.get(t["motivo"], 0) + 1
    print(f"  motivos            : {motivos}")

    print("\n  QUEBRA POR REGIME")
    _resumo("todos", tr)
    favor, contra = [], []
    for t, e in zip(tr, [e for e in ev][:len(tr)]):
        r = s.iloc[e["i"]]
        drift = float(r["mid"]) - float(r["delta_microprice"] or 0)
        (favor if (t["lado"] > 0) == (drift >= 0) else contra).append(t)
    _resumo("a favor", favor)
    _resumo("contra", contra)

    print("\n  QUEBRA POR RAZÃO DE LIQUIDEZ (agressão dominante / oposta, 2 s)")
    alto, baixo = [], []
    for t, e in zip(tr, ev[:len(tr)]):
        rz = _razao(s, e)
        if rz is None:
            continue
        (alto if rz > 1.5 else baixo).append(t)
    _resumo("razão > 1,5", alto)
    _resumo("razão <= 1,5", baixo)

    print()
    print("LEMBRETE: um dia não sustenta conclusão. Isto preenche a célula de")
    print("dezembro para COMPARAR com novembro, não para aprovar nada.")
    return 0

if __name__ == "__main__":
    raise SystemExit(principal())
