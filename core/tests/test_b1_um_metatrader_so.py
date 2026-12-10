from __future__ import annotations

import multiprocessing as mp
import os
import sys
import time

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RAIZ, "core", "python"))

from winbookcore import mt5_unico  # noqa: E402

def _entra_na_regiao(lock: str, sentinela: str, viol: str, _: int) -> None:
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
    ctx = mp.get_context("spawn")
    procs = [ctx.Process(target=_entra_na_regiao,
                         args=(lock, sentinela, viol, i)) for i in range(n)]
    for p in procs:
        p.start()
    for p in procs:
        p.join(120)
    return len(open(viol).readlines()) if os.path.exists(viol) else 0

def test_regiao_exclusiva_nao_admite_dois(tmp_path):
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

def test_poda_mata_todos_menos_um(monkeypatch):
    nos = {111: [111], 222: [222], 333: [333]}
    monkeypatch.setattr(mt5_unico, "terminais", lambda: nos)
    monkeypatch.setattr(mt5_unico, "escolher_oficial", lambda _n=None: 111)
    mortos = []
    monkeypatch.setattr(mt5_unico, "matar_terminal",
                        lambda pid, oficial=None, espera_s=3.0:
                        mortos.append(pid) or True)

    mt5_unico.poda(dry=False)
    assert sorted(mortos) == [222, 333], f"podou {mortos}, esperado [222, 333]"

def test_poda_com_um_so_nao_mata(monkeypatch):
    monkeypatch.setattr(mt5_unico, "terminais", lambda: {777: [777]})
    mortos = []
    monkeypatch.setattr(mt5_unico, "matar_terminal",
                        lambda pid, oficial=None, espera_s=3.0:
                        mortos.append(pid) or True)
    mt5_unico.poda(dry=False)
    assert mortos == []

def test_nao_ha_distincao_de_perfil():
    fonte = open(mt5_unico.__file__, encoding="utf-8").read()
    assert '"--portable" in cmd' not in fonte, (
        "o filtro de --portable voltou: recria a distinção que o dono proibiu"
    )

def test_lock_herdado_pelo_filho_nao_quebra():
    assert hasattr(mt5_unico, "fd_herdado_segura_o_lock"), (
        "sumiu o mecanismo que evita o filho pedir lock que o pai já tem"
    )
