"""Execução parcial: o que a corretora fez de fato, não o que foi pedido.

POR QUE ESTE MÓDULO EXISTE (02/12/2026 — P0.2)
    `ResultadoOrdem.confirmada` olha só `preco_exec`. Uma ordem de 5 que
    executou 2 passa como confirmada, e a posição virtual assume 5. A partir
    daí:

      - o stop protege 5 contratos quando há 2: 60% da proteção é ficção
      - o alvo espera 5: o motor nunca o considera atingido
      - o P&L é calculado sobre volume que não existe

    Este é o caso que o documento de revisao destacou: "a posicao virtual deve
    assumir 2 contratos, e nao 5".

DUAS CONSEQUÊNCIAS DISTINTAS

  A. EXECUTOU MENOS QUE O PEDIDO (parcial)
     A posição existe, menor. Adotar o volume REAL e reancorar alvo/stop nele.
     NÃO reenviar o restante automaticamente: o que sobrou pode ser
     preenchido depois pelo broker, e reenviar duplicaria.

  B. NÃO EXECUTOU NADA (volume 0)
     Nenhuma posição. É falha, mas não é exceção: desfaz o estado virtual.

  C. EXECUTOU MAIS QUE O PEDIDO (impossível em mercado, mas não em erro de
     broker/leitura). Não adotar em silêncio: sinaliza INDETERMINADO para o
     operador. Volume acima do pedido é exposição que ninguém escolheu.

ESCOPO HONESTO
    Hoje `VOLUME_POR_TRADE = 1`, então volume parcial só aparece como 0 (nada)
    ou 1 (tudo). O tratamento completo importa porque (a) o valor pode subir e
    (b) mesmo com 1, o resultado 0 precisa ser distinguido de "não executei
    porque falhou" — os dois desfazem, mas o registro e o alerta diferem.
"""
from __future__ import annotations

from dataclasses import dataclass

#: Tolerância de comparação de volume. Contratos no WIN são inteiros, mas o
#: MT5 devolve float; 1e-9 evita classificar 1.0 como "maior que 1".
_EPS = 1e-9

TUDO = "tudo"
PARCIAL = "parcial"
NADA = "nada"
EXCESSO = "excesso"
DESCONHECIDO = "desconhecido"


@dataclass(frozen=True)
class Execucao:
    """O que aconteceu com o volume pedido. `tipo` é sempre um dos acima."""

    tipo: str
    pedido: float
    executado: float | None
    preco: float | None
    motivo: str = ""

    @property
    def adotar_volume(self) -> float | None:
        """Volume que a posição virtual deve assumir. `None` = não adotar."""
        if self.tipo in (TUDO, PARCIAL):
            return self.executado
        return None

    @property
    def precisa_atencao(self) -> bool:
        """Casos que o operador têm de saber (não são 'tudo certo')."""
        return self.tipo in (PARCIAL, EXCESSO, DESCONHECIDO)

    def como_dict(self) -> dict:
        return {"tipo": self.tipo, "pedido": self.pedido,
                "executado": self.executado, "preco": self.preco,
                "motivo": self.motivo}


def classifica(pedido: float, volume_exec: float | None,
               preco_exec: float | None) -> Execucao:
    """Classifica o preenchimento. NUNCA assume o planejado.

    `volume_exec is None` significa "o broker não disse" — que é diferente de
    zero. Tratar ausência como zero desfaria uma posição que pode existir;
    tratar como pedido inteiro inventaria exposição. Por isso `DESCONHECIDO`:
    não se adota nada e o operador decide.
    """
    try:
        ped = float(pedido)
    except (TypeError, ValueError):
        return Execucao(DESCONHECIDO, 0.0, None, None,
                        f"volume pedido invalido: {pedido!r}")

    if volume_exec is None:
        return Execucao(DESCONHECIDO, ped, None, preco_exec,
                        "a corretora nao informou o volume executado")

    try:
        exe = float(volume_exec)
    except (TypeError, ValueError):
        return Execucao(DESCONHECIDO, ped, None, preco_exec,
                        f"volume executado invalido: {volume_exec!r}")

    if exe < -_EPS:
        return Execucao(DESCONHECIDO, ped, None, preco_exec,
                        f"volume negativo: {exe}")

    # Preço é exigido para ADOTAR: sem ele não se reancora alvo/stop e o
    # P&L sairia de uma entrada inventada.
    if exe > _EPS and not (preco_exec and preco_exec > 0):
        return Execucao(DESCONHECIDO, ped, exe, preco_exec,
                        "executou volume mas sem preco de preenchimento")

    if exe <= _EPS:
        return Execucao(NADA, ped, 0.0, preco_exec,
                        "a corretora nao executou volume")

    if exe < ped - _EPS:
        return Execucao(
            PARCIAL, ped, exe, preco_exec,
            f"execucao parcial: {exe:g} de {ped:g} — o restante NAO e "
            f"reenviado (pode ser preenchido pelo broker, e reenviar "
            f"duplicaria)")

    if exe > ped + _EPS:
        return Execucao(
            EXCESSO, ped, exe, preco_exec,
            f"executou {exe:g} com {ped:g} pedidos — exposicao acima do "
            f"planejado; nao adotar sem o operador olhar")

    return Execucao(TUDO, ped, exe, preco_exec, "execucao completa")
