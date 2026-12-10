from __future__ import annotations

from ..dominio.lado import Lado
from ..dominio.mercado import Snapshot
from ..portas.saidas import Relogio

def _ladder_para_contrato(snap: Snapshot | None) -> list[list]:
    if snap is None:
        return []
    return [[int(lado), preco, vol] for lado, preco, vol in snap.por_lado()]

def montar_estado(snap: Snapshot | None, estado_a9: dict, agressao: tuple[int, int],  # noqa: PLR0913
                  stats_coleta: dict, stats_arquivo: dict,
                  ciclo_ms: float = 0.0, ciclos: int = 0,
                  risco: dict | None = None,
                  ciclo_p50: float | None = None,
                  ciclo_p95: float | None = None,
                  ciclo_p99: float | None = None,
                  watchdog: dict | None = None,
                  relogio: Relogio | None = None,
                  volume_agressao: tuple[float, float] | None = None,
                  microestrutura: dict | None = None,
                  vol_por_segundo: list | None = None) -> dict:
    import time
    agora = (relogio or time.time)()

    ts = snap.ts.timestamp() if snap is not None else agora
    mid = snap.mid if snap is not None else None
    bid = snap.bid if snap is not None else None
    ask = snap.ask if snap is not None else None
    spread = (ask - bid) if (bid is not None and ask is not None) else None

    return {
        "ts": ts,
        "mid": mid,
        "bid": bid,
        "ask": ask,
        "spread": spread,
        "ladder": _ladder_para_contrato(snap),
        "zonas": estado_a9["zonas"],
        "pernadas": estado_a9["pernadas"],
        "pernada_mediana": estado_a9.get("pernada_mediana"),
        "alvo": estado_a9["alvo"],
        "stop": estado_a9["stop"],
        "posicao": estado_a9["posicao"],
        "trades": estado_a9["trades"],
        "stats": estado_a9["stats"],
        "sigma": estado_a9["sigma"],
        "ponte": estado_a9.get("ponte") == "ligada",
        "ponte_estado": estado_a9.get("ponte", "ligada"),
        "ativo": estado_a9["ativo"],
        "modo": estado_a9["modo"],
        "ponte_erro": estado_a9.get("ponte_erro"),
        "agressao": list(agressao),
        "volAgressivo": {"compra": round(volume_agressao[0], 1) if volume_agressao else 0.0,
                         "venda": round(volume_agressao[1], 1) if volume_agressao else 0.0},
        "volPorSegundo": [[int(s), int(round(c * 10)), int(round(v * 10))]
                          for s, c, v in (vol_por_segundo or [])],
        "coleta": stats_coleta,
        "arquivo": stats_arquivo,
        "motor": {"ciclo_ms": round(ciclo_ms, 2), "ciclos": ciclos,
                  "ciclo_p50": ciclo_p50, "ciclo_p95": ciclo_p95,
                  "ciclo_p99": ciclo_p99,
                  "watchdog": watchdog},
        "microestrutura": microestrutura,
        "erro": estado_a9.get("erro"),
        "risco": risco,
        "sem_dado_s": (round(max(0.0, agora - ts), 1) if mid is not None else None),
    }

__all__ = ["montar_estado", "Lado"]
