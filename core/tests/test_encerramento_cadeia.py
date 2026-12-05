"""A cadeia de encerramento do Gravador, ponta a ponta.

POR QUE ESTE TESTE EXISTE (05/12/2026)
    A correção anterior parou no meio do caminho: `parar()` deixou de apagar a
    referência da thread viva. Mas guardar a referência não faz a thread
    terminar. Se o `parar()` desiste e o processo continua, sobra a pergunta:

        e o buffer que essa thread ainda ia gravar?

    A cadeia real em `Core.encerrar()`:

        watchdog.parar() -> publicador.parar_async() -> ponta.fechar()
        -> arquiva() -> gravador.parar()   <- por ULTIMO, de proposito

    A ordem está certa (o gravador é o último a morrer). O que faltava era
    PROVAR isso e provar que o buffer sobrevive à desistência:

    1. `parar()` que desiste NÃO pode descartar o que está no buffer. A
       política deste arquivo é: arquivo (book/tick/agregado) descarta acima do
       teto para não estourar a memória; DECISAO nunca descarta.
    2. `parar()` pode ser chamado de novo e tem de funcionar — é isso que a
       referência mantida compra. A segunda chamada faz join de novo.
    3. A rede de segurança: depois de `parar()` desistir, a conexão NÃO pode
       ser fechada por baixo da thread que ainda está usando. `_derruba()`
       só roda quando ela morreu — senão o `COPY` em voo escreveria num
       socket morto e o erro apareceria como corrupção, não como shutdown.

O QUE ESTES TESTES NÃO PROVAM
    Que o container sai rápido. Isso depende do `docker stop` e do
    `stop_grace_period`, não do código Python — ver a nota no fim do arquivo.
"""

from __future__ import annotations

import threading

import pytest

from winbookcore.banco import Gravador

_DSN_MORTO = "host=127.0.0.1 port=1 dbname=nada user=x password=***"


def _com_loop_travado():
    """Gravador cuja thread fica presa (simula COPY demorado/rede pendurada)."""
    g = Gravador("WINZ26", dsn_url=_DSN_MORTO, lote_seg=999.0, lote_max=10**9)
    travou, larga = threading.Event(), threading.Event()

    def loop():
        travou.set()
        larga.wait(30)

    g._loop = loop
    g.iniciar()
    assert travou.wait(5)
    return g, larga


def test_parar_que_desiste_preserva_o_buffer():
    """Desistir de esperar não é licença para jogar o buffer fora.

    A thread pode ter voltado a gravar quando soltar o I/O. O buffer tem de
    continuar lá para ela (ou um drain posterior) consumir.
    """
    g, larga = _com_loop_travado()
    try:
        with g.lock:
            g.arquivo.extend([("book", i) for i in range(5)])
            g.decisao.append(("dec", 1))
        g.parar(prazo=0.2)
        with g.lock:
            assert len(g.arquivo) == 5, (
                "parar() descartou linhas de arquivo que a thread ainda ia gravar")
            assert len(g.decisao) == 1, (
                "parar() descartou DECISAO — essa fila nunca descarta")
    finally:
        larga.set()
        if g._thread is not None:
            g._thread.join(timeout=5)


def test_segunda_chamada_de_parar_funciona():
    """A referência mantida permite tentar de novo — e a segunda tentativa vale."""
    g, larga = _com_loop_travado()
    try:
        g.parar(prazo=0.1)
        assert g._thread is not None and g._thread.is_alive()
        larga.set()                      # agora a thread pode terminar
        g.parar(prazo=5.0)               # segunda tentativa
        assert g._thread is None, (
            "a segunda chamada devia ter feito join e limpado a referencia")
    finally:
        larga.set()
        if g._thread is not None:
            g._thread.join(timeout=5)


def test_conexao_nao_e_derrubada_por_baixo_da_thread_viva():
    """`_derruba()` só pode rodar quando a thread morreu.

    Fechar o socket com um `COPY` em voo troca "shutdown lento" por "erro de
    conexao no meio do lote" — o sintoma errado para o problema errado.
    """
    g, larga = _com_loop_travado()
    derrubou = []
    g._derruba = lambda: derrubou.append(1)
    try:
        g.parar(prazo=0.1)
        assert derrubou == [], (
            "parar() derrubou a conexao com a thread ainda viva; se ela voltar "
            "do I/O, grava num socket morto")
        larga.set()
        g.parar(prazo=5.0)
        assert derrubou == [1], (
            "com a thread morta, a conexao TEM de ser fechada — senao vaza")
    finally:
        larga.set()
        if g._thread is not None:
            g._thread.join(timeout=5)


# --------------------------------------------------------------------------
# NOTA: `docker stop` e o prazo do container
# --------------------------------------------------------------------------
# `docker-compose.yml` define `stop_grace_period` (default 10 s do Docker). O
# `parar()` do gravador usa 5 s. Se a thread nao terminar nesses 5 s, sobram
# ~5 s antes do SIGKILL — tempo curto demais para o drain final de um buffer
# grande. Este teste NAO cobre isso porque depende do orquestrador, nao do
# Python. Registrar no relatorio como risco conhecido, nao como resolvido.
def test_grace_period_do_compose_cabe_dois_parar():
    """O prazo do container tem de caber mais de uma tentativa de 5 s.

    Não é sobre código: é sobre a config. Falha se alguém baixar o
    `stop_grace_period` abaixo de 3× o prazo do `parar()`.
    """
    import os
    import re
    raiz = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    with open(os.path.join(raiz, "docker-compose.yml"), encoding="utf-8") as f:
        texto = f.read()
    m = re.search(r"stop_grace_period:\s*(\d+)s?", texto)
    assert m, ("docker-compose.yml perdeu `stop_grace_period`. Sem ele vale o "
               "default de 10 s do Docker, que nao deixa folga para o drain "
               "depois de um `parar()` que desistiu")
    prazo_container = int(m.group(1))
    PRAZO_PARAR = 5          # default de `Gravador.parar(prazo=5.0)`
    assert prazo_container >= 3 * PRAZO_PARAR, (
        f"stop_grace_period={prazo_container}s e menor que 3x o prazo do "
        f"parar() ({PRAZO_PARAR}s): cabe uma tentativa, nao o drain depois dela")
