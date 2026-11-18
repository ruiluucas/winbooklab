"""Caso de uso: interpretar um comando vindo do app.

DONO ÚNICO DA AUTORIZAÇÃO (corrige a violação V4)
    A regra "modo real exige a palavra CONFIRMO" estava em três lugares: no
    `servidor_ws.valida_modo`, no `main.tratar_cmd` e no `MotorA9.ligar`.
    Aqui ela tem um dono: `interpretar_comando`. O servidor WS só transporta;
    a sessão só executa o que já foi autorizado.

FORMATO DE ENTRADA (contrato com o app)
    {"cmd": "ligar", "modo": "paper"|"real", "confirmacao": "CONFIRMO"}
    {"cmd": "parar"}
    {"cmd": "ping"}  -> respondido no adaptador, não chega aqui

FORMATO DE SAÍDA: {"ok": bool, "msg": str}
"""
from __future__ import annotations

from ..dominio.parametros import CONFIRMACAO_REAL
from .sessao import SessaoA9

COMANDOS = ("ligar", "parar")


def valida_modo(msg: dict) -> tuple[bool, str | None, str | None]:
    """(ok, modo, motivo). Fronteira de autorização — testável sem socket."""
    modo = str(msg.get("modo", "paper")).lower()
    if modo not in ("paper", "real"):
        return False, None, f"modo desconhecido: {modo}"
    if modo == "real" and msg.get("confirmacao") != CONFIRMACAO_REAL:
        return False, None, "modo real exige confirmacao == CONFIRMO"
    return True, modo, None


class TratarComando:
    """Aplica comandos do app à sessão."""

    def __init__(self, sessao: SessaoA9):
        self.sessao = sessao

    def executar(self, msg: dict) -> dict:
        cmd = str(msg.get("cmd", "")).lower()
        if cmd == "ligar":
            ok, modo, motivo = valida_modo(msg)
            if not ok or modo is None:
                return {"ok": False, "msg": motivo}
            return self.sessao.ligar(modo, msg.get("confirmacao"))
        if cmd == "parar":
            return self.sessao.parar()
        return {"ok": False, "msg": f"comando desconhecido: {cmd}"}


__all__ = ["TratarComando", "valida_modo", "COMANDOS"]
