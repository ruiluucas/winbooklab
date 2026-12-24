from __future__ import annotations

from dataclasses import dataclass

_EPS = 1e-9

TUDO = "tudo"
PARCIAL = "parcial"
NADA = "nada"
EXCESSO = "excesso"
DESCONHECIDO = "desconhecido"

@dataclass(frozen=True)
class Execucao:

    tipo: str
    pedido: float
    executado: float | None
    preco: float | None
    motivo: str = ""

    @property
    def adotar_volume(self) -> float | None:
        if self.tipo in (TUDO, PARCIAL):
            return self.executado
        return None

    @property
    def precisa_atencao(self) -> bool:
        return self.tipo in (PARCIAL, EXCESSO, DESCONHECIDO)

    def como_dict(self) -> dict:
        return {"tipo": self.tipo, "pedido": self.pedido,
                "executado": self.executado, "preco": self.preco,
                "motivo": self.motivo}

def classifica(pedido: float, volume_exec: float | None,
               preco_exec: float | None) -> Execucao:
    try:
        ped = float(pedido)
    except (TypeError, ValueError):
        return Execucao(DESCONHECIDO, 0.0, None, None,
                        f"volume pedido invalido: {pedido!r}")

    if volume_exec is None:
        return Execucao(DESCONHECIDO, ped, None, preco_exec,
                        "a corretora nao informou o volume executado")

    try:
        exe = float(volume_exec)
    except (TypeError, ValueError):
        return Execucao(DESCONHECIDO, ped, None, preco_exec,
                        f"volume executado invalido: {volume_exec!r}")

    if exe < -_EPS:
        return Execucao(DESCONHECIDO, ped, None, preco_exec,
                        f"volume negativo: {exe}")

    if exe > _EPS and not (preco_exec and preco_exec > 0):
        return Execucao(DESCONHECIDO, ped, exe, preco_exec,
                        "executou volume mas sem preco de preenchimento")

    if exe <= _EPS:
        return Execucao(NADA, ped, 0.0, preco_exec,
                        "a corretora nao executou volume")

    if exe < ped - _EPS:
        return Execucao(
            PARCIAL, ped, exe, preco_exec,
            f"execucao parcial: {exe:g} de {ped:g} — o restante NAO e "
            f"reenviado (pode ser preenchido pelo broker, e reenviar "
            f"duplicaria)")

    if exe > ped + _EPS:
        return Execucao(
            EXCESSO, ped, exe, preco_exec,
            f"executou {exe:g} com {ped:g} pedidos — exposicao acima do "
            f"planejado; nao adotar sem o operador olhar")

    return Execucao(TUDO, ped, exe, preco_exec, "execucao completa")
