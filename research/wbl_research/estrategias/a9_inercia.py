from __future__ import annotations

from collections import deque

from ..dominio_compat import parametros
from ..runner import Intencao
from .a9 import EstrategiaA9

class MediaRolante:

    def __init__(self, n: int):
        if n < 2:
            raise ValueError("janela da média precisa de pelo menos 2 snapshots")
        self.n = n
        self._janela: deque[float] = deque(maxlen=n)
        self._soma = 0.0

    def empurra(self, x: float) -> float:
        if len(self._janela) == self.n:
            self._soma -= self._janela[0]
        self._janela.append(x)
        self._soma += x
        return self._soma / len(self._janela)

    @property
    def cheia(self) -> bool:
        return len(self._janela) >= 2

    def valor(self) -> float | None:
        return self._soma / len(self._janela) if self._janela else None

class EstrategiaA9Inercia(EstrategiaA9):

    def __init__(self, simbolo: str = "WINZ26", *, janela: int = 30,
                 limiar_pts_snap: float = 0.5,
                 sair_por_inercia: bool = True,
                 saida_pts_snap: float = 0.5,
                 rapido: bool = True):
        super().__init__(simbolo, rapido=rapido)
        self.nome = f"a9+inercia(j{janela},k{limiar_pts_snap},sai={sair_por_inercia})"
        self._janela = int(janela)
        self._media = MediaRolante(self._janela)
        self._anterior: float | None = None
        self.limiar = float(limiar_pts_snap)
        self.sair = bool(sair_por_inercia)
        self.saida_limiar = float(saida_pts_snap)
        self.vetos = 0
        self.saidas_por_inercia = 0
        self.log_vetos: list[dict] = []
        self.log_entradas: list[dict] = []

    def ao_abrir(self, sessao_id: str) -> None:
        super().ao_abrir(sessao_id)
        self._media = MediaRolante(self._janela)
        self._anterior = None
        self.log_vetos.clear()
        self.log_entradas.clear()

    def ao_livro(self, ev):
        media = self._media.empurra(ev.mid)
        inclinacao = None
        if self._anterior is not None and self._media.cheia:
            inclinacao = media - self._anterior
        self._anterior = media

        self._sessao.empurra(ev.mid, ts=ev.ts.timestamp())
        evento = self._sessao.passo()
        self.stop_em_pontos = self._sessao.stop
        intencao = self._traduz(evento)
        if intencao is None or inclinacao is None:
            return intencao

        if evento.get("evento") == "saida":
            return intencao

        a_favor = inclinacao * intencao.direcao
        if a_favor < self.limiar:
            self.vetos += 1
            self.log_vetos.append({
                "ts": ev.ts.timestamp(), "direcao": intencao.direcao,
                "mid": ev.mid, "inclinacao": round(inclinacao, 3),
                "limiar": self.limiar, "janela": self._media.n,
            })
            return None
        self.log_entradas.append({
            "ts": ev.ts.timestamp(), "direcao": intencao.direcao,
            "mid": ev.mid, "inclinacao": round(inclinacao, 3),
            "janela": self._media.n,
        })
        return intencao

    def ao_tick(self, ev):
        return super().ao_tick(ev)

    def saida_por_inercia(self, direcao: int) -> bool:
        if not self.sair or self._anterior is None or self._media.valor() is None:
            return False
        inclinacao = self._media.valor() - self._anterior
        contra = (inclinacao * direcao) <= -self.saida_limiar
        if contra:
            self.saidas_por_inercia += 1
        return contra

def perfil(**kw) -> EstrategiaA9Inercia:
    return EstrategiaA9Inercia(
        janela=int(kw.get("janela", 30)),
        limiar_pts_snap=float(kw.get("limiar_pts_snap", 0.5)),
        sair_por_inercia=bool(kw.get("sair_por_inercia", True)),
        saida_pts_snap=float(kw.get("saida_pts_snap", 0.5)),
    )

__all__ = ["EstrategiaA9Inercia", "MediaRolante", "perfil",
           "parametros"]
