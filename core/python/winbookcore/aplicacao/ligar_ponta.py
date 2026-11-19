"""Caso de uso: ligar/parar a PONTA — a leitura do MT5 que alimenta a estratégia.

POR QUE ISTO EXISTE
    Antes, "ligar a estratégia" e "ligar a ponta" eram coisas separadas: o
    coletor subia junto com o core e lia a fita e o book o dia inteiro,
    enquanto o botão do app só autorizava a regra a decidir. Nenhum dos dois
    estados bastava sozinho — estratégia ligada sem ponta fica muda, ponta
    ligada sem estratégia enche a memória (e, em modo real, o banco) de dado
    que ninguém vai usar.

    Agora há UM estado de operação: "ligar" abre as conexões com o MT5 e as
    duas threads de leitura; "parar" fecha as duas e garante que nenhuma
    thread ficou viva. A autorização para decidir (`SessaoA9.ativo`) continua
    separada porque tem regra própria (ADR-0004) — mas as duas coisas agora
    andam juntas no mesmo comando.

ONDE ELE RODA
    Os dois métodos são BLOQUEANTES (`abrir()` fala RPyC; `parar()` faz join
    das threads). Quem chama é o `TratarComando`, que já é chamado fora do
    laço de decisão:

        servidor WS (async) --to_thread--> TratarComando.executar --> LigarPonta

    Se `armar()` ficar pronto durante o comando, quem aplica a autorização é o
    MESMO thread, antes de devolver o ack: o ack do app nunca significa "vai
    ligar", e sim "está ligado" (ou o motivo de não estar).

FALHA NA PONTA
    `prepara()` levanta `ErroDeFonte` quando a ponte não responde. O erro fica
    em `sessao.ponte_erro` e vai no push do WS: o app mostra o motivo em vez de
    ficar com o botão ligado e nenhum dado chegando.
"""
from __future__ import annotations

import threading
from typing import Protocol, runtime_checkable

from ..dominio.parametros import CONFIRMACAO_REAL
from .sessao import SessaoA9


@runtime_checkable
class PontaDeMercado(Protocol):
    """O que ligar/parar exige do coletor. É o adaptador que sabe de threads."""

    def prepara(self) -> object:
        """Abre as conexões com a fonte e prepara a assinatura do book."""
        ...

    def iniciar(self) -> object:
        """Começa a ler (as duas threads). Idempotente."""
        ...

    def parar(self) -> object:
        """Fecha tudo: sinaliza, faz join com prazo, fecha as fontes."""
        ...


def _tipo(e: Exception) -> str:
    """"ErroDeFonte: conexao ...: [Errno 111]" fica "conexao ...: [Errno 111]"."""
    nome = type(e).__name__
    texto = str(e)
    if texto.startswith(nome + ":"):
        texto = texto[len(nome) + 1:]
    return texto.strip()[:200] or nome


