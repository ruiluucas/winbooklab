"""Caso de uso: decidir entrada/saída e aplicar o efeito pela porta.

AQUI É ONDE A ANTIGA VIOLAÇÃO V1 FOI CORRIGIDA
    Antes o `MotorA9` (domínio) chamava um `callable` de envio de ordem. Agora:

        SessaoA9.passo()  ->  devolve o EVENTO (domínio/aplicação)
        DecidirEntrada.executar()  ->  lê o evento e, se `real`, chama a PORTA

    O domínio não conhece `ExecutorDeOrdem`. A aplicação conhece a porta.
    O adaptador sabe que é MT5. Um teste passa um executor falso e prova que
    `paper` não manda nada e `real` manda — sem rede.

DUAS TRAVAS (ADR-0004)
    1. autorização: só em `real` E com CONFIRMO validado na fronteira;
    2. capacidade: o adaptador recusa se `MT5_ALLOW_TRADING != 1`.
    Este caso de uso aplica (1); o adaptador aplica (2). Erro de ordem é
    registrado e NÃO derruba o loop de sinal.
"""
from __future__ import annotations

from ..dominio.parametros import VOLUME_POR_TRADE
from ..portas.saidas import ExecutorDeOrdem
from .sessao import SessaoA9


class DecidirEntrada:
    """Avalia a sessão e aplica o efeito de ordem quando cabível."""

    def __init__(self, sessao: SessaoA9, executor: ExecutorDeOrdem | None = None):
        self.sessao = sessao
        self.executor = executor

    def executar(self) -> dict | None:
        """Avança um passo. Devolve o evento (para gravar/publicar) ou None."""
        evento = self.sessao.passo()
        if evento is None:
            return None
        if self.sessao.modo == "real" and self.executor is not None:
            self._aplica_ordem(evento)
        return evento

    def _aplica_ordem(self, evento: dict) -> None:
        executor = self.executor
        if executor is None:
            return
        etapa = evento["evento"]
        direcao = evento["direcao"]
        # Entrada e saída usam o preço corrente da sessão: no modelo do A9 a
        # saída fecha a mercado no mid em que a condição disparou.
        preco = evento["entrada"] if etapa == "entrada" else evento["saida"]
        try:
            r = executor.enviar(etapa, direcao, VOLUME_POR_TRADE,
                                preco, self.sessao.simbolo)
            if not r.ok:
                self.sessao.ultimo_erro = f"ordem {etapa}: {r.detalhe or 'falhou'}"
        except Exception as e:  # noqa: BLE001 — ordem nunca derruba o sinal
            self.sessao.ultimo_erro = f"ordem {etapa}: {str(e)[:120]}"


__all__ = ["DecidirEntrada"]
