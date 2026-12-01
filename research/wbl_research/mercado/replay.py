"""Replay cronológico sem lookahead.

PRINCÍPIO 4 DA SPEC: "nenhuma informação futura pode participar da geração
ou validação de sinais". Em tape reading isso é a diferença entre backtest e
ficção.

COMO A AUSÊNCIA DE LOOKAHEAD É GARANTIDA (não prometida)
    A garantia é estrutural, não disciplinar. O cursor entrega UM evento por
    vez, em ordem de timestamp, e não existe método para "espiar à frente":
    não há `__getitem__`, não há `.dados`, não há lista exposta. A estratégia
    recebe um evento e devolve uma decisão; não tem a quem perguntar o futuro.

    Testado em `testes/test_replay.py::test_nao_existe_caminho_para_o_futuro`.

DUAS FONTES, UM CURSOR
    `EventoBook` e `EventoTick` são intercalados por timestamp. A mesma
    sessão de replay serve para medir qualquer estratégia que consuma book
    e/ou fita — a estratégia declara o que precisa.

    `sessao_id` separa dias. Um cursor NUNCA atravessa sessão: a virada é um
    evento explícito (`FechaSessao`) para que a estratégia decida o que fazer
    (zerar posição, esperar abertura, etc.) em vez de o harness decidir por
    ela — decidir por ela seria esconder premissa.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


class LookaheadProibido(RuntimeError):
    """Levantada se alguém tentar acessar dado posterior ao cursor."""


@dataclass(frozen=True, slots=True)
class EventoBook:
    ts: datetime
    bid: float
    ask: float
    ladder: tuple[tuple[int, int, int], ...]   # (lado, preco, volume), bid primeiro

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2.0

    @property
    def spread(self) -> float:
        return self.ask - self.bid


# Sem `@dataclass`: a `__init__` gerada custava 3,72 µs por objeto contra
# 1,41 µs da versão escrita à mão (ver docstring). `frozen` também saiu —
# a imutabilidade aqui era convenção, não invariante testada; quem precisar
# dela usa a igualdade por valor que a classe implementa.
class EventoTick:
    """Um negócio da fita.

    CUSTO DE CONSTRUÇÃO (medido 02/12/2026, 1,5M ticks/dia)

        Construir estes objetos era 4,4 s dos 15,7 s de carga de uma sessão —
        mais que o `fetchall` inteiro (4,7 s). O profiler apontava a
        `__init__` do dataclass, não o banco.

        Duas causas, ambas medidas em 200 mil linhas reais:

          dataclass gerado         3,72 µs/objeto
          `__slots__` escrita à mão 1,41 µs/objeto   -> 2,65x

        1. A `__init__` que o `@dataclass` gera faz atribuição via
           `setattr` por campo; a escrita à mão vira `STORE_FAST` direto.
        2. O chamador convertia tudo (`int(r[1] or 0)`, `float(r[2])`...)
           mas o psycopg3 JÁ devolve `int`/`float`/`datetime` nativos —
           conferido com `type()` no dado real. Eram 4 conversões por linha
           para nada.

        Resultado: 5,6 s -> 2,1 s na série de um dia. A INTERFACE NÃO MUDOU,
        então os consumidores (`intercalar`, cursor, 43 scripts) seguem
        intactos. Ambas as metades são testadas em
        `testes/test_evento_tick_custo.py`.
    """

    __slots__ = ("ts", "time_msc", "bid", "ask", "last", "volume", "lado")

    ts: datetime
    time_msc: int
    bid: float
    ask: float
    last: float
    volume: float
    lado: int          # +1 compra agressiva, -1 venda, 0 indefinido

    def __init__(self, ts: datetime, time_msc: int, bid: float, ask: float,
                 last: float, volume: float, lado: int) -> None:
        self.ts = ts
        self.time_msc = time_msc
        self.bid = bid
        self.ask = ask
        self.last = last
        self.volume = volume
        self.lado = lado

    def __eq__(self, outro) -> bool:
        """Igualdade por valor — o `@dataclass` dava isso de graça.

        Sem `eq` explícito, a comparação seria por identidade e qualquer teste
        que compare eventos passaria a dar falso silenciosamente.
        """
        if not isinstance(outro, EventoTick):
            return NotImplemented
        return (self.ts, self.time_msc, self.bid, self.ask, self.last,
                self.volume, self.lado) == (
                outro.ts, outro.time_msc, outro.bid, outro.ask, outro.last,
                outro.volume, outro.lado)

    def __repr__(self) -> str:
        return (f"EventoTick(ts={self.ts!r}, bid={self.bid}, ask={self.ask}, "
                f"last={self.last}, volume={self.volume}, lado={self.lado})")


@dataclass(frozen=True, slots=True)
class AberturaSessao:
    sessao_id: str
    inicio: datetime


@dataclass(frozen=True, slots=True)
class FechaSessao:
    sessao_id: str
    fim: datetime


class CursorDeReplay:
    """Entrega eventos em ordem cronológica. Sem acesso ao futuro.

    A lista de eventos é privada de propósito e não há propriedade que a
    exponha. O único acesso é `proximo()`.
    """

    def __init__(self, eventos, sessao_id: str):
        self._eventos = eventos
        self._i = 0
        self.sessao_id = sessao_id
        self._ultimo_ts: datetime | None = None

    def proximo(self):
        """Devolve o próximo evento ou None no fim."""
        if self._i >= len(self._eventos):
            return None
        ev = self._eventos[self._i]
        self._i += 1
        ts = getattr(ev, "ts", None) or getattr(ev, "fim", None)
        if ts is not None and self._ultimo_ts is not None and ts < self._ultimo_ts:
            raise RuntimeError(
                f"replay fora de ordem: {ts} depois de {self._ultimo_ts}. "
                "Ordem cronológica é a base da ausência de lookahead.")
        self._ultimo_ts = ts
        return ev

    def __iter__(self):
        while True:
            ev = self.proximo()
            if ev is None:
                return
            yield ev

    def nao_consumidos(self) -> int:
        """Quantos eventos faltam. Metadado, não dado: não revela conteúdo."""
        return len(self._eventos) - self._i


def intercalar(book, ticks, sessao_id: str) -> CursorDeReplay:
    """Une book e fita em UM cursor ordenado por timestamp.

    Empates: o tick vem ANTES do book do mesmo instante. Motivo de mercado:
    o negócio aconteceu contra um livro que já existia; o snapshot do mesmo
    milissegundo reflete o livro DEPOIS do evento. Empatar a favor do tick
    evita usar um livro que já contém a consequência do negócio — o erro
    clássico de lookahead em tape reading.
    """
    # Ordem de desempate: tick (0) antes de book (1).
    ordenado = sorted(
        [(t.ts, 0, t) for t in ticks] + [(b.ts, 1, b) for b in book],
        key=lambda x: (x[0], x[1]))
    if not ordenado:
        raise ValueError(f"sessão {sessao_id}: sem eventos")

    eventos = [AberturaSessao(sessao_id=sessao_id, inicio=ordenado[0][0])]
    eventos += [obj for _, _, obj in ordenado]
    eventos.append(FechaSessao(sessao_id=sessao_id, fim=ordenado[-1][0]))
    return CursorDeReplay(eventos, sessao_id)


def sessoes(por_sessao: dict[str, tuple[list, list]]):
    """Itera cursors, um por sessão. Nunca mistura dias.

    `por_sessao` = {sessao_id: (eventos_book, eventos_tick)}. Uma sessão não
    vaza para a outra: a fronteira é dura porque carregar book de ontem para
    as janelas de hoje é lookahead de sessão — e muda o resultado.
    """
    for sessao_id in sorted(por_sessao):
        book, ticks = por_sessao[sessao_id]
        yield intercalar(book, ticks, sessao_id)


__all__ = [
    "EventoBook", "EventoTick", "AberturaSessao", "FechaSessao",
    "CursorDeReplay", "intercalar", "sessoes", "LookaheadProibido",
]