class LigarPonta:
    """Liga/desliga a fonte de mercado. Uma por sessão do core."""

    def __init__(self, sessao: SessaoA9, ponta: PontaDeMercado | None):
        self.sessao = sessao
        self.ponta = ponta
        # Injetado pelo composition root como `provedor` do leitor de histórico.
        # O callable resolve DSN e SELECT na hora — nunca no `montar()`.
        self.provedor = None
        self._armar_depois: tuple[str, str | None] | None = None
        #      (modo, confirmacao) que o operador pediu ao clicar em "ligar"
        self._reabrir_depois: tuple[str, str | None] | None = None
        # Abrir/fechar de threads DIFERENTES (comando no thread pool do WS,
        # ligação a sistema no laço do main). Sem o lock, a thread do comando
        # via `ponte = ligando` do laço e respondia "parado" com o fechamento
        # ainda pela metade: o ack dizia parado e o estado continuava ligando.
        # RLock porque `religar_pendente` chama `abrir` sob o mesmo lock.
        self._lock = threading.RLock()

    def ligada(self) -> bool:
        return self.sessao.ponte == "ligada"

    # ------------------------------------------------------------- ciclo
    def abrir(self, modo: str, confirmacao: str | None) -> dict:
        """Abre a ponta. `modo`/`confirmacao` autorizam a regra (CONFIRMO).

        Bloqueante (segundos): RPC com prazo + 1 s de espera do book.
        """
        with self._lock:
            return self._abrir(modo, confirmacao)

    def _abrir(self, modo: str, confirmacao: str | None) -> dict:
        s = self.sessao
        if self.ponta is None:
            return {"ok": False, "msg": "sem ponta de mercado montada"}
        # O cadeado vem ANTES de qualquer I/O: modo real sem CONFIRMO não
        # chega a abrir conexão nenhuma.
        if modo == "real" and confirmacao != CONFIRMACAO_REAL:
            return {"ok": False, "msg": "modo real exige confirmacao == CONFIRMO"}
        if s.ponte == "ligando":
            # Duas threads no mesmo ClienteMT5 não é thread-safe (RPyC).
            return {"ok": False, "msg": "ligando: aguarde o ack"}
        if s.ponte == "ligada":
            return self._armar(modo, confirmacao)

        s.ponte = "ligando"
        s.ponte_erro = None
        try:
            self.ponta.prepara()
        except Exception as e:  # noqa: BLE001 — ponte fora é situação normal
            s.ponte = "desligada"
            s.ponte_erro = _tipo(e)
            return {"ok": False, "msg": f"ponte fora: {s.ponte_erro}"}
        self._aquece()
        self.ponta.iniciar()
        s.ponte = "ligada"
        return self._armar(modo, confirmacao)

    def fechar(self, status_do_operador: bool = True) -> dict:
        """Fecha a ponta. Idempotente: app e encerramento do core podem chamar.

        `status_do_operador=False` é o encerramento do core: ele não muda a
        preferência do operador (nada a decidir depois — o processo morre).
        """
        with self._lock:
            return self._fechar(status_do_operador)

    def _fechar(self, status_do_operador: bool) -> dict:
        s = self.sessao
        if status_do_operador:
            self._reabrir_depois = None
        # "Desligado" é estado limpo: o erro de uma tentativa anterior de
        # ligar não pode continuar no painel com a ponta já fechada.
        s.ponte_erro = None
        desligou = s.ativo
        s.ativo = False
        if self.ponta is not None and s.ponte != "desligada":
            try:
                self.ponta.parar()
            except Exception as e:  # noqa: BLE001 — fechar não pode levantar
                s.ponte_erro = f"ao fechar: {_tipo(e)}"
            s.ponte = "desligada"
        return {"ok": True,
                "msg": "parado" if desligou else "ja estava parado"}

    # ------------------------------------------------------------- autorização
    def _armar(self, modo: str, confirmacao: str | None) -> dict:
        """Aplica a autorização de modo quando ela dá para ser decidida aqui.

        Com a ponta ainda aquecendo (o `main` liga a sistema), a sessão pode
        não ter dia suficiente; aí a autorização fica pendente e o `main`
        aplica no primeiro passo que conseguir — o mesmo caminho que já existia.
        """
        if not self.sessao.ja_tem_dia():
            self._armar_depois = (modo, confirmacao)
            return {"ok": True, "msg": f"ponte ligada em {modo} (aquecendo)"}
        self._armar_depois = None
        r = self.sessao.ligar(modo, confirmacao)
        return {"ok": r.get("ok", False), "msg": f"ponte: {r.get('msg', '')}"}

    # ------------------------------------------------------- religar pendente
    def pedir_reabrir(self) -> None:
        """O operador clicou em ligar e o MT5 não respondeu.

        A ponte fica `desligada` (não existe meio termo no contrato), então o
        laço do `main` tentaria de novo sozinho — e a preferência do operador
        viraria ruído. Com o pedido pendente aqui, quem religa é este caso de
        uso: a primeira tentativa que der certo aplica o modo pedido, mesmo que
        o operador tenha saído do app.
        """
        with self._lock:
            if self.sessao.ponte == "desligada":
                self._reabrir_depois = ("paper", None)

    def tem_pedido(self) -> bool:
        """Há um "ligar" do operador esperando a ponte?"""
        return self._reabrir_depois is not None

    def religar_pendente(self) -> dict | None:
        """Religa a ponte pedida pelo operador. `None` quando não há pedido.

        O pedido só é dado por cumprido quando a PONTA está ligada E a REGRA
        autorizada. Ponta ligada com a sessão ainda aquecendo (sem dia) não
        é "ligado": o app mostraria o botão em paper e nenhum sinal sairia.
        """
        if self._reabrir_depois is None:
            return None
        with self._lock:
            modo, confirmacao = self._reabrir_depois
            err_antes = self.sessao.ponte_erro
            self._reabrir_depois = None
            r = self._abrir(modo, confirmacao)
            s = self.sessao
            if s.ponte == "ligada" and s.ativo:
                return r
            # Falhou a ponte OU ligou só a ponta: o pedido continua, e a
            # próxima tentativa também aplica a autorização (`_armar`).
            self._reabrir_depois = (modo, confirmacao)
            if r.get("ok") or s.ponte_erro != err_antes:
                return r      # houve tentativa: o chamador loga e espera
            return None       # nem chegou a tentar (`ponte` presa)

    def armar_pendente(self) -> dict | None:
        """Aplica a autorização que ficou esperando o primeiro dia útil."""
        if self._armar_depois is None or not self.sessao.ja_tem_dia():
            return None
        modo, confirmacao = self._armar_depois
        self._armar_depois = None
        return self.sessao.ligar(modo, confirmacao)

    def _aquece(self) -> None:
        """Semeia o dia com o histórico, se ainda não há dia na memória.

        Falha de banco não impede ligar: `ler_mids_do_dia` devolve [] e o dia
        cresce só com a fita, como sempre foi quando o banco estava fora.
        """
        if self.provedor is None or self.sessao.ja_tem_dia():
            return
        try:
            mids = self.provedor()
        except Exception as e:  # noqa: BLE001
            self.sessao.ponte_erro = f"historico: {_tipo(e)}"
            return
        if mids:
            self.sessao.aquecer(mids)


__all__ = ["LigarPonta", "PontaDeMercado"]
