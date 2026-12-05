"""Recuperação de fita no BOOT: o furo que morria com o processo.

POR QUE ESTE ARQUIVO EXISTE (05/12/2026)
    `CursorDeRecuperacao.ultimo_coberto_s` vive no MÓDULO do coletor, então
    sobrevive a `fechar()/reabrir()` da ponta — mas não sobrevive ao
    PROCESSO. Um SIGKILL (OOM, reboot, `docker kill`) levava a memória, e no
    boot seguinte o cursor valia 0.

    `planejar()` lê 0 como "começo de sessão, sem referência" e não recupera
    nada. Isso está certo para a primeira execução e ERRADO para um boot após
    queda: o furo entre a última linha gravada e a abertura ficava órfão,
    embora o MT5 o reenviasse de graça por `from_epoch_s`.

    Janela exposta ao SIGKILL, medida: até 0,3 s (estado.ticks 0,2 s +
    lote_seg 0,1 s). Pequena — mas recuperável, e recuperar era escolha.

O QUE ESTES TESTES PROVAM
    1. O cursor pós-boot ADOTA o ponto gravado no banco.
    2. Boot sem registro (`None`) NÃO semeia — primeira execução não tem furo.
    3. Registro no FUTURO é ignorado (senão o coletor acharia tudo coberto).
    4. Registro velho demais (> janela) não é semeado sozinho.
    5. A gravação é por SEGUNDO, não por lote (senão 72 mil writes/dia).
    6. Falha de escrita não anda o cursor — a próxima tentativa usa o mesmo.

O QUE NÃO PROVAM
    Que o MT5 entrega o intervalo pedido. Isso depende do terminal aberto e
    já é coberto por `test_recuperacao_fita.py` com a ponte falsa.
"""

from __future__ import annotations

import pytest

from winbookcore.adaptadores import coletor as mod
from winbookcore.dominio.recuperacao_fita import CursorDeRecuperacao


class CoberturaFalsa:
    """Dublê de `PersistenciaDeCobertura` com o banco em memória."""

    def __init__(self, valor=None, quebra_escrita=False, quebra_leitura=False):
        self.valor = valor
        self.gravacoes: list[int] = []
        self.quebra_escrita = quebra_escrita
        self.quebra_leitura = quebra_leitura

    def ler_cobertura(self, symbol):
        if self.quebra_leitura:
            raise ConnectionError("banco fora")
        return self.valor

    def gravar_cobertura(self, symbol, ultimo_s):
        if self.quebra_escrita:
            raise ConnectionError("banco fora")
        self.valor = ultimo_s
        self.gravacoes.append(ultimo_s)


@pytest.fixture(autouse=True)
def cursor_limpo():
    """Cada teste começa com o cursor do módulo zerado, como num processo novo."""
    mod.zerar_recuperacao_para_teste()
    yield
    mod.zerar_recuperacao_para_teste()


# --------------------------------------------------------------- semear


def test_boot_adota_o_ponto_gravado():
    """O caso principal: morreu às 11:32:09, volta às 11:32:41 (32 s de furo)."""
    agora = 1_796_383_200
    semear = agora - 32
    cobertura = CoberturaFalsa(valor=semear)

    resultado = mod.semear_cobertura(cobertura, "WINZ26", agora)

    assert resultado == semear
    assert mod.cursor_de_recuperacao().ultimo_coberto_s == semear, (
        "o cursor nao adotou o ponto do banco — o furo segue orfao, que e o "
        "defeito que este arquivo existe para impedir")

    # E o plano a partir dele cobre exatamente o que faltou.
    #   31, não 32: `semear` é o último segundo COBERTO, e `planejar` começa
    #   em `semear + 1`. Contar 32 pediria de novo o segundo já coberto.
    plano = mod.cursor_de_recuperacao().planejar(agora)
    assert plano.precisa_pedir
    assert sum(i.duracao_s for i in plano.intervalos) == 31


def test_boot_sem_registro_nao_semeia():
    """Primeira execução: não há furo, o presente começa agora."""
    assert mod.semear_cobertura(CoberturaFalsa(valor=None), "WINZ26",
                                1_796_383_200) is None
    assert mod.cursor_de_recuperacao().ultimo_coberto_s == 0


def test_registro_no_futuro_e_ignorado():
    """Relógio do banco adiantado: semear assim faria tudo parecer coberto."""
    agora = 1_796_383_200
    cobertura = CoberturaFalsa(valor=agora + 10_000)

    assert mod.semear_cobertura(cobertura, "WINZ26", agora) is None
    assert mod.cursor_de_recuperacao().ultimo_coberto_s == 0, (
        "cursor no futuro: `planejar()` calcularia intervalo negativo e o "
        "coletor nunca mais recuperaria nada")


def test_registro_velho_demais_nao_e_recuperado_sozinho():
    """Acima da janela, o MT5 pode ter rotacionado: não vale pedir."""
    agora = 1_796_383_200
    cobertura = CoberturaFalsa(valor=agora - 7_200)   # 2 h atrás

    assert mod.semear_cobertura(cobertura, "WINZ26", agora,
                                janela_max_s=3600) is None
    assert mod.cursor_de_recuperacao().ultimo_coberto_s == 0


def test_leitura_que_falha_nao_derruba_o_boot():
    """Banco fora: perder a recuperação é ruim, não subir é pior."""
    assert mod.semear_cobertura(CoberturaFalsa(quebra_leitura=True),
                                "WINZ26", 1_796_383_200) is None


# ------------------------------------------------------------ persistir


def test_grava_uma_vez_por_segundo_nao_por_lote():
    """20 lotes no mesmo segundo = 1 write. 72 mil writes/dia seria absurdo."""
    c = CursorDeRecuperacao()
    escritas = []
    for _ in range(20):
        c.marcar_coberto(1_796_383_200)
        v = c.a_persistir()
        if v is not None:
            escritas.append(v)
            c.marcou_persistido(v)

    assert escritas == [1_796_383_200], f"gravou {len(escritas)}x no mesmo segundo"

    # Segundo seguinte: grava de novo.
    c.marcar_coberto(1_796_383_201)
    assert c.a_persistir() == 1_796_383_201


def test_falha_de_escrita_nao_anda_o_cursor():
    """Se o banco recusa, a próxima volta tenta o MESMO valor."""
    c = CursorDeRecuperacao()
    c.marcar_coberto(1_796_383_200)

    falhou = c.a_persistir()
    assert falhou == 1_796_383_200
    # simulando o except: NÃO chama marcou_persistido

    assert c.a_persistir() == 1_796_383_200, (
        "depois de uma falha o cursor andou — o valor daquele segundo nunca "
        "seria gravado, e no proximo boot o furo comecaria um segundo antes")


def test_semear_nao_regrava_o_que_veio_do_banco():
    """O que já está no banco não precisa ser reescrito no primeiro lote."""
    c = CursorDeRecuperacao()
    c.semear(1_796_383_200)
    assert c.a_persistir() is None, (
        "todo boot reescreveria a mesma linha antes do primeiro segundo novo")


def test_semear_nunca_recua():
    """Semear com valor menor re-pediria intervalo já coberto (duplicata)."""
    c = CursorDeRecuperacao()
    c.semear(1_796_383_500)
    c.semear(1_796_383_200)          # valor velho, linha antiga do banco
    assert c.ultimo_coberto_s == 1_796_383_500
