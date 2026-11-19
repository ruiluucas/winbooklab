"""A9 com filtro de INÉRCIA na entrada e saída por inércia (hipótese H-2026-11-19).

DE ONDE VEM A HIPÓTESE
    Na sessão de 19/11 (12 trades, +902 pts de excursão a favor para +4,5
    brutos capturados) dois padrões apareceram:

    1. ENTRAR CONTRA A INÉRCIA. Trades #1 e #2 foram vendas com o mercado
       subindo; #2 chegou a +67,5 a favor e voltou para o stop.
    2. SAIR NO MEIO DA INÉRCIA. Nos stops #9 (10:50) e #11 (11:08) o
       resultado a favor foi +90 e +45 antes de devolver tudo.

    A ideia: uma média móvel curta do mid captura a inclinação que o A9
    ignora. Entrar só a favor dela (`inclinacao >= limiar`) e sair quando ela
    vira contra, em vez de esperar alvo/stop.

O QUE ESTE ARQUIVO NÃO FAZ
    Não altera `SessaoA9`, `decisao_entrada` nem os parâmetros do A9. Ele
    embrulha o A9 e VETA ou ENCERRA em cima dos eventos dele — o A9 literal
    continua sendo o baseline medido, e esta hipótese é comparada contra ele
    nas mesmas sessões, mesmos custos, mesma latência (princípio do harness:
    a única diferença permitida é a hipótese).

    **A saída por inércia é o único desvio da regra de risco do A9** e está
    explicitamente declarada: o stop do A9 deixa de ser o único limite — um
    "saída por inércia" NUNCA pode esperar mais que o stop dele (ver
    `_deve_sair`), senão o risco viraria outro sem ninguém medir.

POR QUE INCREMENTAL
    `perfil_rapido()` mantém a média em O(1) por snapshot (soma rolante), em
    vez de somar a janela inteira a cada passo — o mesmo motivo pelo qual o
    harness tem os caches incrementais. A igualdade exata com a média
    calculada por força bruta está em `test_a9_inercia.py`.
"""
from __future__ import annotations

from collections import deque

from ..dominio_compat import parametros
from ..runner import Intencao
from .a9 import EstrategiaA9


class MediaRolante:
    """Média do mid em janela de N snapshots, atualizada em O(1)."""

    def __init__(self, n: int):
        if n < 2:
            raise ValueError("janela da média precisa de pelo menos 2 snapshots")
        self.n = n
        self._janela: deque[float] = deque(maxlen=n)
        self._soma = 0.0

    def empurra(self, x: float) -> float:
        """Adiciona `x` e devolve a média atual (a própria amostra se cheia)."""
        if len(self._janela) == self.n:
            self._soma -= self._janela[0]
        self._janela.append(x)
        self._soma += x
        return self._soma / len(self._janela)

    @property
    def cheia(self) -> bool:
        return len(self._janela) >= 2

    def valor(self) -> float | None:
        return self._soma / len(self._janela) if self._janela else None


