"""Runner: replay -> execução -> trades -> Monte Carlo -> portão.

O CAMINHO DE UMA EXECUÇÃO
    1. carrega sessões (hash de procedência vai para o plano)
    2. replay cronológico sem lookahead
    3. a estratégia (o A9 real) consome eventos e emite decisões
    4. o simulador de execução resolve cada ordem com latência e fila
    5. as operações concluídas vão para o Monte Carlo por blocos
    6. o portão recebe a evidência e decide — inclusive REPROVAR

O QUE ESTE RUNNER NÃO FAZ
    Não otimiza. Não procura a melhor combinação. O objetivo declarado é
    medir UMA hipótese pré-registrada; a busca por parâmetros é outro
    módulo, e ele é obrigado a registrar todas as tentativas no journal.

ESTRATÉGIA COMO PROTOCOLO
    `Estrategia` recebe evento e devolve intenção. O runner é o único que
    sabe de execução — assim a mesma estratégia roda em paper, em backtest
    e (um dia) em real, e o que muda é o simulador, não a regra.
"""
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
    """O que o runner exige de uma estratégia."""

    nome: str

    def ao_abrir(self, sessao_id: str) -> None: ...

    def ao_fechar(self, sessao_id: str) -> None: ...

    def ao_livro(self, ev: EventoBook) -> "Intencao | None": ...

    def ao_tick(self, ev: EventoTick) -> "Intencao | None": ...


@dataclass(frozen=True)
class Intencao:
    """O que a estratégia quer: comprar (+1) ou vender (-1), `qtd` contratos."""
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
    """Executa uma estratégia sobre sessões reais. Sem otimização."""

    def __init__(self, perfil: PerfilDeExecucao, *,
                 latencia_livro_idx: int = 1,
                 so_mid_distinto: bool = True):
        self.perfil = perfil
        # Índice do snapshot "que a ordem vê" depois da latência, em snaps
        # (~100 ms cada no WIN). 1 = o próximo snapshot.
        self.latencia_livro_idx = latencia_livro_idx
        # O A9 descarta mid repetido (`if mid != _ultimo_mid_push`) e só então
        # recalcula zigzag+zonas. Medido no dia 18: 83.152 snapshots, 1.028
        # mids distintos — 98,7% das recomputações seriam descartadas logo
        # depois. Chamar `ao_livro` só na mudança de mid dá o MESMO resultado
        # e leva a sessão de ~25 min para segundos.
        # Desligar muda o comportamento? Não para o A9; para outra estratégia
        # que use o tempo de permanência, sim — por isso é opção explícita.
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
        # JANELA DE LIVROS PARA A LATÊNCIA (04/12/2026 — achado E4)
        #   `latencia_livro_idx` era guardado e nunca lido: o fill usava
        #   `ultimo_livro`, o MESMO livro que motivou o sinal. O simulador
        #   comprava no preço que acabou de ver — look-ahead no teste de
        #   execução, enquanto o relatório imprimia "latência 50 ms".
        #
        #   Guardamos os últimos `latencia_livro_idx + 1` livros. O fill usa o
        #   mais ANTIGO da janela, que é o livro que existia quando a ordem
        #   teria chegado ao mercado.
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
                # Mesmo mid = o A9 não mudaria de estado. Chamar `ao_livro`
                # de novo seria recomputar zigzag e zonas para descartar.
                #
                # MAS COM POSIÇÃO ABERTA O PASSO ACONTECE (04/12/2026 — E3)
                #   `ao_livro` é o único caminho que chama `passo()`, e é
                #   `passo()` quem avalia stop e alvo. Pular o evento com o
                #   mid repetido significava NÃO TESTAR A SAÍDA — enquanto o
                #   live (`sessao.py::passo`) roda `_gerencia(mid)` em todo
                #   passo, com o mid parado ou não.
                #
                #   Medido em `sessao.py`: o filtro por mid lá condiciona só
                #   o `_recalcula()` (o caro). A avaliação de saída fica
                #   fora do `if`. O replay tem de fazer o mesmo.
                #
                #   A economia continua quando ela é segura: sem posição
                #   aberta não há stop a avaliar, e o descarte é legítimo.
                if (self.so_mid_distinto and ev.mid == ultimo_mid_chamado
                        and posicao is None):
                    intencao = None
                else:
                    ultimo_mid_chamado = ev.mid
                    intencao = estrategia.ao_livro(ev)

            # Saída por INÉRCIA (hipótese H-2026-11-19): a estratégia pode
            # pedir o fechamento porque a média curta virou contra. Fica aqui,
            # no runner, porque só ele sabe que existe posição aberta — e o
            # fechamento passa pelo MESMO `executa_mercado` (custo, fila,
            # latência), nunca por um atalho a preço de tela.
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
                # LIVRO DEFASADO (E4): o mais antigo da janela, não o
                # corrente. Com `latencia_livro_idx=1` isso é o livro
                # anterior ao sinal — a ordem chega ao mercado um evento
                # depois de ser decidida, como na vida real.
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
        """Stop teórico em pontos: a distância que define 1 R."""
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
