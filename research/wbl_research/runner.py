from __future__ import annotations

from collections import deque

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from .mercado.replay import (AberturaSessao, CursorDeReplay, EventoBook,
                           EventoTick, FechaSessao)
from .execucao.simulador import (LivroParaExecucao, PerfilDeExecucao,
                                 custo_por_contrato, executa_mercado)
from .avaliacao.montecarlo import TradeDeSimulacao

class Estrategia(Protocol):

    nome: str

    def ao_abrir(self, sessao_id: str) -> None: ...

    def ao_fechar(self, sessao_id: str) -> None: ...

    def ao_livro(self, ev: EventoBook) -> "Intencao | None": ...

    def ao_tick(self, ev: EventoTick) -> "Intencao | None": ...

@dataclass(frozen=True)
class Intencao:
    direcao: int
    qtd: int = 1
    motivo: str = ""

@dataclass
class Posicao:
    direcao: int
    qtd: int
    preco_entrada: float
    ts_entrada: datetime
    sessao_id: str
    ordem: int
    risco_pts: float
    motivo_saida: str = ""

@dataclass
class ResultadoDaExecucao:
    nome: str
    sessoes: list[str]
    hashes_dados: dict
    trades: list[TradeDeSimulacao] = field(default_factory=list)
    ordens_enviadas: int = 0
    ordens_nao_executadas: int = 0
    ordens_parciais: int = 0
    evento_ts_final: datetime | None = None

class RunnerDeExecucao:

    def __init__(self, perfil: PerfilDeExecucao, *,
                 latencia_livro_idx: int = 1,
                 so_mid_distinto: bool = True):
        self.perfil = perfil
        self.latencia_livro_idx = latencia_livro_idx
        self.so_mid_distinto = so_mid_distinto

    def roda(self, estrategia: Estrategia,
             sessoes: dict[str, dict]) -> ResultadoDaExecucao:
        res = ResultadoDaExecucao(
            nome=getattr(estrategia, "nome", type(estrategia).__name__),
            sessoes=sorted(sessoes),
            hashes_dados={sid: s["sha"] for sid, s in sessoes.items()})

        for sid in sorted(sessoes):
            dados = sessoes[sid]
            from .mercado.replay import intercalar
            cursor = intercalar(dados["book"], dados["ticks"], sid)
            self._roda_sessao(estrategia, cursor, sid, res)

        return res

    def _roda_sessao(self, estrategia, cursor: CursorDeReplay, sid: str,  # noqa: PLR0912
                     res: ResultadoDaExecucao) -> None:
        posicao: Posicao | None = None
        ordem = 0
        ultimo_livro: EventoBook | None = None
        janela_livros: deque[EventoBook] = deque(
            maxlen=max(1, int(getattr(self, "latencia_livro_idx", 1)) + 1))
        ultimo_mid_chamado: float | None = None
        fluxo_no_intervalo = 0.0

        estrategia.ao_abrir(sid)
        while True:
            ev = cursor.proximo()
            if ev is None:
                break
            if isinstance(ev, AberturaSessao):
                continue
            if isinstance(ev, FechaSessao):
                if posicao is not None and ultimo_livro is not None:
                    self._fecha(estrategia, posicao, ultimo_livro, sid, res)
                break

            if isinstance(ev, EventoTick):
                fluxo_no_intervalo += ev.volume
                intencao = estrategia.ao_tick(ev)
            else:
                ultimo_livro = ev
                janela_livros.append(ev)
                if (self.so_mid_distinto and ev.mid == ultimo_mid_chamado
                        and posicao is None):
                    intencao = None
                else:
                    ultimo_mid_chamado = ev.mid
                    intencao = estrategia.ao_livro(ev)

            if (intencao is None and posicao is not None
                    and ultimo_livro is not None
                    and getattr(estrategia, "saida_por_inercia", None) is not None
                    and estrategia.saida_por_inercia(posicao.direcao)):
                intencao = Intencao(direcao=-posicao.direcao, qtd=posicao.qtd,
                                    motivo="inercia:saida")
                posicao.motivo_saida = "inercia:saida"

            if intencao is not None and ultimo_livro is not None:
                ordem += 1
                res.ordens_enviadas += 1
                livro_do_fill = janela_livros[0]
                execucao = executa_mercado(
                    self.perfil,
                    LivroParaExecucao(livro_do_fill.ladder,
                                      livro_do_fill.bid, livro_do_fill.ask),
                    intencao.direcao, intencao.qtd,
                    volume_negociado=fluxo_no_intervalo)
                fluxo_no_intervalo = 0.0

                if execucao.qtd_executada == 0:
                    res.ordens_nao_executadas += 1
                    continue
                if not execucao.cheia:
                    res.ordens_parciais += 1

                if posicao is None:
                    posicao = Posicao(
                        direcao=intencao.direcao,
                        qtd=execucao.qtd_executada,
                        preco_entrada=execucao.preco_medio,
                        ts_entrada=ev.ts, sessao_id=sid, ordem=ordem,
                        risco_pts=self._risco_de(estrategia))
                else:
                    posicao.motivo_saida = intencao.motivo or posicao.motivo_saida
                    self._fecha(estrategia, posicao, ultimo_livro, sid, res,
                                preco_saida=execucao.preco_medio,
                                ts_saida=ev.ts)
                    posicao = None

        estrategia.ao_fechar(sid)
        res.evento_ts_final = ultimo_livro.ts if ultimo_livro else None

    def _risco_de(self, estrategia) -> float:
        stop = getattr(estrategia, "stop_em_pontos", None)
        if callable(stop):
            stop = stop()
        return float(stop) if stop else 1.0

    def _fecha(self, estrategia, pos: Posicao, livro: EventoBook, sid: str,
               res: ResultadoDaExecucao, preco_saida=None, ts_saida=None):
        if preco_saida is None:
            saida = executa_mercado(
                self.perfil,
                LivroParaExecucao(livro.ladder, livro.bid, livro.ask),
                -pos.direcao, pos.qtd,
                volume_negociado=max(1.0, float(pos.qtd) * 10))
            if saida.qtd_executada == 0:
                preco_saida = livro.bid if pos.direcao > 0 else livro.ask
            else:
                preco_saida = saida.preco_medio

        if not pos.motivo_saida:
            pos.motivo_saida = "a9:saida"
        bruto = (preco_saida - pos.preco_entrada) * pos.direcao * pos.qtd
        liquido = bruto - custo_por_contrato(self.perfil) * pos.qtd
        res.trades.append(TradeDeSimulacao(
            sessao_id=sid, ordem_na_sessao=pos.ordem,
            pontos_liquidos=liquido, risco_pts=max(pos.risco_pts, 1e-9),
            entrada=pos.preco_entrada, saida=preco_saida,
            direcao=pos.direcao, motivo=pos.motivo_saida,
            ts_entrada=str(pos.ts_entrada) if pos.ts_entrada else None,
            ts_saida=str(ts_saida or getattr(livro, "ts", None)) or None))

__all__ = ["Estrategia", "Intencao", "RunnerDeExecucao", "ResultadoDaExecucao"]
