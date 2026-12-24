from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

@dataclass(frozen=True)
class Realizado:

    total: float
    n_deals: int
    inicio: float
    fim: float
    dia_confiavel: bool
    motivo: str = ""

    def como_dict(self) -> dict:
        return {"total": self.total, "n_deals": self.n_deals,
                "inicio": self.inicio, "fim": self.fim,
                "dia_confiavel": self.dia_confiavel, "motivo": self.motivo}

_ENTRY_SAIDA = (1, 2)

def janela_do_dia(agora_epoch: float,
                  fuso_servidor: dt.tzinfo | None = None) -> tuple[float, float, bool]:
    agora = dt.datetime.fromtimestamp(agora_epoch,
                                      tz=fuso_servidor) if fuso_servidor \
        else dt.datetime.fromtimestamp(agora_epoch)
    inicio = agora.replace(hour=0, minute=0, second=0, microsecond=0)
    return (inicio.timestamp(), agora_epoch + 1.0, fuso_servidor is not None)

def soma_realizado(deals, simbolo: str, magic: int,
                   agora_epoch: float,
                   fuso_servidor: dt.tzinfo | None = None) -> Realizado:
    inicio, fim, confiavel = janela_do_dia(agora_epoch, fuso_servidor)
    total = 0.0
    n = 0
    ignorados = 0

    for d in deals or []:
        if not isinstance(d, dict):
            ignorados += 1
            continue
        if str(d.get("symbol") or "") != simbolo:
            continue
        try:
            if int(d.get("magic") or 0) != int(magic):
                continue
            entry = int(d.get("entry", -1))
            bruto_t = d.get("time")
            if bruto_t in (None, ""):
                ignorados += 1
                continue
            t = float(bruto_t)
        except (TypeError, ValueError):
            ignorados += 1
            continue
        if entry not in _ENTRY_SAIDA:
            continue
        if not (inicio <= t < fim):
            continue
        try:
            total += float(d.get("profit") or 0.0)
        except (TypeError, ValueError):
            ignorados += 1
            continue
        n += 1

    motivo = ""
    if not confiavel:
        motivo = ("janela do dia montada no fuso LOCAL; o servidor pode usar "
                  "outro e alguns deals podem ficar de fora")
    if ignorados:
        motivo = (motivo + " | " if motivo else "") + \
            f"{ignorados} deal(s) ignorado(s) por dado incompleto"

    return Realizado(total=round(total, 2), n_deals=n, inicio=inicio,
                     fim=fim, dia_confiavel=confiavel, motivo=motivo)

def perdas_consecutivas(deals, simbolo: str, magic: int,
                        agora_epoch: float,
                        fuso_servidor: dt.tzinfo | None = None) -> int:
    inicio, fim, _ = janela_do_dia(agora_epoch, fuso_servidor)

    saidas = []
    for d in deals or []:
        if not isinstance(d, dict):
            continue
        if str(d.get("symbol") or "") != simbolo:
            continue
        try:
            if int(d.get("magic") or 0) != int(magic):
                continue
            entry = int(d.get("entry", -1))
            bruto_t = d.get("time")
            if bruto_t in (None, ""):
                continue
            t = float(bruto_t)
            profit = float(d.get("profit") or 0.0)
        except (TypeError, ValueError):
            continue
        if entry not in _ENTRY_SAIDA:
            continue
        if not (inicio <= t < fim):
            continue
        saidas.append((t, profit))

    saidas.sort(key=lambda x: x[0])

    seq = 0
    for _t, profit in saidas:
        if profit > 0:
            seq = 0
        else:
            seq += 1
    return seq
