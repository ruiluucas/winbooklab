"""Barreira de sessão no caminho quente — antes do estado, antes do banco.

POR QUE ANTES DE `aplicar_tick`, E NÃO NO GRAVADOR (FASE 0, 09/12/2026)
    A política de sessão tem de valer em DOIS pontos independentes:

      1. aqui, antes de o dado entrar no estado (`aplicar_tick`,
         `aplicar_snapshot`) — impede que tick de lapso contamine POC, VWAP,
         min/max de janela e qualquer cálculo de pesquisa;
      2. no gravador, antes do COPY — impede que chegue ao banco mesmo se
         a barreira 1 for desativada por configuração.

    Duas barreiras com a MESMA função é o que o plano exige: uma só é um
    ponto de falha que alguém remove "para medir".

POR QUE AQUI E NÃO NO GRAVADOR SÓ
    Medido: o estado é alimentado por `aplicar_tick`, e a pesquisa lê o
    BANCO. Se o filtro fosse só na saída, o dado sujo já teria contaminado
    o estado em memória do dia corrente — e o replay ao vivo divergiria do
    replay do banco.

CUSTO
    Uma comparação de data e duas de hora por evento. Medido no teste:
    desprezível contra o poll de 100 ms.
"""
from __future__ import annotations

import datetime as dt
import os

from winbookcore.dominio import calendario_sessao as C

#: `WBL_FILTRO_SESSAO=aberto` desliga a barreira por VARIÁVEL DE AMBIENTE.
#:
#: Só para teste de integração que sobe o core em SUBPROCESSO (onde o
#: conftest não alcança) e para reprocessar captura antiga. Em produção a
#: variável não existe e a barreira vale sempre.
#:
#: O nome é explícito de propósito: "aberto" tem de ser lido, não inferido.
VAR_ABERTA = "WBL_FILTRO_SESSAO"


def _aberto_por_ambiente() -> bool:
    return os.getenv(VAR_ABERTA, "").strip().lower() in ("aberto", "open", "1")


class FiltroDeSessao:
    """Decide se um instante entra. Guarda contadores para o laudo.

    Os contadores importam: "quantos eventos foram descartados por estarem
    fora da sessão" é o número que diz se o filtro está fazendo falta ou se
    está comendo dado bom.
    """

    def __init__(self, abre: dt.time | None = None,
                 fecha: dt.time | None = None,
                 *, sempre_aceita: bool = False) -> None:
        self.abre = abre
        self.fecha = fecha
        #: Escape explícito para TESTE de componentes que não tratam de
        #: sessão (coletor, thread, shutdown). Em produção é sempre False.
        #:
        #: POR QUE EXISTE: os testes de coletor rodam em horário real. Às
        #: 19:24 o filtro correto descarta tudo e 13 testes falham por um
        #: motivo que não é o deles. A alternativa — fixar a data em cada
        #: teste — esconderia o fato de que o filtro está certo; aqui ele
        #: continua existindo e sendo testado em test_calendario_sessao.
        self.sempre_aceita = sempre_aceita or _aberto_por_ambiente()
        self.descartados_por_estado: dict[str, int] = {}
        self.aceitos = 0
        #: Último motivo de descarte — o painel mostra qual foi.
        self.ultimo_motivo: str = ""

    def aceita(self, quando: dt.datetime) -> bool:
        if self.sempre_aceita:
            self.aceitos += 1
            self.ultimo_motivo = "filtro aberto (teste)"
            return True
        ok, motivo = C.deve_gravar(quando, abre_ponte=self.abre,
                                   fecha_ponte=self.fecha)
        self.ultimo_motivo = motivo
        if ok:
            self.aceitos += 1
            return True
        # Chave pelo estado (prefixo do motivo), não pela mensagem inteira:
        # o dicionário ficaria com uma entrada por instante.
        chave = motivo.split("(")[-1].split(")")[0] if "(" in motivo else "outro"
        self.descartados_por_estado[chave] = (
            self.descartados_por_estado.get(chave, 0) + 1)
        return False

    def resumo(self) -> dict:
        """Para o laudo de integridade."""
        return {
            "aceitos": self.aceitos,
            "descartados": sum(self.descartados_por_estado.values()),
            "por_estado": dict(self.descartados_por_estado),
            "ultimo_motivo": self.ultimo_motivo,
        }


__all__ = ["FiltroDeSessao"]
