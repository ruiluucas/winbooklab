"""UM MetaTrader, UMA ponte — sob concorrência. Testes que MORDEM.

REGRA DE OURO DESTE ARQUIVO (07/12/2026)
    Um teste só vale se FALHAR no código antigo. Cada garantia tem, além do
    teste, um teste de mordida que injeta o defeito de propósito
    (`_abrir_sem_lock` replica o `abrir_mt5()` de antes: `terminal_rodando()`
    -> Popen, sem lock) e RODA O TESTE DE EXCLUSÃO contra ele, exigindo que
    ele FALHE. Se o defeito parar de aparecer, o teste quebra — a suíte não
    vira teatro.

O QUE O INCIDENTE MEDIU (07/12/2026, durante o pregão)
    8 `start_server.sh` em background -> 8 scopes, 7 `terminal64.exe`, 86
    CLOSE-WAIT, captura parada 16 + 4 + 3 min, dia perdido. Causa:
    check-then-act na porta, sem lock, em TRÊS caminhos independentes
    (`start_server.sh`, `abrir_mt5.abrir_mt5`, `app/lib/stack.js`).

COMO "terminal64.exe" É SIMULADO
    `/proc` é do kernel: não deixa criar filhos (medido nesta máquina:
    `mkdir /proc/910000` -> ENOENT). Por isso o gate lê `MT5_PROC_RAIZ`
    (default `/proc`) e os testes apontam a leitura para uma árvore de
    arquivos com o mesmo formato do kernel:

        <raiz>/N/comm          -> "wine"    (o NÚCLEO = o processo `wine`)
        <raiz>/N/stat          -> `N (wine) S ppid ... starttime ...`
        <raiz>/M/comm          -> "main"    (o processo Windows)
        <raiz>/M/cmdline       -> b"\\x00wine\\x00...terminal64.exe\\x00--portable"
        <raiz>/M/task/K/       -> uma pasta por thread (o sinal "estável")

    O parser, `_nucleo`, `terminal_estavel`, `escolher_oficial` e a poda
    rodam EXATAMENTE como em produção; só a raiz do caminho muda.
"""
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


# ------------------------------------------------------------------ árvore
def _stat(raiz: Path, pid: int, comm: str, ppid: int, inicio: int) -> None:
    """`/proc/<pid>/stat` no formato do kernel.

    `comm` pode ter espaço, então os parsers partiram depois do ')'. O campo
    22 (starttime) é o que ordena "quem começou antes"; depois do corte, é o
    índice 19 do resto (`S` é o índice 0, `ppid` o 1).
    """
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
    # `environ` é como o `wineserver` carrega o WINEPREFIX — não tem o
    # caminho na cmdline (07/12/2026).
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
    """Um terminal MT5 completo: `wineserver` + `main` terminal64.exe.

    MUDANÇA DE ESTRUTURA (07/12/2026) — a árvore antiga não refletia o host.
        Antes o `wineserver` era o PAI do `main`. Medi o MT5 real em execução
        neste host (Wine 11):

            pid=154602 comm='main'      ppid=757
            pid=757    comm='systemd'   ppid=1
            pid=154604 comm='wineserver'

        O `main` é filho do **systemd** e o `wineserver` é **irmão**, não
        ancestral. O `_nucleo` antigo subia por PPIDs procurando "wine" e
        devolvia `None` para um MT5 vivo — o portão achava que não havia
        terminal e se recusava a subir a ponte.

        O agrupamento agora é por PREFIXO do wine (lido da cmdline do
        `terminal64.exe` e do `environ` do `wineserver`). A árvore de teste
        acompanha: ambos ganham o mesmo prefixo, sem relação de parentesco.
    """
    pre = prefixo.encode()
    cmd = (b"\x00wine\x00" + pre + b"/drive_c/Program Files/"
           b"MetaTrader 5/terminal64.exe" + (b"\x00--portable" if portable else b""))
    # O `wineserver` recebe o prefixo por `environ`, como no Wine real.
    _proc(raiz, posix, "wineserver", b"\x00wineserver\x00", inicio=inicio,
          environ=b"WINEPREFIX=" + pre + b"\x00")
    # O `main` recebe o prefixo pela cmdline — e o pai é o systemd (ppid=1),
    # não o wineserver. É essa a forma que quebrou o `_nucleo` antigo.
    _proc(raiz, posix + 1, "main", cmd, threads=threads, ppid=1, inicio=inicio)


