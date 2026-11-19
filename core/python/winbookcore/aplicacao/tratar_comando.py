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

    def __init__(self, sessao: SessaoA9, ponta: LigarPonta | None = None,
                 historico=None):
        self.sessao = sessao
        # Sem `ponta`: `LigarPonta(sessao, None)` recusa em vez de fingir que
        # ligou. É o comportamento certo para um core montado sem fonte.
        self.ponta = ponta if ponta is not None else LigarPonta(sessao, None)
        # Sem `historico`: o core segue ao vivo e o app recebe `ok:false` com
        # motivo, em vez de tela vazia sem explicação.
        self.historico = historico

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
        if cmd == "historico":
            return self._historico(msg)
        return {"ok": False, "msg": f"comando desconhecido: {cmd}"}

    def _historico(self, msg: dict) -> dict:
        """Pedido de passado: `alvo=sessoes` (dias) ou `alvo=candles` (gráfico).

        Leitura pura — não toca na ponta nem na regra, então roda em paralelo
        com a operação ao vivo sem risco de estado.
        """
        h = self.historico
        if h is None or not getattr(h, "disponivel", lambda: False)():
            return {"ok": False, "msg": "historico indisponivel (sem banco)"}
        if str(msg.get("alvo", "candles")).lower() == "sessoes":
            return h.sessoes(simbolo=msg.get("simbolo"))
        try:
            return h.candles(
                horas=int(msg.get("horas") or 24),
                balde=int(msg.get("balde") or 60),
                simbolo=msg.get("simbolo"),
                dia=msg.get("dia"),
            )
        except (TypeError, ValueError) as e:
            return {"ok": False, "msg": f"parametro invalido: {e}"}


__all__ = ["TratarComando", "valida_modo", "COMANDOS"]
