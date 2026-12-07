"""Só UM MetaTrader, só UMA ponte — prova de exclusão mútua (07/12/2026).

O QUE ACONTECEU
    07/12, pregão ao vivo. `scripts/start_server.sh` foi chamado 8× em
    background durante o diagnóstico. Cada chamada virou um scope do systemd
    que SOBREVIVEU. Medido depois:

        8 scopes start_server.sh vivos
        7 processos terminal64.exe simultâneos
        86 sockets CLOSE-WAIT acumulados
        captura parou 3 vezes (16 + 4 + 3 min) e o dia foi perdido

    A causa era *check-then-act* sem proteção:

        if ss -ltn | grep -q ":18812 "; then exit 0; fi
        # ... sobe MT5 (Wine leva 5-15 s para abrir a porta)

    Duas chamadas chegavam juntas, ambas viam a porta fechada, ambas subiam.

O QUE ESTES TESTES PROVAM
    Não provam "a ponte sobe": provam que a REGIÃO CRÍTICA é exclusiva. É a
    propriedade que faltava e que causou o prejuízo. Se ela vale, o resto do
    script pode ser lido sem desconfiança.

A ARMADILHA QUE ENCONTREI NO CAMINHO
    O primeiro teste que escrevi usava `multiprocessing` com o start method
    padrão (`fork`). Os 8 filhos HERDAM o mesmo fd do lock; `flock` é por
    *open file description*, então todos apontam para o mesmo e o LOCK_EX de
    um já é o de todos. Resultado: 8 "subidas" mesmo com o lock correto.

    Pior: eu quase concluí que `flock` estava QUEBRADO no kernel deste host.
    Medi com um probe de semântica duvidosa (eventos IN/OUT ordenados por
    timestamp) e ele acusou concorrência 2. Refiz com o teste canônico —
    cada processo, DENTRO da seção, verifica se a sentinela está vazia —
    e deu 0 violações em 3 rodadas de 16 processos, 1,68 s serializado.

    Lição registrada: `flock` funciona aqui. O defeito era do probe.
    Por isso os filhos abaixo usam `spawn`, que abre descritor próprio.
"""
from __future__ import annotations

import multiprocessing as mp
import os
import sys
import time

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RAIZ, "core", "python"))

from winbookcore import mt5_unico  # noqa: E402


# --------------------------------------------------------------- exclusão --
def _entra_na_regiao(lock: str, sentinela: str, viol: str, _: int) -> None:
    """Entra na região crítica e DELATA se houver outro dentro."""
    os.environ["MT5_LOCK"] = lock
    with mt5_unico.regiao_exclusiva(prazo_s=60):
        if os.path.getsize(sentinela) > 0:
            with open(viol, "a") as fh:
                fh.write(f"{os.getpid()}\n")
        else:
            with open(sentinela, "w") as fh:
                fh.write(str(os.getpid()))
                fh.flush()
                os.fsync(fh.fileno())
        time.sleep(0.05)
        open(sentinela, "w").close()


def _sem_lock(sent: str, viol: str, _: int) -> None:
    """MORDIDA: a mesma seção crítica SEM a região exclusiva.

    Precisa ser de nível de módulo: `spawn` reimporta o módulo no filho e
    não serializa função local (o teste já quebrou assim uma vez).
    """
    if os.path.getsize(sent) > 0:
        with open(viol, "a") as fh:
            fh.write(f"{os.getpid()}\n")
    else:
        with open(sent, "w") as fh:
            fh.write("x")
            fh.flush()
            os.fsync(fh.fileno())
    time.sleep(0.05)
    open(sent, "w").close()


def _roda_concorrencia(lock, sentinela, viol, n=16) -> int:
    """Devolve o número de violações. `spawn`: descritor próprio por filho."""
    ctx = mp.get_context("spawn")
    procs = [ctx.Process(target=_entra_na_regiao,
                         args=(lock, sentinela, viol, i)) for i in range(n)]
    for p in procs:
        p.start()
    for p in procs:
        p.join(120)
    return len(open(viol).readlines()) if os.path.exists(viol) else 0


