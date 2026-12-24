from __future__ import annotations

import datetime as dt
import os

from winbookcore.dominio import calendario_sessao as C

VAR_ABERTA = "WBL_FILTRO_SESSAO"

def _aberto_por_ambiente() -> bool:
    return os.getenv(VAR_ABERTA, "").strip().lower() in ("aberto", "open", "1")

class FiltroDeSessao:

    def __init__(self, abre: dt.time | None = None,
                 fecha: dt.time | None = None,
                 *, sempre_aceita: bool = False) -> None:
        self.abre = abre
        self.fecha = fecha
        self.sempre_aceita = sempre_aceita or _aberto_por_ambiente()
        self.descartados_por_estado: dict[str, int] = {}
        self.aceitos = 0
        self.ultimo_motivo: str = ""

    def aceita(self, quando: dt.datetime) -> bool:
        if self.sempre_aceita:
            self.aceitos += 1
            self.ultimo_motivo = "filtro aberto (teste)"
            return True
        ok, motivo = C.deve_gravar(quando, abre_ponte=self.abre,
                                   fecha_ponte=self.fecha)
        self.ultimo_motivo = motivo
        if ok:
            self.aceitos += 1
            return True
        chave = motivo.split("(")[-1].split(")")[0] if "(" in motivo else "outro"
        self.descartados_por_estado[chave] = (
            self.descartados_por_estado.get(chave, 0) + 1)
        return False

    def resumo(self) -> dict:
        return {
            "aceitos": self.aceitos,
            "descartados": sum(self.descartados_por_estado.values()),
            "por_estado": dict(self.descartados_por_estado),
            "ultimo_motivo": self.ultimo_motivo,
        }

__all__ = ["FiltroDeSessao"]
