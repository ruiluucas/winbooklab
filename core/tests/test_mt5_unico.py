from __future__ import annotations

import fcntl
import os
import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest

from winbookcore import mt5_unico

def _stat(raiz: Path, pid: int, comm: str, ppid: int, inicio: int) -> None:
    campos = ["S", str(ppid)] + ["0"] * 20
    campos[19] = str(inicio)
    (raiz / str(pid) / "stat").write_text(f"{pid} ({comm}) " + " ".join(campos) + "\n")

def _proc(raiz: Path, pid: int, comm: str, cmdline: bytes, *,
          threads: int = 1, ppid: int = 1, inicio: int | None = None,
          environ: bytes | None = None) -> None:
    d = raiz / str(pid)
    d.mkdir(parents=True, exist_ok=True)
    (d / "comm").write_text(comm + "\n")
    (d / "cmdline").write_bytes(cmdline)
    if environ is not None:
        (d / "environ").write_bytes(environ)
    if not (d / "stat").exists():
        _stat(raiz, pid, comm, ppid, pid if inicio is None else inicio)
    t = d / "task"
    t.mkdir(exist_ok=True)
    for n in range(1, max(1, threads)):
        (t / str(n)).mkdir(exist_ok=True)

def _terminal(raiz: Path, posix: int, *, portable: bool = True,
              threads: int = 9, inicio: int | None = None,
              prefixo: str = "/home/u/.local/share/mt5/wineprefix") -> None:
    pre = prefixo.encode()
    cmd = (b"\x00wine\x00" + pre + b"/drive_c/Program Files/"
           b"MetaTrader 5/terminal64.exe" + (b"\x00--portable" if portable else b""))
    _proc(raiz, posix, "wineserver", b"\x00wineserver\x00", inicio=inicio,
          environ=b"WINEPREFIX=" + pre + b"\x00")
    _proc(raiz, posix + 1, "main", cmd, threads=threads, ppid=1, inicio=inicio)

@pytest.fixture
def arvore(tmp_path, monkeypatch):
    raiz = tmp_path / "proc"
    raiz.mkdir()
    monkeypatch.setenv("MT5_PROC_RAIZ", str(raiz))
    monkeypatch.setenv("MT5_LOCK", str(tmp_path / "ponte.lock"))
    monkeypatch.setenv("MT5_REGISTRO", str(tmp_path / "terminal.pid"))
    return raiz

class TestNucleoEoficial:

    def test_um_nucleo_conta_uma_vez_mesmo_com_dois_mains(self, arvore):
        _terminal(arvore, 900001)
        _proc(arvore, 900003, "main", b"\x00wine\x00...\\terminal64.exe",
              ppid=900001,
              environ=b"WINEPREFIX=/home/u/.local/share/mt5/wineprefix\x00")
        assert mt5_unico.terminais() == {900001: [900002, 900003]}
        assert len(mt5_unico.terminais_abertos()) == 1

    def test_oficial_e_o_do_registro_nao_o_mais_antigo(self, arvore, tmp_path):
        _terminal(arvore, 100, portable=False, inicio=100,
                  prefixo="/home/u/.local/share/mt5/wineprefix-velho")
        _terminal(arvore, 200, portable=True, inicio=200,
                  prefixo="/home/u/.local/share/mt5/wineprefix")
        (tmp_path / "terminal.pid").write_text("201\n")
        assert mt5_unico.escolher_oficial() == 201, (
            "escolheu o terminal SEM sessão — defeito (a) do lock_ponte.py")
        (tmp_path / "terminal.pid").write_text("200\n")
        assert mt5_unico.escolher_oficial() == 201
        (tmp_path / "terminal.pid").unlink()
        assert mt5_unico.escolher_oficial() == 201
        (arvore / "201" / "cmdline").write_bytes(b"\x00wine\x00terminal64.exe")
        assert mt5_unico.escolher_oficial() == 101

    def test_ordem_de_inicio_nao_ordem_de_listdir(self, arvore):
        _terminal(arvore, 300, portable=False)
        _terminal(arvore, 400, portable=False)
        _stat(arvore, 301, "wineserver", 1, 111)
        _stat(arvore, 401, "wineserver", 1, 999)
        assert mt5_unico.escolher_oficial() == 301

    def test_terminal_estavel_exige_mais_de_5_threads(self, arvore):
        _terminal(arvore, 500, threads=2)
        assert mt5_unico.terminal_estavel() is None
        _terminal(arvore, 502, threads=9)
        assert mt5_unico.terminal_estavel() == 503

