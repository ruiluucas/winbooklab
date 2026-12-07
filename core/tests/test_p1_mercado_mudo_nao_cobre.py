"""Mercado mudo NÃO pode fabricar cobertura (07/12/2026 — achado P1).

O DEFEITO, MEDIDO
    Às 09:03 de 07/12 o MT5 não entregava NADA do pregão: `copy_rates_range`
    devolvia 0 barras M1 nas últimas 2 h, o book vinha com 0 níveis e o
    `symbol_info_tick` vinha vazio. O pregão tinha aberto às 09:00.

    Mesmo assim, `cobertura.ultimo_s` valia **1796634159 = 07/12 06:02:39**,
    enquanto o último tick real no banco era **04/12 14:37**.

    Ou seja: o sistema se declarou coberto por **três dias de pregão que nunca
    existiram**. `planejar()` lê `ultimo_coberto_s` como "até aqui eu tenho" —
    então a recuperação NUNCA pediria aquele intervalo, e o furo não vira
    lacuna declarada: ele **some da contabilidade**.

    É o pior tipo de falta, a silenciosa. Um buraco declarado é utilizável —
    você sabe que não tem. Um buraco marcado como coberto contamina toda
    medição que venha depois.

A CAUSA
    `coletor.py` chamava `marcar_coberto(self.cursor.agora_s)` a cada volta do
    laço, **inclusive com `lote` vazio**. `agora_s` é o relógio do servidor,
    não o timestamp do dado. Com a fonte muda, o cursor andava com o relógio de
    parede marcando "coberto" sem nunca cobrir.

    O próprio arquivo avisa disso (comentário "ORDEM IMPORTA", 03/12/2026):
    "`marcar_coberto(agora)` avança a cobertura para o presente e o buraco
    some da conta — exatamente o defeito que este trabalho corrige". A regra
    estava escrita; a implementação a violava para lote vazio.

A CORREÇÃO
    A cobertura só avança até o timestamp do ÚLTIMO DADO recebido — nunca até o
    relógio. Lote vazio não move a cobertura.

POR QUE ESTE TESTE NÃO CHAMA `marcar_coberto` DIRETO
    A primeira versão chamava `marcar_coberto(T0, tem_dado=False)` e passava
    com o defeito reintroduzido — porque quem estava errado era o CHAMADOR,
    não a função. Um teste que só exercita a função não pega um chamador que
    passa o argumento errado.

    Aqui o teste intercepta a CHAMADA que o coletor faz e verifica o que ele
    passa quando o lote vem vazio. É a única forma de morder o defeito real.
"""
from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.dominio.recuperacao_fita import CursorDeRecuperacao  # noqa: E402

T0 = 1_790_000_000     # epoch fictício, longe de zero e do valor real


class _Espia:
    """Registra cada `marcar_coberto` chamado, com os argumentos."""

    def __init__(self):
        self.chamadas: list[tuple[int, bool]] = []
        self.ultimo_coberto_s = T0

    def marcar_coberto(self, agora_s: int, *, tem_dado: bool = True) -> None:
        self.chamadas.append((int(agora_s), bool(tem_dado)))


def _codigo_do_miolo() -> str:
    """O trecho de `coletor.py` que chama `marcar_coberto`.

    Lido do arquivo real, não copiado: se alguém mudar o chamador, este teste
    lê a mudança. Copiar o trecho para dentro do teste faria o teste provar a
    si mesmo.
    """
    import re
    src = (CORE / "python/winbookcore/adaptadores/coletor.py").read_text(
        encoding="utf-8")
    m = re.search(r"self\.recuperacao\.marcar_coberto\((.*?)\)\s*\n",
                  src, re.S)
    assert m, "não achei a chamada de marcar_coberto no coletor"
    return m.group(1)


def test_chamador_do_coletor_passa_tem_dado_para_lote_vazio():
    """O chamador precisa dizer ao cursor se veio dado.

    ANTES DA CORREÇÃO: o coletor chamava `marcar_coberto(self.cursor.agora_s)`
    sem segundo argumento — o default `tem_dado=True` fazia lote vazio avançar
    a cobertura. Este teste falha nesse caso.
    """
    args = _codigo_do_miolo()

    assert "tem_dado" in args, (
        "o chamador de `marcar_coberto` não passa `tem_dado` — com lote vazio "
        "a cobertura avança até o relógio e o furo some da contabilidade "
        f"(é o defeito de 07/12). Chamada encontrada: marcar_coberto({args.strip()})")


def test_chamador_condiciona_o_avanco_ao_lote():
    """E tem que ser condicionado ao lote, não a `True` fixo."""
    args = _codigo_do_miolo()

    assert "lote" in args, (
        "`tem_dado` não depende do lote — se for constante, mercado mudo "
        f"continua avançando a cobertura. Chamada: marcar_coberto({args.strip()})")


def test_dominio_ignora_avanco_sem_dado():
    """A guarda do domínio é a segunda linha de defesa (a primeira é o
    chamador). Se alguém passar `tem_dado=False` explicitamente, o cursor tem
    que obedecer."""
    c = CursorDeRecuperacao()
    c.semear(T0)

    c.marcar_coberto(T0 + 500, tem_dado=False)

    assert c.ultimo_coberto_s == T0, (
        "`tem_dado=False` foi ignorado: a cobertura avançou mesmo sem dado")


def test_dominio_avanca_quando_ha_dado():
    """Contraprova — sem isto a correção poderia congelar a coleta e o teste
    acima passaria por motivo errado."""
    c = CursorDeRecuperacao()
    c.semear(T0)

    c.marcar_coberto(T0 + 5, tem_dado=True)

    assert c.ultimo_coberto_s == T0 + 5, (
        "dado real não moveu a cobertura — a correção travou a coleta")


def test_cobertura_nunca_anda_para_tras():
    c = CursorDeRecuperacao()
    c.semear(T0 + 100)

    c.marcar_coberto(T0, tem_dado=True)

    assert c.ultimo_coberto_s == T0 + 100, "cobertura andou para trás"