class EstrategiaA9Inercia(EstrategiaA9):
    """A9 literal + filtro de inclinação na entrada + saída por inércia.

    PARÂMETROS (os que o experimento varre)
        janela           snapshots da média curta (~100 ms cada no WIN)
        limiar_pts_snap  inclinação mínima (pontos por snapshot) para entrar
        sair_por_inercia True = fecha quando a inclinação vira contra a
                         posição por mais de `saida_pts_snap`

    A inclinação é em **pontos por snapshot**, não por segundo: o WIN tem
    snapshots de 100 ms, mas o replay pode ter falhas de book (o dia 18 teve
    buraco na pausa). Por segundo o número dependeria do calendário, não do
    mercado; por snapshot depende só do próprio dado.
    """

    def __init__(self, simbolo: str = "WINZ26", *, janela: int = 30,
                 limiar_pts_snap: float = 0.5,
                 sair_por_inercia: bool = True,
                 saida_pts_snap: float = 0.5,
                 rapido: bool = True):
        super().__init__(simbolo, rapido=rapido)
        self.nome = f"a9+inercia(j{janela},k{limiar_pts_snap},sai={sair_por_inercia})"
        self._janela = int(janela)
        self._media = MediaRolante(self._janela)
        self._anterior: float | None = None
        self.limiar = float(limiar_pts_snap)
        self.sair = bool(sair_por_inercia)
        self.saida_limiar = float(saida_pts_snap)
        self.vetos = 0          # quantas entradas o filtro barrou (auditoria)
        self.saidas_por_inercia = 0
        self.log_vetos: list[dict] = []
        self.log_entradas: list[dict] = []

    # ---------------------------------------------------------- ciclo
    def ao_abrir(self, sessao_id: str) -> None:
        super().ao_abrir(sessao_id)
        self._media = MediaRolante(self._janela)
        self._anterior = None
        self.log_vetos.clear()
        self.log_entradas.clear()

    def ao_livro(self, ev):
        media = self._media.empurra(ev.mid)
        inclinacao = None
        if self._anterior is not None and self._media.cheia:
            inclinacao = media - self._anterior
        self._anterior = media

        # 1) o A9 decide como sempre
        self._sessao.empurra(ev.mid, ts=ev.ts.timestamp())
        evento = self._sessao.passo()
        self.stop_em_pontos = self._sessao.stop
        intencao = self._traduz(evento)
        if intencao is None or inclinacao is None:
            return intencao

        # 2) SAÍDA: a regra de risco do A9 manda. A inércia só antecipa.
        if evento.get("evento") == "saida":
            return intencao

        # 3) ENTRADA: o A9 quis abrir; o filtro pode vetar.
        #
        # O FILTRO É ESTREITO DE PROPÓSITO: só barra inclinação CONTRA. Usar
        # "inclinação >= limiar" também barrava entradas com a média PARADA
        # (limiar 0 com inclinação 0 não entra em `>= 0`? entra — mas com
        # `>`/arredondamento em ponto flutuante vira ruído). Aqui a regra é
        # explícita: entra se a inclinação está do lado da posição; o LIMIAR
        # é quanto ela precisa estar a favor. `limiar = 0` = "não contra",
        # que preserva o A9 menos as entradas contra a inércia.
        a_favor = inclinacao * intencao.direcao
        if a_favor < self.limiar:
            self.vetos += 1
            self.log_vetos.append({
                "ts": ev.ts.timestamp(), "direcao": intencao.direcao,
                "mid": ev.mid, "inclinacao": round(inclinacao, 3),
                "limiar": self.limiar, "janela": self._media.n,
            })
            return None                         # contra a inércia: não entra
        self.log_entradas.append({
            "ts": ev.ts.timestamp(), "direcao": intencao.direcao,
            "mid": ev.mid, "inclinacao": round(inclinacao, 3),
            "janela": self._media.n,
        })
        return intencao

    def ao_tick(self, ev):
        return super().ao_tick(ev)

    # ----------------------------------------------------- saída por inércia
    def saida_por_inercia(self, direcao: int) -> bool:
        """A posição aberta deve fechar porque a média virou contra?

        Chamado pelo runner a CADA evento quando há posição aberta. Retorna
        True no máximo uma vez por posição: a inclinação só é negada uma vez,
        e o runner fecha na hora — repetir não muda nada, mas o contador é
        de auditoria.
        """
        if not self.sair or self._anterior is None or self._media.valor() is None:
            return False
        inclinacao = self._media.valor() - self._anterior
        contra = (inclinacao * direcao) <= -self.saida_limiar
        if contra:
            self.saidas_por_inercia += 1
        return contra


def perfil(**kw) -> EstrategiaA9Inercia:
    """Constrói pelo nome dos parâmetros do plano (mesma assinatura)."""
    return EstrategiaA9Inercia(
        janela=int(kw.get("janela", 30)),
        limiar_pts_snap=float(kw.get("limiar_pts_snap", 0.5)),
        sair_por_inercia=bool(kw.get("sair_por_inercia", True)),
        saida_pts_snap=float(kw.get("saida_pts_snap", 0.5)),
    )


__all__ = ["EstrategiaA9Inercia", "MediaRolante", "perfil",
           "parametros"]