def _abrir_sem_lock(lancar):
    if mt5_unico.terminais():
        return None
    time.sleep(0.2)
    return lancar()

class TestCorrida:

    _proximo = 1000

    @classmethod
    def _lancador(cls, arvore: Path, chamadas: list, trava: threading.Lock,
                  atraso: float = 0.3):
        def lancar():
            time.sleep(atraso)
            with trava:
                posix = cls._proximo
                cls._proximo += 2
                chamadas.append(posix)
            _terminal(arvore, posix)
            return posix + 1
        return lancar

    @pytest.mark.parametrize("n", [2, 8])
    def test_n_chamadas_concorrentes_lancam_UMA_vez(self, n, arvore):
        chamadas: list[int] = []
        lancar = self._lancador(arvore, chamadas, threading.Lock())
        barreira = threading.Barrier(n)
        resultados: list[tuple] = []

        def chamar():
            barreira.wait()
            resultados.append(mt5_unico.garantir_terminal(lancar, espera_s=5))

        threads = [threading.Thread(target=chamar) for _ in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        assert len(chamadas) == 1, (
            f"{n} chamadas concorrentes lançaram {len(chamadas)} terminais; "
            f"a exclusão mútua falhou")
        assert len(resultados) == n, resultados
        assert len({pid for pid, _ in resultados}) == 1, resultados
        assert sum(lancou for _, lancou in resultados) == 1, resultados

    def test_quem_chegou_segundo_recebe_ja_no_ar(self, arvore):
        chamadas: list[int] = []
        lancar = self._lancador(arvore, chamadas, threading.Lock())
        pid1, agora1 = mt5_unico.garantir_terminal(lancar, espera_s=2)
        pid2, agora2 = mt5_unico.garantir_terminal(lancar, espera_s=2)
        assert (agora1, agora2) == (True, False), (agora1, agora2)
        assert pid1 == pid2 and len(chamadas) == 1

    def test_poda_deixa_um_e_mata_os_outros(self, arvore, tmp_path, monkeypatch):  # noqa: E501
        (tmp_path / "terminal.pid").write_text("805\n")
        for k in range(7):
            _terminal(arvore, 800 + 2 * k,
                      prefixo=f"/home/u/.local/share/mt5/prefixo-{k}")
        mortos: list[int] = []

        def kill_fake(pid, sig):
            import shutil
            if sig == 9:
                shutil.rmtree(os.path.join(str(arvore), str(pid)), ignore_errors=True)
                mortos.append(pid)
        monkeypatch.setattr(os, "kill", kill_fake)
        podados = mt5_unico.poda()
        assert len(podados) == 6, (podados, mortos)
        assert 805 not in podados
        assert 805 not in mortos, "a poda matou o oficial: trocou um por zero"
        restantes = mt5_unico.terminais()
        assert list(restantes) == [804], restantes
        assert restantes[804] == [805]

    def test_garantir_terminal_poda_ao_inves_de_dizer_ja_esta_rodando(
            self, arvore, tmp_path, monkeypatch):
        (tmp_path / "terminal.pid").write_text("1005\n")

        for k, posix in enumerate((1000, 1002)):
            _terminal(arvore, posix,
                      prefixo=f"/home/u/.local/share/mt5/prefixo-dup-{k}")
        _terminal(arvore, 1005,
                  prefixo="/home/u/.local/share/mt5/prefixo-oficial")
        (tmp_path / "terminal.pid").write_text("1006\n")

        import shutil
        monkeypatch.setattr(os, "kill", lambda pid, sig: (
            shutil.rmtree(os.path.join(str(arvore), str(pid)), ignore_errors=True)
            if sig == 9 else None))
        lancou: list[int] = []
        pid, agora = mt5_unico.garantir_terminal(
            lambda: lancou.append(1), espera_s=1)
        assert agora is False and lancou == []
        assert pid == 1006
        restantes = mt5_unico.terminais()
        assert list(restantes) == [1005], restantes
        assert restantes[1005] == [1006]

class TestMorde:

    def test_injetor_sem_lock_produz_duplicatas(self, arvore):
        chamadas: list[int] = []
        trava = threading.Lock()
        n = 8
        barreira = threading.Barrier(n)

        def lancar():
            posix = 940 + 2 * len(chamadas)
            with trava:
                chamadas.append(posix)
            _terminal(arvore, posix)
            return posix + 1

        def chamar():
            barreira.wait()
            _abrir_sem_lock(lancar)

        threads = [threading.Thread(target=chamar) for _ in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
        assert len(chamadas) == n, (
            f"o injetor SEM lock lançou {len(chamadas)} de {n}: a simulação "
            "perdeu a corrida e o teste de exclusão passaria sem morder")

    def test_teste_de_exclusao_FALHA_contra_o_caminho_sem_lock(self, arvore,
                                                              monkeypatch):
        n = 8
        caso = TestCorrida.test_n_chamadas_concorrentes_lancam_UMA_vez
        monkeypatch.setattr(
            mt5_unico, "garantir_terminal",
            lambda lancar, **kw: _abrir_sem_lock(lancar))
        with pytest.raises(AssertionError) as exc:
            caso(TestCorrida(), n, arvore)
        assert "lançaram" in str(exc.value), exc.value

    def test_lock_serializa_mesma_construcao(self, arvore):
        chamadas: list[int] = []
        n = 8
        barreira = threading.Barrier(n)

        def lancar():
            time.sleep(0.3)
            with threading.Lock():
                posix = 1200 + 2 * len(chamadas)
                chamadas.append(posix)
            _terminal(arvore, posix)
            return posix + 1

        def chamar():
            barreira.wait()
            mt5_unico.garantir_terminal(lancar, espera_s=2)

        threads = [threading.Thread(target=chamar) for _ in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=20)
        assert len(chamadas) == 1

class TestProcesso:

    def test_oito_processos_entram_um_de_cada_vez(self, tmp_path):
        lock = tmp_path / "l.lock"
        marca = tmp_path / "entradas.txt"
        script = tmp_path / "entra.py"
        script.write_text(textwrap.dedent(f"""
            import sys, time
            sys.path.insert(0, {str(Path(__file__).resolve().parents[1] / "python")!r})
            from winbookcore import mt5_unico
            with mt5_unico.regiao_exclusiva(prazo_s=30):
                t0 = time.monotonic()
                time.sleep(0.12)
                with open({str(marca)!r}, "a") as f:
                    f.write(f"{{t0}}:{{time.monotonic()}}\\n")
        """))
        env = {**os.environ, "MT5_LOCK": str(lock), "PYTHONPATH": ""}
        procs = [subprocess.Popen([sys.executable, str(script)], env=env)
                 for _ in range(8)]
        for p in procs:
            assert p.wait(timeout=60) == 0
        intervalos = sorted(
            tuple(map(float, linha.split(":")))
            for linha in marca.read_text().split("\n") if linha)
        assert len(intervalos) == 8, intervalos
        for (a0, a1), (b0, b1) in zip(intervalos, intervalos[1:]):
            assert b0 >= a1, f"dois processos DENTRO do lock juntos: {intervalos}"

    def test_threads_do_mesmo_processo_tambem_serializam(self, tmp_path):
        lock = tmp_path / "l.lock"
        dentro = 0
        pico = 0
        trava = threading.Lock()

        def entrar():
            nonlocal dentro, pico
            with mt5_unico.regiao_exclusiva():
                with trava:
                    dentro += 1
                    pico = max(pico, dentro)
                time.sleep(0.05)
                with trava:
                    dentro -= 1

        threads = [threading.Thread(target=entrar) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=20)
        assert pico == 1, f"{pico} threads dentro do lock ao mesmo tempo"
        _ = lock

    def test_fd_herdado_e_detectado_e_a_saida_existe(self, tmp_path):
        lock = tmp_path / "l.lock"
        filho = tmp_path / "filho.py"
        filho.write_text(textwrap.dedent(f"""
            import sys
            sys.path.insert(0, {str(Path(__file__).resolve().parents[1] / "python")!r})
            from winbookcore import mt5_unico
            print(mt5_unico.fd_herdado_segura_o_lock() is not None)
        """))
        env = {**os.environ, "MT5_LOCK": str(lock), "PYTHONPATH": ""}
        fd = os.open(str(lock), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            r = subprocess.run([sys.executable, str(filho)], env=env,
                               pass_fds=(fd,), capture_output=True, text=True,
                               timeout=20)
            assert r.stdout.strip() == "True", r.stderr
            r2 = subprocess.run([sys.executable, str(filho)], env=env,
                                capture_output=True, text=True, timeout=20)
            assert r2.stdout.strip() == "False", r2.stderr
            trava = subprocess.run(
                [sys.executable, "-c", textwrap.dedent(f"""
                    import fcntl, os, sys
                    fd2 = os.open({str(lock)!r}, os.O_CREAT | os.O_RDWR, 0o600)
                    try:
                        fcntl.flock(fd2, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        print("pegou")
                    except OSError:
                        print("travou")
                """)], env=env, capture_output=True, text=True, timeout=20)
            assert trava.stdout.strip() == "travou", trava.stdout
        finally:
            os.close(fd)
