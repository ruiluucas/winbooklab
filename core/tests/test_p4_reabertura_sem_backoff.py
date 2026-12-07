"""Reabertura sem backoff: 187 reaberturas em 40 min (07/12/2026 — achado P4).

O DEFEITO, MEDIDO
    Com o MT5 vivo mas MUDO (responde `ponte ok`, mas `leitura_muda` devolve
    `algum=True` porque book e tick pararam), o laço do `main` fazia:

        main.py:307  log.warning("ponta sem dado...")
        main.py:308  ponta.fechar(False)      -> fecha
        main.py:310  ponta.pedir_reabrir_vigia() -> pede reabrir
        main.py:311  _proxima_checagem = agora + ESPERA_SEM_DADO_S  (10 s)
        main.py:312  await asyncio.sleep(1 s)

    Intervalo medido entre fechamentos: p50 = **10 s**, 187 fechamentos em
    2.443 s (40,7 min) = **4,61 ciclos/min**, 6/min no regime estável.

    Cada ciclo abre DUAS conexões RPyC contra o `mt5server.exe`. O próprio
    `coletor.py:147-158` documenta o histórico dessa mecânica: reconexão em
    rajada produziu +107 fds/s e 1.374 conexões ESTAB, levando o servidor a
    2.300 ms por chamada e a coleta a ZERO.

    O backoff que existe (`_trata_falha`, 2 s→30 s) NÃO pega isto: ele só
    dispara quando a fonte LEVANTA erro. Aqui a ponte responde `ok` — o
    silêncio é do dado, não da conexão. É o mesmo erro do P1, noutra camada:
    confundir "respondeu" com "entregou".

    E não há limite: `TENTATIVAS_SEM_ESPERA` (main.py:54) é documentado e
    **não é lido por nenhum caminho**; `_tentativas_rapidas` (main.py:109) é
    inicializado e **nunca incrementado**.

A CORREÇÃO
    Backoff exponencial no ciclo externo, com teto e com reset:
      - espera cresce 10 → 20 → 40 → … até ESPERA_SEM_DADO_TETO_S
      - após REABERTURAS_ATE_DESISTIR ciclos, PARA de fechar/reabrir e só
        relê o feed existente (não adianta reabrir um feed que está mudo)
      - QUALQUER leitura com dado zera o contador: não é latch permanente

    O reset é a parte que o teste 3 prova. Sem ele, um único episódio de
    silêncio deixaria o sistema em backoff máximo pelo resto do pregão — pior
    que o defeito original.

O QUE ESTES TESTES PROVAM
    1. A espera CRESCE entre ciclos consecutivos (hoje é constante).
    2. Depois do teto, não fecha mais.
    3. Uma leitura com dado reseta — volta ao primeiro degrau.
"""
from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(CORE))

from main import CicloSemDado  # noqa: E402


def test_espera_cresce_entre_ciclos_consecutivos():
    """Hoje a espera é CONSTANTE (10 s, medido 187 vezes). Tem que crescer."""
    c = CicloSemDado()
    esperas = [c.registra_falha() for _ in range(5)]

    assert esperas == sorted(esperas), f"espera não cresceu: {esperas}"
    assert esperas[0] < esperas[-1], (
        f"espera constante entre ciclos — é o defeito de 07/12 "
        f"(187 reaberturas em 40 min). Valores: {esperas}")


def test_para_de_reabrir_depois_do_teto():
    """Insistir em reabrir um feed mudo é o que derruba a ponte.

    Contraprova embutida: ANTES do teto ele continua tentando — desistir cedo
    demais perderia a recuperação de um silêncio curto (a razão de existir do
    `vigia`)."""
    c = CicloSemDado()
    n = 0
    while c.deve_reabrir():
        c.registra_falha()
        n += 1
        assert n <= 100, "nunca desiste — é o defeito original"

    assert n > 1, "desistiu na primeira tentativa; silêncio curto precisa de retry"
    assert not c.deve_reabrir(), "continua reabrindo depois do teto"


def test_dado_novo_reseta_o_backoff():
    """Sem isto a correção seria um latch: um silêncio à tarde deixaria o
    sistema em espera máxima pelo resto do pregão."""
    c = CicloSemDado()
    for _ in range(5):
        c.registra_falha()
    assert c.deve_reabrir() is False or c.espera_atual_s() > 10, "não escalou"

    c.registra_sucesso()

    assert c.espera_atual_s() == c.espera_inicial_s(), (
        f"não voltou ao primeiro degrau após dado novo: {c.espera_atual_s()}")
    assert c.deve_reabrir() is True, "ficou travado depois de voltar o dado"


def test_teto_nunca_ultrapassa_o_maximo():
    """Sanidade: a espera não pode explodir para horas por overflow."""
    c = CicloSemDado()
    for _ in range(60):
        c.registra_falha()
    assert c.espera_atual_s() <= c.espera_teto_s(), (
        f"espera {c.espera_atual_s()} passou do teto {c.espera_teto_s()}")
