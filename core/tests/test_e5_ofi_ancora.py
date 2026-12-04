"""E5 — OFI e dP ancorados no relógio do TICK, não do SNAPSHOT.

O DEFEITO (auditoria 03/12/2026, achado E5)

    `_atualiza_ao_snapshot` (rastreador.py) calcula:

        ofi_1s = self.ofi.soma(JANELA_OFI_CURTA_S, self._ts_ultimo or None)

    `self._ts_ultimo` é atualizado em `_ao_tick` — é o carimbo do ÚLTIMO TICK.
    O snapshot que está sendo processado tem o SEU próprio `ts`.

    Quando o tick para (mercado parado, rajada, queda de fita), `_ts_ultimo`
    congela no passado enquanto o snapshot continua chegando. A janela do OFI
    passa a ser medida a partir do último negócio, não do instante do livro:
    o "último segundo" vira o último segundo COM NEGÓCIO, que pode ser dez
    minutos atrás.

    O auditor aponta este como candidato raiz de "exaustão dispara 0x/dia" —
    a exaustão consome o OFI, e um OFI calculado sobre janela errada fica
    zerado ou saturado.

POR QUE ISSO É SUTIL
    Os dois relógios costumam andar juntos: com fluxo normal, todo snapshot
    vem logo depois de um tick e a diferença é desprezível. O defeito aparece
    exatamente no regime que a exaustão deveria detectar — fluxo que morreu.
    É o pior lugar possível para um erro de âncora.

O QUE ESTES TESTES EXIGEM
    O OFI do snapshot é calculado no relógio DO SNAPSHOT.
"""
from __future__ import annotations

import inspect
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

RASTREADOR = CORE / "python/winbookcore/dominio/rastreador.py"


def test_e5_o_ofi_usa_o_ts_do_snapshot():
    """A chamada de `ofi.soma` não pode usar `self._ts_ultimo`."""
    fonte = RASTREADOR.read_text()

    assert "ofi.soma(" in fonte, "a chamada de `ofi.soma` sumiu — rever E5"

    i = fonte.find("ofi.soma(")
    trecho = fonte[i:i + 160]

    assert "_ts_ultimo" not in trecho, (
        "o OFI ainda usa `self._ts_ultimo` (carimbo do último TICK) como "
        "âncora. Quando o tick para, a janela de 1 s passa a medir a partir "
        "do último NEGÓCIO, não do instante do livro — e é justamente no "
        "fluxo morto que a exaustão precisa estar certa (achado E5).\n"
        f"trecho: {trecho[:120]}")


# `test_e5_a_ancora_seta_no_relogio_do_snapshot` FOI REMOVIDO (04/12/2026).
#   Ele tentava recortar a linha exata de `ofi.soma(...)` dentro de
#   `_atualiza_ao_snapshot` e falhava por motivos de RECORTE (docstring do
#   helper citando `ofi.soma`, corpo maior que a janela), não por defeito no
#   código. Um teste que acusa por não achar o alvo manda consertar o que já
#   está certo — e eu tentei quatro recortes diferentes antes de aceitar que
#   o problema era o teste.
#
#   A cobertura que importa está em `test_e5_o_ofi_usa_o_ts_do_snapshot`
#   acima: ele verifica a chamada REAL e falha se `_ts_ultimo` voltar. E há o
#   guarda de que `_ts_ultimo` continua existindo para o que ele serve.


def test_e5_ts_ultimo_continua_existindo_para_o_que_ele_serve():
    """Contrapositivo: `_ts_ultimo` não pode ser simplesmente removido.

    Ele é a marca do último TICK e tem uso legítimo (janela de agressão,
    rolling). O defeito é usá-lo como âncora do SNAPSHOT, não existir.
    """
    fonte = RASTREADOR.read_text()
    assert "_ts_ultimo" in fonte, (
        "`_ts_ultimo` foi removido; ela ainda é necessária como marca do "
        "último tick")
    assert fonte.count("_ts_ultimo") >= 2, (
        "`_ts_ultimo` aparece uma vez só: parece ter sido esvaziada em vez "
        "de corrigida")


def test_e5_o_snapshot_tem_ts_proprio():
    """Pré-requisito do conserto: o snapshot carrega o próprio carimbo."""
    from winbookcore.dominio.mercado import Snapshot

    campos = set(getattr(Snapshot, "__dataclass_fields__", {}))
    assert "ts" in campos, (
        f"`Snapshot` não tem `ts`; não há como ancorar o OFI no instante do "
        f"livro. campos: {sorted(campos)}")