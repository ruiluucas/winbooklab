"""Porta da estratégia — o contrato que a captura enxerga.

O PROBLEMA QUE ELE RESOLVE (FASE 0, 09/12/2026 — P1 de arquitetura)
    `ColetarSnapshot` chamava a interface LEGADA da `SessaoA9`:
    `empurra_tick`, `empurra_snapshot`, `repoe_agressao`, `zera_dia`
    (coletar_snapshot.py:225,286,303,401).

    Consequência medida: a `EstrategiaNula` teve de REIMPLEMENTAR dois
    contratos ao mesmo tempo, e derrubou o `wbl-core` TRÊS VEZES no boot:
        AttributeError: 'EstrategiaNula' object has no attribute 'ponte'
        TypeError: 'bool' object is not callable   (ja_tem_dia)
        TypeError: 'str' object is not callable    (estado)
    Nenhuma das três apareceu em teste, porque o teste exercitava o
    coletor, e o coletor só chamava método de dado.

O QUE ESTA PORTA É
    Um `Protocol` com as **quatro** coisas que o host realmente precisa:

        NOME       O QUE O HOST FAZ
        porta()    recebe tick e snapshot (dados)
        passo()    pergunta a decisão (a única chamada que decide algo)
        estado()   lê o retrato para publicar no WS
        zera_dia() reinicia a sessão

    O host NUNCA lê nem escreve campo interno da estratégia. Isso é o que
    separa "captura" de "decisão": a captura empurra dado; quem decide é a
    porta.

    `capacidade_execucao` e `nome` são atributos de LEITURA, porque o painel
    os exibe e o wiring os consulta antes de ligar.
"""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class PortaDaEstrategia(Protocol):
    """O que a captura pode fazer com uma estratégia. Nada além disto."""

    #: Identificador legível: "a9", "nula", "fluxo_estrutural".
    nome: str

    #: `True` = esta estratégia pode emitir ordem real. `False` = não pode.
    #: `None` = não sei (a checagem falhou) — que NÃO é permissão.
    capacidade_execucao: bool | None

    def on_tick(self, ts: float, preco: float, volume: float,
                lado: int) -> None:
        """Um negócio da fita. `lado`: +1 compra, -1 venda, 0 indefinido."""
        ...

    def on_snapshot(self, snap: Any) -> None:
        """Um retrato do livro L2."""
        ...

    def passo(self) -> dict | None:
        """A ÚNICA chamada que decide. `None` = não há intenção.

        Manter "decidir" separado de "receber dado" é o que permite medir a
        captura sem a estratégia: em coleta pura, `passo()` devolve `None`
        sempre e o resultado é idêntico ao de não haver estratégia.
        """
        ...

    def estado(self) -> dict:
        """Retrato para o WebSocket. **Método**, não atributo.

        Era atributo `str` na primeira versão da `EstrategiaNula` e o boot
        morreu com `TypeError: 'str' object is not callable` em
        `wiring.snapshot_estado`. O teste que trava isso verifica
        `callable`, não `hasattr`.
        """
        ...

    def zera_dia(self) -> None:
        """Novo pregão: nenhum estado atravessa a sessão."""
        ...


def satisfaz(objeto: Any) -> tuple[bool, list[str]]:
    """`(ok, problemas)` — diagnóstico legível do contrato.

    Usado no boot e no teste: quando algo falta, a mensagem diz QUAL nome e
    se era esperado método ou atributo. Um `isinstance` sozinho devolve
    só "não", e a depuração vira tentativa e erro (foram 3 boots).
    """
    problemas: list[str] = []

    for nome in ("nome",):
        if not hasattr(objeto, nome):
            problemas.append(f"atributo ausente: {nome}")
    if not hasattr(objeto, "capacidade_execucao"):
        problemas.append("atributo ausente: capacidade_execucao")

    # MÉTODOS: `callable` é a verificação certa. `hasattr` aprova um
    # atributo `True` onde o chamador faz `s.ja_tem_dia()`.
    for nome in ("on_tick", "on_snapshot", "passo", "estado", "zera_dia"):
        if not callable(getattr(objeto, nome, None)):
            encontrado = type(getattr(objeto, nome, None)).__name__ \
                if hasattr(objeto, nome) else "ausente"
            problemas.append(
                f"método ausente ou não-chamável: {nome} (é {encontrado})")

    return (not problemas, problemas)


__all__ = ["PortaDaEstrategia", "satisfaz"]
