"""O A9 como estratégia de baseline no harness.

POR QUE REUSAR A REGRA REAL E NÃO REIMPLEMENTAR
    O A9 é a baseline justamente porque é o código que roda em produção. Se o
    harness usasse uma cópia, o alpha medido seria de outra coisa. Aqui usamos
    `SessaoA9` — a mesma classe do `core` — e só traduzimos evento do replay
    para o que ela espera.

O QUE ESTE ADAPTADOR NÃO FAZ
    Não interpreta book, não recalcula zona, não decide entrada. Toda a regra
    vem de `SessaoA9.passo()`. Qualquer "melhoria" colocada aqui seria uma
    segunda estratégia disfarçada de adaptador — e o resultado medido não
    seria o A9.

DETALHE DE FIDELIDADE: AGRESSÃO
    `SessaoA9.empurra_tick(ts, lado)` recebe `lado` sem volume; a agressão é
    contada em NEGÓCIOS, não em contratos. Mantemos assim porque é o que o
    A9 medido faz (`AGRESSAO_MIN = 50` conta ticks na janela). Mudar a
    unidade aqui mudaria a estratégia sem ninguém perceber.
"""
from __future__ import annotations

from ..dominio_compat import SessaoA9, a9 as a9_core, exigir_core, parametros
from ..desvio_incremental import DesvioIncremental
from ..zigzag_incremental import ZigzagIncremental
from ..zonas_incremental import ZonasIncrementais
from ..runner import Intencao


class EstrategiaA9:
    """Adapta `SessaoA9` ao protocolo `Estrategia` do runner.

    MODO RÁPIDO (`rapido=True`)
        `SessaoA9._recalcula()` é quadrático no tamanho da janela: a cada novo
        mid ele refaz `zonas_de` (o caro, 3,6x o zigzag) e `zigzag` sobre todo
        o `mids_dia`. Medido no dia 18: 5 ms/passo no meio do dia, ~10 ms no
        fim, 28 mil mids distintos -> ~2m30 por sessão.

        O modo rápido substitui esses dois cálculos pelos equivalentes
        incrementais (`zonas_incremental`, `zigzag_incremental`), provados
        EXATAMENTE iguais por teste. O resto da sessão — `decisao_entrada`,
        percentis, gestão de posição, custo — é a mesma `SessaoA9`.

        A verificação de equivalência ponta a ponta (mesmos trades com e sem
        o modo rápido) está em `testes/test_a9_equivalencia.py`.
    """

    nome = "a9"

    def __init__(self, simbolo: str = "WINZ26", rapido: bool = True):
        exigir_core()
        self.simbolo = simbolo
        self.rapido = rapido
        self._mid_pendente: float | None = None
        self.stop_em_pontos: float | None = None
        self._zig = ZigzagIncremental() if rapido else None
        self._zon = ZonasIncrementais() if rapido else None
        self._sd = DesvioIncremental() if rapido else None
        self._sessao = self._nova_sessao()

    def _nova_sessao(self):
        s = SessaoA9(self.simbolo, modo="paper")
        s.ligar("paper")
        if self.rapido:
            # SUBSTITUI o método na INSTÂNCIA (bind), em vez de recalcular por
            # fora. `SessaoA9.passo()` chama `self._recalcula()` internamente;
            # um recálculo incremental acrescentado no adaptador deixava o
            # quadrático rodando de qualquer jeito. Medido: 25 s dentro de
            # `passo()` contra 0,63 s dos caches incrementais.
            #
            # O contrato continua sendo o teste de equivalência ponta a ponta
            # (`testes/test_a9_equivalencia.py`): a SEQUÊNCIA DE TRADES tem
            # de bater exatamente.
            s._recalcula = self._recalcula_incremental
        return s

    # ------------------------------------------------------- fronteira
    def ao_abrir(self, sessao_id: str) -> None:
        """Sessão nova = estado novo.

        Carregar as janelas de ontem para hoje seria lookahead de sessão: as
        zonas e o zigzag do A9 usam `mids_dia`, e um dia de velho no deque
        mudaria as zonas de hoje. Exceção deliberada: nada de aquecimento
        entre dias no backtest.
        """
        self._mid_pendente = None
        self.stop_em_pontos = None
        if self._zig is not None:
            self._zig.reinicia()
            self._zon.reinicia()
            self._sd.reinicia()
        self._sessao = self._nova_sessao()

    def ao_fechar(self, sessao_id: str) -> None:
        self._sessao.parar()

    def ao_livro(self, ev):
        self._sessao.empurra(ev.mid, ts=ev.ts.timestamp())
        evento = self._sessao.passo()
        self.stop_em_pontos = self._sessao.stop
        return self._traduz(evento)

    def _recalcula_incremental(self) -> None:
        """Faz o mesmo de `SessaoA9._recalcula`, com os caches incrementais.

        DEVE espelhar `aplicacao/sessao.py::_recalcula` — mesmas janelas,
        mesmos percentis, mesmo `sigma`. Se lá mudar, aqui muda junto; o
        teste de equivalência flagra a divergência.
        """
        s = self._sessao
        # DEQUE direto, sem `list()`: copiar a janela crescente a cada passo
        # é O(n) por chamada e domina o custo (medido). Os caches aceitam
        # sequência indexável, e o deque é.
        janela = s.mids_dia
        s.zonas = self._zon.amostra(janela)
        s.pernadas = self._zig.amostra(janela)
        if len(s.pernadas) >= parametros.PERNADAS_MIN:
            s.alvo = a9_core.pct(s.pernadas, parametros.ALVO_PCT)
            s.stop = a9_core.pct(s.pernadas, parametros.STOP_PCT)
        else:
            s.alvo = s.stop = None
        # `sigma` é descritor de volatilidade, não sinal (só aparece no dict
        # de estado). Calculado para o estado do A9 ficar idêntico ao do modo
        # lento — se um dia virar sinal, a equivalência já cobre.
        s.sigma = self._sd.amostra(janela)

    def ao_tick(self, ev):
        self._sessao.empurra_tick(ev.ts.timestamp(), ev.lado)
        return None

    # ----------------------------------------------------------- saída
    def _traduz(self, evento) -> Intencao | None:
        """Evento do A9 -> intenção do runner.

        `entrada` abre (+1 compra / -1 venda). `saida` fecha (direção oposta
        à posição). O A9 só produz `saida` com posição aberta e `entrada` sem
        posição, então o runner nunca vê intenção contraditória.
        """
        if not evento:
            return None
        etapa = evento.get("evento")
        if etapa == "entrada":
            d = int(evento.get("direcao") or 0)
            return Intencao(direcao=d, qtd=1, motivo="a9:entrada") if d else None
        if etapa == "saida":
            d = int(evento.get("direcao") or 0)
            motivo = str(evento.get("motivo") or "")
            return Intencao(direcao=-d, qtd=1,
                            motivo=f"a9:saida:{motivo}" if motivo else "a9:saida") if d else None
        return None


def _desvio(mids) -> float | None:
    """Cópia de `aplicacao/sessao._desvio` (função privada do core)."""
    n = len(mids)
    if n < 2:
        return None
    s = 0.0
    for m in mids:
        s += m
    media = s / n
    acc = 0.0
    for m in mids:
        d = m - media
        acc += d * d
    return (acc / n) ** 0.5


__all__ = ["EstrategiaA9"]
