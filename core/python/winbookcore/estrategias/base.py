from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

@runtime_checkable
class EstrategiaBase(Protocol):

    nome: str

    def on_tick(self, ts: float, preco: float, volume: float,
                lado: int) -> None:
        ...

    def on_snapshot(self, snap: Any) -> None:
        ...

    def zera_dia(self) -> None:
        ...

    def estado_replay(self) -> dict:
        ...

class EstrategiaNula:  # noqa: PLW1641

    nome = "nula"
    capacidade_execucao: bool | None = None

    def __init__(self) -> None:
        self.ativo = False
        self.ponte = "desligada"
        self.ponte_erro = None
        self.alvo: float | None = None
        self.stop: float | None = None
        self.trades: list = []

    def on_tick(self, ts: float, preco: float, volume: float,
                lado: int) -> None:
        return None

    def on_snapshot(self, snap: Any) -> None:
        return None

    def zera_dia(self) -> None:
        return None

    def estado_replay(self) -> dict:
        return {"nome": self.nome}

    def passo(self) -> None:
        return None

    def empurra_tick(self, ts: float, lado: int, volume: float = 0.0) -> None:
        return None

    def empurra_snapshot(self, snap: Any, ts: float | None = None):
        return None

    def repoe_agressao(self, ticks) -> None:
        return None

    def ligar(self, modo: str, confirmacao=None) -> dict:
        return {"ok": True, "modo": "paper",
                "msg": "coleta pura: nenhuma estrategia ligada"}

    def valida_modo(self, modo: str) -> str:
        return "paper"

    def tem_pedido(self) -> bool:
        return False

    def agressao(self) -> tuple[int, int]:
        return (0, 0)

    def volume_agressao(self) -> tuple[float, float]:
        return (0.0, 0.0)

    def aquecer(self, *a, **k) -> None:
        return None

    def estado(self) -> dict:
        return {
            "ativo": False,
            "modo": "paper",
            "capacidade_execucao": None,
            "mid": None,
            "zonas": [],
            "pernadas": 0,
            "pernada_mediana": None,
            "alvo": None,
            "stop": None,
            "posicao": None,
            "trades": 0,
            "stats": {"n": 0, "total": 0.0, "mediana": None, "acerto": None},
            "sigma": None,
            "ponte": self.ponte,
            "ponte_erro": self.ponte_erro,
            "erro": None,
            "estrategia": "nenhuma",
        }

    def ja_tem_dia(self) -> bool:
        return True

    def __eq__(self, outro) -> bool:
        return type(outro) is type(self)

    def __hash__(self) -> int:
        return hash(type(self))

class AdaptadorSessaoA9:

    nome = "a9"

    def __init__(self, sessao: Any) -> None:
        self._s = sessao

    def on_tick(self, ts: float, preco: float, volume: float,
                lado: int) -> None:
        self._s.empurra_tick(ts, lado, volume)

    def on_snapshot(self, snap: Any) -> None:
        self._s.empurra_snapshot(snap)

    def zera_dia(self) -> None:
        self._s.zera_dia()

    def estado_replay(self) -> dict:
        return {"nome": self.nome, "trades": list(self._s.trades)}

    def passo(self):
        return self._s.passo()