@pytest.fixture
def arvore(tmp_path, monkeypatch):
    """Aponta o gate para uma árvore de processos vazia em `tmp_path`."""
    raiz = tmp_path / "proc"
    raiz.mkdir()
    monkeypatch.setenv("MT5_PROC_RAIZ", str(raiz))
    monkeypatch.setenv("MT5_LOCK", str(tmp_path / "ponte.lock"))
    monkeypatch.setenv("MT5_REGISTRO", str(tmp_path / "terminal.pid"))
    return raiz


# ============================================================ identificação
class TestNucleoEoficial:

    def test_um_nucleo_conta_uma_vez_mesmo_com_dois_mains(self, arvore):
        """MESMO núcleo: terminal64.exe + relançamento = UM terminal.

        Se o launcher relança e o `/proc` mostra dois `main` no mesmo núcleo
        wine, contar PIDs (o que `lock_ponte.py` fazia) daria 2 terminais e a
        poda mataria um processo do terminal BOM — derrubando-o. Núcleo wine é
        a unidade: um terminal MT5 = um núcleo.
        """
        _terminal(arvore, 900001)
        # Relançamento do próprio MT5: cmdline curta, sem o caminho do prefixo.
        # O vínculo com o núcleo vem do `environ` — é assim que o Wine faz.
        _proc(arvore, 900003, "main", b"\x00wine\x00...\\terminal64.exe",
              ppid=900001,
              environ=b"WINEPREFIX=/home/u/.local/share/mt5/wineprefix\x00")
        assert mt5_unico.terminais() == {900001: [900002, 900003]}
        assert len(mt5_unico.terminais_abertos()) == 1

    def test_oficial_e_o_do_registro_nao_o_mais_antigo(self, arvore, tmp_path):
        """DEFEITO (a) DO `lock_ponte.py`: "o mais antigo" escolhe o terminal morto.

        Cenário do incidente: o primeiro lançado PERDEU a sessão (sem
        `--portable`, autenticação abortada) e o app lançou outro, que é o que
        serve de fato e o que o app está esperando. `pids[0]` (mais antigo)
        manteria o lixo e mataria o bom.

        DOIS PREFIXOS, DOIS NÚCLEOS (07/12/2026)
            O núcleo é identificado pelo WINEPREFIX. Dois terminais com o
            MESMO prefixo são o mesmo núcleo — e a poda não mataria um deles,
            porque não são dois, são um relançando. Para simular DOIS
            terminais de fato, cada um precisa do seu prefixo.
        """
        _terminal(arvore, 100, portable=False, inicio=100,
                  prefixo="/home/u/.local/share/mt5/wineprefix-velho")
        _terminal(arvore, 200, portable=True, inicio=200,
                  prefixo="/home/u/.local/share/mt5/wineprefix")
        # registro = PID do `main` do bom (201), como `_lancar_terminal`
        # grava; aceitar o núcleo (200) também tem que casar.
        (tmp_path / "terminal.pid").write_text("201\n")
        assert mt5_unico.escolher_oficial() == 201, (
            "escolheu o terminal SEM sessão — defeito (a) do lock_ponte.py")
        (tmp_path / "terminal.pid").write_text("200\n")     # núcleo também casa
        assert mt5_unico.escolher_oficial() == 201
        # sem registro, quem tem `--portable` decide; não a ordem de início.
        (tmp_path / "terminal.pid").unlink()
        assert mt5_unico.escolher_oficial() == 201
        # contraprova: sem sessão em nenhum, cai na ordem de início (o velho).
        # "sem sessão" = `--portable` fora da cmdline (e não o nome do arquivo)
        (arvore / "201" / "cmdline").write_bytes(b"\x00wine\x00terminal64.exe")
        assert mt5_unico.escolher_oficial() == 101

    def test_ordem_de_inicio_nao_ordem_de_listdir(self, arvore):
        """Desempate é starttime, não a ordem do diretório.

        `os.listdir("/proc")` é ordem de hash do diretório, não cronológica —
        `pids[0] = o mais antigo` do `lock_ponte.py` era falso por construção.
        Aqui o PID maior começou antes e tem que ganhar.

        IDENTIDADE DO NÚCLEO (07/12/2026): o `escolher_oficial` devolve o PID
        do NÚCLEO, que agora é o `wineserver` (301 e 401) — não mais o pai
        `wine`, cujo PID não existe nesta árvore. O starttime é ajustado no
        núcleo, que é o que o `_inicio()` lê.
        """
        _terminal(arvore, 300, portable=False)
        _terminal(arvore, 400, portable=False)
        # O `_inicio()` lê o starttime do NÚCLEO (o `wineserver`). Ajustar
        # aqui é o que define a ordem — o `main` não entra no desempate.
        _stat(arvore, 301, "wineserver", 1, 111)     # começou antes
        _stat(arvore, 401, "wineserver", 1, 999)     # começou depois
        assert mt5_unico.escolher_oficial() == 301

    def test_terminal_estavel_exige_mais_de_5_threads(self, arvore):
        """Bootstrap (1-2 threads) não conta: é a mesma regra do `abrir_mt5`."""
        _terminal(arvore, 500, threads=2)
        assert mt5_unico.terminal_estavel() is None   # bootstrap: 2 threads
        _terminal(arvore, 502, threads=9)
        assert mt5_unico.terminal_estavel() == 503    # autenticado: 15-25