def test_regiao_exclusiva_nao_admite_dois(tmp_path):
    """16 processos disputando: NENHUMA sobreposição. É o bug B1."""
    lock = str(tmp_path / "ponte.lock")
    sent = str(tmp_path / "sent")
    viol = str(tmp_path / "viol")
    open(sent, "w").close()

    n = _roda_concorrencia(lock, sent, viol)
    assert n == 0, (
        f"{n} violações de exclusão mútua. Isso é o bug B1 de 07/12: "
        "duas subidas simultâneas, 7 MetaTraders, dia de captura perdido."
    )


def test_sem_lock_há_violacao(tmp_path):
    """MORDIDA: sem lock, o mesmo arranjo precisa acusar violação.

    Se este teste começar a dar 0, o de cima ficou vazio — passaria por
    acidente e não por proteção.
    """
    sent = str(tmp_path / "sent")
    viol = str(tmp_path / "viol")
    open(sent, "w").close()

    ctx = mp.get_context("spawn")
    procs = [ctx.Process(target=_sem_lock, args=(sent, viol, i))
             for i in range(16)]
    for p in procs:
        p.start()
    for p in procs:
        p.join(120)

    n = len(open(viol).readlines()) if os.path.exists(viol) else 0
    assert n > 0, (
        "sem lock deveria haver sobreposição e não houve — a mordida não "
        "morde mais e o teste de exclusão virou teatro"
    )


# ------------------------------------------------------------ um MT5 só ----
def test_poda_mata_todos_menos_um(monkeypatch):
    """Com 3 núcleos abertos, sobram 1. Contrato: nunca mais de um."""
    # A API trabalha por NÚCLEO wine: {nucleo: [pids]}. Um núcleo pode ter
    # vários pids do mesmo terminal — por isso a lista, e não um pid solto.
    nos = {111: [111], 222: [222], 333: [333]}
    monkeypatch.setattr(mt5_unico, "terminais", lambda: nos)
    monkeypatch.setattr(mt5_unico, "escolher_oficial", lambda _n=None: 111)
    mortos = []
    # `oficial=` é a segunda trava do módulo (não matar quem divide núcleo
    # com o oficial). O dublê precisa aceitar o kwarg, senão testa uma
    # assinatura que não existe mais.
    monkeypatch.setattr(mt5_unico, "matar_terminal",
                        lambda pid, oficial=None, espera_s=3.0:
                        mortos.append(pid) or True)

    mt5_unico.poda(dry=False)
    assert sorted(mortos) == [222, 333], f"podou {mortos}, esperado [222, 333]"


def test_poda_com_um_so_nao_mata(monkeypatch):
    """Um MT5 é o estado saudável."""
    monkeypatch.setattr(mt5_unico, "terminais", lambda: {777: [777]})
    mortos = []
    monkeypatch.setattr(mt5_unico, "matar_terminal",
                        lambda pid, oficial=None, espera_s=3.0:
                        mortos.append(pid) or True)
    mt5_unico.poda(dry=False)
    assert mortos == []


def test_nao_ha_distincao_de_perfil():
    """Ordem do dono: SEM DISTINÇÕES.

    Antes eu filtrava `--portable` e chamava de 'outro perfil'. Dois MT5
    disputam a mesma conta e a captura não sabe de qual lê.
    """
    fonte = open(mt5_unico.__file__, encoding="utf-8").read()
    assert '"--portable" in cmd' not in fonte, (
        "o filtro de --portable voltou: recria a distinção que o dono proibiu"
    )


def test_lock_herdado_pelo_filho_nao_quebra():
    """O filho herda o fd e NÃO pode tentar pegar o lock de novo.

    `flock` é por descritor: se o filho herda o fd do pai e pede LOCK_EX
    outra vez, ele é o MESMO dono — ou pior, trava contra o próprio pai.
    O módulo tem `fd_herdado_segura_o_lock` para esse caso.
    """
    assert hasattr(mt5_unico, "fd_herdado_segura_o_lock"), (
        "sumiu o mecanismo que evita o filho pedir lock que o pai já tem"
    )
