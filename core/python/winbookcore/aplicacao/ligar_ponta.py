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

import logging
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

    def reassinar(self, qual: str) -> dict:
        """Reassina UM fluxo (book ou tick) sem derrubar o outro.

        O Protocol declarava só prepara/iniciar/parar, mas `main.py` chamava
        `ponta.reassinar(qual)` no vigia — e `LigarPonta` não tinha o método:
        `AttributeError: 'LigarPonta' object has no attribute 'reassinar'`.
        O vigia detectava o tick parado, tentava recuperar, e a recuperação
        morria com exceção. Resultado em 23/11: book parou de gravar às 09:06
        e o tick nunca começou.

        Declarar aqui é o contrato: quem implementa `PontaDeMercado` precisa
        oferecer isso, e o type checker passa a cobrar.
        """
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
        # Pedido do VIGIA (recuperação automática) em canal separado. Se
        # ficasse no mesmo campo, o laço do main leria como intenção do
        # operador — foi o que produziu 79 religamentos em 6 h no dia 20/11.
        self._reabrir_vigia: tuple[str, str | None] | None = None
        # "O operador clicou em PARAR": o laço de religação contínua respeita.
        # Sem isto, PARAR no app seria desfeito em ~2 s pelo laço do core.
        self._parado_manual: bool = False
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
            # Marca de PARADA MANUAL: o laço não religa por conta própria.
            # O encerramento do core passa `False` e NÃO marca — religar no
            # próximo boot é o esperado.
            self._parado_manual = True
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
    def reassinar(self, qual: str) -> dict:
        """Delega ao coletor, que é quem tem threads.

        `LigarPonta` é o caso de uso de ligar/desligar; quem reassina um fluxo
        é o `Coletor`. Sem este método o vigia do `main.py` levantava
        `AttributeError` a cada tentativa de recuperação, e um fluxo parado
        nunca voltava.

        Devolve dict e NUNCA levanta: quem chama é o vigia, que não pode
        morrer por causa de uma reassinatura. Se não houver ponta montada,
        devolve o erro como dado — não como exceção.
        """
        if self.ponta is None:
            return {"ok": False, "qual": qual, "msg": "sem ponta montada"}
        fn = getattr(self.ponta, "reassinar", None)
        if fn is None:
            # Fonte que não sabe reassinar (ex.: fake de teste). Não é
            # silencioso: o vigia registra degrado e o operador vê.
            return {"ok": False, "qual": qual,
                    "msg": f"{type(self.ponta).__name__} nao suporta reassinar"}
        try:
            return fn(qual)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "qual": qual, "msg": str(e)[:200]}

    def pedir_reabrir(self) -> None:
        """O OPERADOR clicou em ligar e o MT5 não respondeu.

        A ponte fica `desligada` (não existe meio termo no contrato), então o
        laço do `main` tentaria de novo sozinho — e a preferência do operador
        viraria ruído. Com o pedido pendente aqui, quem religa é este caso de
        uso: a primeira tentativa que der certo aplica o modo pedido, mesmo que
        o operador tenha saído do app.
        """
        with self._lock:
            if self.sessao.ponte == "desligada":
                self._reabrir_depois = ("paper", None)

    def pedir_reabrir_vigia(self) -> None:
        """O VIGIA fechou a leitura porque o dado parou — NÃO é o operador.

        BUG QUE ISTO CORRIGE (medido em 20/11, contínuo)
            `leitura_muda()` fechava a leitura e chamava `pedir_reabrir()`, que
            é o canal do OPERADOR. O laço do `main` lia o pedido e logava
            "religando a pedido do operador", religando em ~1 s. Se o dado
            voltasse a cair, o ciclo se repetia: 79 ciclos em 6 h, um a cada
            62 s, cada um abrindo conexão RPyC.

            Separar os canais não muda o QUANDO religar — muda o que o
            sistema acha que sabe. O pedido do vigia é recuperação automática:
            pode ser desfeito por um comando do operador a qualquer momento, e
            não deve ser reportado como intenção dele.
        """
        with self._lock:
            if self.sessao.ponte == "desligada":
                self._reabrir_vigia = ("paper", None)

    def tem_pedido(self) -> bool:
        """Há um "ligar" do OPERADOR esperando a ponte?"""
        return self._reabrir_depois is not None

    def parado_manual(self) -> bool:
        """O operador clicou em PARAR e o laço de religação deve respeitar.

        Sem isto, a religação contínua (`main.py`, laço do core) desfaria o
        "parar" do operador em `CHECAGEM_LEITURA_S` segundos — o app mostraria
        "parado", e 2 s depois estaria coletando de novo.

        DESLIGAR continua ligando: `abrir()` limpa a marca.
        """
        return self._parado_manual

    def tem_pedido_vigia(self) -> bool:
        """Há uma recuperação automática do vigia esperando?"""
        return self._reabrir_vigia is not None

    def cancelar_pedido_vigia(self) -> None:
        """Descarta a recuperação automática (o operador mandou outra coisa)."""
        with self._lock:
            self._reabrir_vigia = None

    def religar_pendente(self) -> dict | None:
        """Religa a ponte pedida pelo operador. `None` quando não há pedido.

        O pedido só é dado por cumprido quando a PONTA está ligada E a REGRA
        autorizada. Ponta ligada com a sessão ainda aquecendo (sem dia) não
        é "ligado": o app mostraria o botão em paper e nenhum sinal sairia.

        O pedido do OPERADOR tem prioridade sobre o do vigia: se os dois
        estão presentes, o do operador vence e o do vigia é descartado.
        """
        if self._reabrir_depois is None:
            # só o vigia pediu: atende por ele, sem se passar por operador
            if self._reabrir_vigia is None:
                return None
            with self._lock:
                modo, confirmacao = self._reabrir_vigia
                self._reabrir_vigia = None
                return self._tenta_religar(modo, confirmacao, origem="vigia")
        with self._lock:
            modo, confirmacao = self._reabrir_depois
            err_antes = self.sessao.ponte_erro
            self._reabrir_depois = None
            self._reabrir_vigia = None      # operador manda mais
            # Operador pediu para ligar: não é mais parada manual.
            self._parado_manual = False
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

    def _tenta_religar(self, modo: str, confirmacao: str | None,
                       origem: str) -> dict | None:
        """Tentativa de reabrir sem virar pedido de operador em caso de falha.

        DEVOLVER `r` SÓ QUANDO A PONTE ESTÁ LIGADA (03/12/2026 — medido)
            Antes, qualquer `r` com `ok` era devolvido, inclusive
            "ponte ligada em paper (aquecendo)" — que é a ponte ABERTA mas a
            sessão ainda SEM DIA. O `main` vê `reab is not None`, loga
            "religando" e faz `continue`; na volta, `ponte` ainda não é
            "ligada" nem `ativo` é True, então religa de novo.

            Medido no log, um único evento:

                13:25:49 coletor ativo + religando a pedido do operador
                13:25:52 coletor ativo + religando a pedido do operador

            Cada tentativa abre as duas threads do coletor e refaz a
            assinatura do book — em cima de uma ponte que está saindo de uma
            queda, que é o pior momento.

            Devolvendo None enquanto não estiver LIGADA de fato, o pedido
            continua pendente e o `main` espera em vez de reabrir. Quem
            aplica a autorização pendente é `armar_pendente()`, no caminho
            normal do laço.
        """
        err_antes = self.sessao.ponte_erro
        r = self._abrir(modo, confirmacao)
        s = self.sessao
        if s.ponte == "ligada" and s.ativo:
            return r
        # Ainda não está ligada (falhou ou está aquecendo): o pedido volta ao
        # canal do VIGIA e NÃO é reportado como religamento feito.
        self._reabrir_vigia = (modo, confirmacao)
        return None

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

        POR QUE NÃO GRAVA EM `ponte_erro` (07/12/2026 — medido)
            Antes, o `except` aqui escrevia `sessao.ponte_erro =
            "historico: ..."`. Só que `_aquece()` roda DEPOIS de
            `s.ponte = "ligando"` e o `_abrir` limpa `ponte_erro` ANTES de
            chamar `prepara()` — então este era o único ponto que sujava o
            campo no caminho de sucesso, e nada depois o limpava.

            Medido com banco fora e ponta sã:

                ack: True
                ponte: ligada
                ponte_erro: 'historico: conexao ao banco caiu'

            O app lê os dois campos e mostra **"falhou: mt5"** — com a captura
            rodando e os ticks entrando. Falso positivo permanente no painel,
            porque `ponte` fica "ligada" e ninguém reabre para limpar.

            O histórico é apenas o aquecimento do dia (mids anteriores). Perder
            isso degrada a regra nas primeiras janelas, mas NÃO é falha da
            ponta — o nome do campo é `ponte_erro` e o valor mentia sobre ele.
            Vai para o log, onde é diagnóstico, não para o painel, onde é
            alarme.
        """
        if self.provedor is None or self.sessao.ja_tem_dia():
            return
        try:
            mids = self.provedor()
        except Exception as e:  # noqa: BLE001
            # Degradação registrada, não disfarçada de falha da ponte.
            logging.getLogger(__name__).warning(
                "aquecimento sem historico: %s", _tipo(e))
            return
        if mids:
            self.sessao.aquecer(mids)


__all__ = ["LigarPonta", "PontaDeMercado"]