# ================================================================ exclusão
def _abrir_sem_lock(lancar):
    """O `abrir_mt5()` DE ANTES (estado do incidente), sem lock.

    DEFEITO INJETADO DE PROPÓSITO: ler "tem terminal?" e depois lançar, sem
    exclusão nenhuma. É o corpo exato de `abrir_mt5.py` pré-07/12: quando o
    Wine leva 5-15 s para subir, todo mundo lê "não tem" e todo mundo lança.
    """
    if mt5_unico.terminais():
        return None
    time.sleep(0.2)              # espaço para as N threads lerem juntas
    return lancar()


class TestCorrida:
    """A propriedade: N chamadas concorrentes -> EXATAMENTE 1 lançamento."""

    #: Fila de posix para os fakes. Sem ela, duas chamadas sequenciais (depois
    #: da poda) escolhem o MESMO número e uma sobrescreve o outro no /proc
    #: falso — artefato do teste, não do código.
    _proximo = 1000

    @classmethod
    def _lancador(cls, arvore: Path, chamadas: list, trava: threading.Lock,
                  atraso: float = 0.3):
        def lancar():
            time.sleep(atraso)               # o Wine demora; abre a janela
            with trava:
                posix = cls._proximo
                cls._proximo += 2
                chamadas.append(posix)
            _terminal(arvore, posix)
            return posix + 1
        return lancar

    @pytest.mark.parametrize("n", [2, 8])
    def test_n_chamadas_concorrentes_lancam_UMA_vez(self, n, arvore):
        """`garantir_terminal` com 2 e 8 threads: 1 lançamento.

        8 é o número do incidente (virou 7 terminais). Todas partem de uma
        barreira, com o lançamento demorando — o pior caso real.
        """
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
        """Não basta não lançar: quem chega segundo tem que receber SUCESSO.

        Se o segundo chamador recebesse erro, `start.sh`/app reportaria falha
        com o MT5 no ar — o "disse que falhou e funcionou" que o app já
        documenta como o pior tipo de bug.
        """
        chamadas: list[int] = []
        lancar = self._lancador(arvore, chamadas, threading.Lock())
        pid1, agora1 = mt5_unico.garantir_terminal(lancar, espera_s=2)
        pid2, agora2 = mt5_unico.garantir_terminal(lancar, espera_s=2)
        assert (agora1, agora2) == (True, False), (agora1, agora2)
        assert pid1 == pid2 and len(chamadas) == 1

    def test_poda_deixa_um_e_mata_os_outros(self, arvore, tmp_path, monkeypatch):  # noqa: E501
        """7 terminais em pé (o estado medido): a poda deixa 1.

        A versão anterior respondia "já está rodando" e seguia com os 7 —
        porque `abrir_mt5` testava `terminal_rodando()` e retornava 0. Aqui o
        gate ENTRA com 7 e tem que SAIR com 1.
        """
        # Registro = `main` do 3º fake (805). Sem o 804 diferente do núcleo
        # 802, o teste ainda exercita a comparação núcleo/publicado que
        # matava o oficial (bug encontrado aqui: `pids[0]==804` vs `802`).
        (tmp_path / "terminal.pid").write_text("805\n")
        # PREFIXO ÚNICO POR TERMINAL (07/12/2026): o núcleo é o prefixo. Sete
        # terminais com o mesmo prefixo são UM núcleo — a poda não teria o que
        # matar, e o teste provaria o contrário do que diz provar.
        for k in range(7):
            _terminal(arvore, 800 + 2 * k,
                      prefixo=f"/home/u/.local/share/mt5/prefixo-{k}")
        mortos: list[int] = []

        def kill_fake(pid, sig):
            # `SIGTERM` (15) é pedido "educado": só o SIGKILL (9) remove a
            # árvore. O fake tem que imitar o kernel NESSE ponto: o SIGTERM
            # que o teste injeta não pode apagar o núcleo do oficial
            # (`_matar_nucleo(804)`), que em produção também não apagaria.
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
        """O gate com 3 terminais: poda, devolve o oficial, NÃO lança mais."""
        (tmp_path / "terminal.pid").write_text("1005\n")

        # `terminal.pid` é do /proc REAL (o da subida), mas os fakes têm o
        # NÚCLEO 1004 (=1006). A árvore fake tem que refletir isso: `_nucleo`
        # de 1005 atualiza o `stat` do núcleo; sem ele, o gate não vê o
        # registrado como existente. Aqui o registro aponta para o próprio
        # fake: 1005 (main) cujo núcleo é 1006.
        # PREFIXO ÚNICO POR TERMINAL (07/12/2026): o núcleo é o prefixo — sem
        # isso os três viram UM núcleo e não há duplicado a podar.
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
        # `escolher_oficial` devolve o PID do `main` (1006), não o núcleo.
        assert pid == 1006
        # Os DOIS duplicados morreram; o oficial está vivo e é o único.
        restantes = mt5_unico.terminais()
        assert list(restantes) == [1005], restantes
        assert restantes[1005] == [1006]


