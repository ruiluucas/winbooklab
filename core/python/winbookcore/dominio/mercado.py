"""Objetos de valor de mercado: Snapshot (book) e Tick (negócio).

IMUTÁVEIS. Os adaptadores criam, o domínio consome. Nenhum método aqui abre
socket, lê relógio ou fala com banco — `ts` vem sempre de fora, já resolvido.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .lado import Lado


@dataclass(frozen=True, slots=True)
class Snapshot:
    """Um retrato do livro em um instante.

    `ladder` é uma tupla de `(Lado, preço_int, volume_int)`, ordenada
    bid do melhor para o pior e depois ask do melhor para o pior. Essa ordem
    é o contrato que o bookmap do app desenha de cima para baixo.

    `ts` é o instante local do recebimento; `t_recv_ns` é monotônico de
    recebimento e serve para deduplicar e medir latência.
    """

    ts: datetime
    t_recv_ns: int
    bid: float
    ask: float
    ladder: tuple[tuple[Lado, int, int], ...] = ()
    # ---- instrumentacao de latencia (ETAPA 6, 20/11/2026) -----------------
    # O book nao tinha timestamp proprio nenhum ate agora. 0 = nao medido.
    t_ponte_ns: int = 0      # relogio da PONTE (Wine)
    t_commit_ns: int = 0     # relogio do COLETOR apos commit
    rtt_ponte_ns: int = 0    # RTT da ultima medicao

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2.0

    @property
    def spread(self) -> float:
        return self.ask - self.bid

    @property
    def em_leilao(self) -> bool:
        """Book cruzado ou travado: leilão de abertura/fechamento ou call.

        POR QUE É PROPRIEDADE E NÃO COLUNA
            `bid >= ask` JÁ É a informação — derivar evita a coluna divergir
            do dado que a originou. Mesma lógica de `mid` e `spread`.

        USO
            O adaptador NÃO descarta mais o snapshot cruzado (antes fazia
            `if bid >= ask: return None`, e o book de leilão se perdia). Ele
            grava e marca; `valido` continua False, então a SESSÃO não recebe
            o preço e nenhuma entrada é decidida durante o leilão. O registro
            histórico do livro fica completo.
        """
        return self.bid > 0 and self.ask > 0 and self.bid >= self.ask

    @property
    def valido(self) -> bool:
        """Book utilizável: tem os dois lados e não está cruzado.

        `bid >= ask` é dado inválido PARA A ESTRATÉGIA (mercado travado ou
        leitura rasgada). Mid negativo não pode entrar em zona, então também
        é inválido.

        Atenção: `valido` é sobre ENTRAR NA REGRA, não sobre gravar. Um
        snapshot de leilão é inválido aqui e mesmo assim vai para o banco —
        ver `em_leilao`.
        """
        return bool(self.ladder) and 0 < self.bid < self.ask

    def ladder_por_nivel(self) -> dict[tuple[Lado, int], int]:
        """O book como `{(lado, preço): volume}` — o formato que o Estado usa.

        `ladder` é a tupla ordenada (contrato de desenho); esta vista é a
        consulta indexada por nível, para casar livro e fita sem laço linear
        a cada snapshot.
        """
        return {(lado, preco): vol for lado, preco, vol in self.ladder}

    def por_lado(self) -> list[tuple[Lado, int, int]]:
        """Níveis ordenados para desenho: bid do melhor ao pior, ask idem."""
        bids = sorted((x for x in self.ladder if x[0] == Lado.BID),
                      key=lambda t: -t[1])
        asks = sorted((x for x in self.ladder if x[0] == Lado.ASK),
                      key=lambda t: t[1])
        return bids + asks


@dataclass(frozen=True, slots=True)
class Tick:
    """Um negócio da fita, com o book do mesmo instante.

    `lado` é a inferência de `lado_inferido()`; 0 significa "não dá para
    saber" e é descartado do cálculo de agressão.
    """

    ts: datetime
    symbol: str
    time_msc: int
    bid: float
    ask: float
    last: float
    volume: float
    lado: int
    t_recv_ns: int = 0
    # ---- instrumentacao de latencia (ETAPA 6, 20/11/2026) -----------------
    # Todos com default 0 = "nao medido". Linha antiga e linha de coletor
    # antigo ficam com 0, que e a verdade: nao sabiamos. Nunca inventar.
    t_ponte_ns: int = 0      # relogio da PONTE (Wine) ao serializar o tick
    t_commit_ns: int = 0     # relogio do COLETOR apos o commit do lote
    rtt_ponte_ns: int = 0    # RTT da ultima medicao de ida-e-volta da ponte
    flags_tick: int = 0      # `flags` cru do MT5 (nao interpretado)

    @property
    def agressivo(self) -> bool:
        return self.lado != 0


@dataclass(frozen=True, slots=True)
class AgregadoSegundo:
    """Resumo de um segundo de book/tick — o que vai para a tabela `book_seg`.

    Existe para o replay não precisar reprocessar 10 snapshots por segundo.
    `nivel_bid`/`nivel_ask` são o preço MÉDIO ponderado por volume de cada
    lado; `vol_bid`/`vol_ask` são volume agressivo do segundo.
    """

    ts: int
    bid: float
    ask: float
    mid: float
    nivel_bid: float = 0.0
    nivel_ask: float = 0.0
    vol_bid: int = 0
    vol_ask: int = 0
    n_snap: int = 0


@dataclass(frozen=True, slots=True)
class ResultadoOrdem:
    """O que voltou do executor. Nunca levanta: falha é dado, não exceção.

    CAMPOS DE RECONCILIAÇÃO (auditoria 02/12/2026, achado #3)
        Antes só havia `ok` e `detalhe`. Com isso a sessão abria a posição
        ANTES de saber se a ordem existiu, e fechava/limpava antes de saber se
        o fechamento aconteceu. Se o envio falhava, o motor seguia
        administrando uma posição que não existia na corretora.

        `preco_exec` e `volume_exec` são o PREENCHIMENTO REAL vindo do MT5
        (`price` e `volume` do retcode). São `None` quando a ordem não foi
        executada — e `None` significa "não sei", nunca "assume o planejado".
    """

    etapa: str
    ok: bool
    detalhe: str | None = field(default=None)
    #: Preço efetivamente preenchido. None = não houve execução confirmada.
    preco_exec: float | None = field(default=None)
    #: Volume efetivamente preenchido. None = não houve execução confirmada.
    volume_exec: float | None = field(default=None)

    @property
    def confirmada(self) -> bool:
        """Só é execução confirmada quando o preenchimento veio e é válido."""
        return bool(self.ok and self.preco_exec and self.preco_exec > 0)
