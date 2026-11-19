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

LIGAR/PARAR É O CICLO DA PONTA, NÃO SÓ DA REGRA
    "ligar" abre as conexões com o MT5 e as threads de leitura (`LigarPonta`)
    e, em seguida, autoriza a regra a decidir; "parar" fecha a ponta. Era o
    ponto do usuário: botão para "ligar MT5" e botão para "ligar a estratégia"
    eram dois controles para uma coisa só — e nenhum dos dois estados
    sozinho deixava o sistema operando.

    `executar` é BLOQUEANTE (RPC e join de thread). O servidor WS chama daqui
    por `asyncio.to_thread`, fora do laço de decisão.
"""
from __future__ import annotations

from ..dominio.parametros import CONFIRMACAO_REAL
from .ligar_ponta import LigarPonta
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

    def __init__(self, sessao: SessaoA9, ponta: LigarPonta | None = None):
        self.sessao = sessao
        # Sem `ponta`: `LigarPonta(sessao, None)` recusa em vez de fingir que
        # ligou. É o comportamento certo para um core montado sem fonte.
        self.ponta = ponta if ponta is not None else LigarPonta(sessao, None)

    def executar(self, msg: dict) -> dict:
        cmd = str(msg.get("cmd", "")).lower()
        if cmd == "ligar":
            ok, modo, motivo = valida_modo(msg)
            if not ok or modo is None:
                return {"ok": False, "msg": motivo}
            r = self.ponta.abrir(modo, msg.get("confirmacao"))
            if not r.get("ok") and self.sessao.ponte == "desligada":
                # O operador pediu para ligar e a ponte não respondeu: quem
                # religa é o laço do main (`religar_pendente`), não a tentativa
                # automática do boot. Ver `LigarPonta.pedir_reabrir`.
                self.ponta.pedir_reabrir()
            return r
        if cmd == "parar":
            return self.ponta.fechar()
        return {"ok": False, "msg": f"comando desconhecido: {cmd}"}


__all__ = ["TratarComando", "valida_modo", "COMANDOS"]