# ============================================================= prova de mordida
class TestMorde:
    """Os testes de exclusão têm que FALHAR contra o caminho sem lock."""

    def test_injetor_sem_lock_produz_duplicatas(self, arvore):
        """O injetor (código antigo) lança N vezes com N threads.

        Meia prova: mostra que a corrida é real e reproduzível.
        """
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
        """PROVA DE MORDIDA: roda o TESTE REAL de exclusão contra o código
        antigo e exige que ele FALHE.

        `test_n_chamadas_concorrentes_lancam_UMA_vez` é reexecutado com
        `garantir_terminal` trocado por `_abrir_sem_lock`. Se o teste
        APROVASSE aqui, ele passaria no código defeituoso — não morde nada.
        `pytest.raises(AssertionError)` é a afirmação de que ele reprova.
        """
        n = 8
        caso = TestCorrida.test_n_chamadas_concorrentes_lancam_UMA_vez
        # O único ponto que muda entre "corrigido" e "defeituoso" é o gate.
        monkeypatch.setattr(
            mt5_unico, "garantir_terminal",
            lambda lancar, **kw: _abrir_sem_lock(lancar))
        with pytest.raises(AssertionError) as exc:
            caso(TestCorrida(), n, arvore)
        assert "lançaram" in str(exc.value), exc.value

    def test_lock_serializa_mesma_construcao(self, arvore):
        """Par do injetor: a MESMA corrida com o gate -> 1 lançamento."""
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


# ================================================================ processo
class TestProcesso:
    """Lock entre PROCESSOS — é o caso real do incidente (8 chamadas de shell)."""

    def test_oito_processos_entram_um_de_cada_vez(self, tmp_path):
        """8 processos + 1 lock: a entrada é serializada, sem sobreposição.

        `start_server.sh`, `start.sh` e o app são processos diferentes. Lock
        entre threads do mesmo processo é fácil; entre processos é o caso.
        Cada processo grava "entrei <t0> <t1>" para provarmos que nenhum
        intervalo se sobrepõe a outro (não só que "alguma coisa rodou").
        """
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
        """DEFEITO CORRIGIDO: `flock(LOCK_NB)` num fd NOVO POR CHAMADA não
        exclui threads do mesmo processo.

        `flock` é por *open file description*: abrir o arquivo de novo e
        pedir `LOCK_NB` devolve EWOULDBLOCK só se OUTRO fd segura; duas
        threads com o seu próprio fd entram juntas. Foi o que a primeira
        versão do gate fazia — e ela só parecia correta porque os testes
        que tinham ficado passando usavam processos. Aqui provamos que a
        exclusão vale dentro do processo, com 8 threads e uma sentinela.
        """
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
        """O deadlock medido (`timeout 124`) reproduzido e a saída testada.

        O pai pega o lock. A filha, com o fd HERDADO (o que `_lancar_ponte`
        faz), detecta e NÃO pega de novo. Sem detecção, a filha abriria o
        arquivo, seria outro dono e esperaria o pai para sempre — o que o
        `teste_corrida_ponte.sh` registrou como `timeout 124`.
        """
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
            # E a prova de morte: com o fd herdado E tentando flock num fd
            # novo (`exec 9>` do start_server.sh antigo), a espera NÃO acaba.
            # É o deadlock; o teste demonstra a espera e a localiza.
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
