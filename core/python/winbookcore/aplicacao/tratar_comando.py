from __future__ import annotations

from ..dominio.parametros import CONFIRMACAO_REAL
from .ligar_ponta import LigarPonta
from .sessao import SessaoA9

COMANDOS = ("ligar", "parar")

def valida_modo(msg: dict) -> tuple[bool, str | None, str | None]:
    modo = str(msg.get("modo", "paper")).lower()
    if modo not in ("paper", "real"):
        return False, None, f"modo desconhecido: {modo}"
    if modo == "real" and msg.get("confirmacao") != CONFIRMACAO_REAL:
        return False, None, "modo real exige confirmacao == CONFIRMO"
    return True, modo, None

class TratarComando:

    def __init__(self, sessao: SessaoA9, ponta: LigarPonta | None = None,
                 historico=None):
        self.sessao = sessao
        self.ponta = ponta if ponta is not None else LigarPonta(sessao, None)
        self.historico = historico

    def executar(self, msg: dict) -> dict:
        cmd = str(msg.get("cmd", "")).lower()
        if cmd == "ligar":
            ok, modo, motivo = valida_modo(msg)
            if not ok or modo is None:
                return {"ok": False, "msg": motivo}
            r = self.ponta.abrir(modo, msg.get("confirmacao"))
            if not r.get("ok") and self.sessao.ponte == "desligada":
                self.ponta.pedir_reabrir()
            return r
        if cmd == "parar":
            return self.ponta.fechar()
        if cmd == "historico":
            return self._historico(msg)
        return {"ok": False, "msg": f"comando desconhecido: {cmd}"}

    def _historico(self, msg: dict) -> dict:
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
