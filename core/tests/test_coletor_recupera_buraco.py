"""Coletor recupera o buraco: prova de ponta a ponta.

POR QUE (03/12/2026 — achado B)
    O módulo `recuperacao_fita` pode estar perfeito e o coletor continuar
    perdendo dado — se ninguém chamar `marcar_coberto` ou `_recupera_buraco`.
    Testar o domínio isolado não prova integração.

    Este teste monta um `ThreadTick` com fonte FALSA que:
      1. responde normalmente por alguns lotes (cobertura avança);
      2. levanta `ErroDeFonte` (a ponte caiu);
      3. ao reconectar, devolve história de um intervalo que o poll NUNCA
         pediria (porque `desde()` voltaria só 1 s).

    A asserção é o que o usuário sente: os negócios do intervalo aparecem no
    estado, e não há lacuna declarada para uma queda curta.
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.adaptadores.coletor import ThreadTick  # noqa: E402
from winbookcore.adaptadores.mt5 import ErroDeFonte  # noqa: E402
from winbookcore.dominio.recuperacao_fita import CursorDeRecuperacao  # noqa: E402

T0 = 1_000_000     # segundo epoch fictício, bem longe de zero


def _linha(msc: int, preco: float = 100.0) -> tuple:
    """Tupla crua no formato da ponte.

    ORDEM REAL (lida de `FonteMT5.tick_de_linha`):
        (t_time, bid, ask, last, vol, msc, flags, vol_real)

    A primeira versão deste teste usava 7 campos na ordem errada e o dublê
    quebrava no desempacotamento — o teste nunca chegava a medir a
    recuperação.
    """
    return (msc // 1000, 100.0, 101.0, preco, 1.0, msc, 0, 1.0)


class FonteQueCai:
    """Fonte determinística que simula queda e tem histórico do intervalo.

    `ler_ticks_janela(desde_s, ultimo_msc)` devolve o que cai em
    [desde_s, desde_s + JANELA_PEDIDO_S] — como o MT5 real. O teste prova
    que a recuperação pede MAIS que essa janela.

    `ler_ticks_range(de_s, ate_s)` (07/12/2026) é o caminho que a recuperação
    usa hoje: varredura do intervalo, sem `count`. É o que o `FonteMT5` faz
    sobre `copy_ticks_range`.

    FALHA UMA VEZ, NÃO SEMPRE
        O dublê de 07/12 falhava em TODA chamada: `_recupera_buraco` estourava,
        a cobertura não andava, e o teste media "a ponte caiu" — não a
        recuperação. Aqui a falha é só na PRIMEIRA chamada (a que estourou o
        poll); a recuperação acha a ponte de pé, como no caminho real.
    """

    def __init__(self, historico: dict[int, list], cair_em: int = 1):
        """`cair_em` = quantas chamadas falham antes de a ponte voltar.

        O padrão 1 reproduz o caminho real: o poll estoura (`ErroDeFonte`),
        `_trata_falha` reconecta, e `_recupera_buraco` acha a ponte JÁ DE PÉ.
        """
        self.historico = historico      # {segundo: [linhas]}
        self.pedidos: list[tuple[int, int]] = []   # (desde_s, count)
        self.falhas_restantes = cair_em
        self._lock = threading.Lock()

    def _cai(self) -> None:
        if self.falhas_restantes > 0:
            self.falhas_restantes -= 1
            raise ErroDeFonte("ponte caiu")

    def ler_ticks_range(self, de_s: int, ate_s: int) -> list:
        """Intervalo [de, ate) fechado nos SEGUNDOS do MT5 — como `copy_ticks_range`.

        `range(de_s, ate_s)`, NÃO `range(de_s, ate_s + 1)`: o segundo de `ate_s`
        vem no pedido seguinte. Com o `+1` o dublê devolvia 2.000 linhas de
        cada lado da fronteira dos pedaços e a recuperação contava 14.000 de
        12.000 (medido). O MT5 real também não repete — e se repetisse, a
        chave natural do banco colapsa.
        """
        with self._lock:
            self._cai()
            saida = []
            for s in range(int(de_s), int(ate_s)):
                saida.extend(self.historico.get(s, []))
            return list(saida)

    def ler_ticks_janela(self, desde_s: int, ultimo_msc: int = 0, *,
                         count: int | None = None) -> list:
        with self._lock:
            self.pedidos.append((desde_s, count or 0))
            if self.falhas_restantes > 0:
                self.falhas_restantes -= 1
                # A queda: a próxima chamada (a recuperação) já responde.
                self.historico.setdefault(desde_s, self.historico.get(desde_s, []))
                raise ErroDeFonte("ponte caiu")
        # janela de 1 s a partir de `desde_s`, como o poll normal
        fim = desde_s + (60 if count else 1)
        saida = []
        for s in range(desde_s, fim + 1):
            saida.extend(self.historico.get(s, []))
        return saida

    def tick_de_linha(self, linha, seq: int = 0):
        """Conversão real do adaptador: tupla crua -> `Tick` de domínio.

        Usa `FonteMT5.tick_de_linha` sobre um objeto mínimo que só carrega o
        `simbolo` — é tudo que o método lê de `self`. Reimplementar a
        conversão aqui faria o teste provar uma coisa diferente da produção.
        """
        from types import SimpleNamespace

        from winbookcore.adaptadores.mt5 import FonteMT5

        # `simbolo` e `ultimo_rtt_ns` é tudo que `tick_de_linha` lê de self.
        falso = SimpleNamespace(simbolo="WINZ26", ultimo_rtt_ns=0)
        return FonteMT5.tick_de_linha(falso, linha, seq=seq)


class AplicaConta:
    """Registra o que chegou, sem aplicar regra de mercado."""

    def __init__(self):
        self.mscs: list[int] = []
        self.estado = type("E", (), {"erros": [], "n_tick": 0})()

    def aplicar_tick(self, tick):
        self.mscs.append(tick)


def _thread(fonte, aplica, recuperacao):
    """ThreadTick sem rodar `__init__` real (que monta container e fonte).

    Isolar o ciclo de vida evita subir banco/ponte para testar a LÓGICA de
    recuperação — e mantém o teste determinístico.
    """
    t = ThreadTick.__new__(ThreadTick)
    t.fonte = fonte
    t.aplica = aplica
    t.recuperacao = recuperacao
    # `_recuperar_no_proximo_poll` é lido no laço com `getattr`; aqui o
    # objeto é montado à mão, então o atributo tem de existir de verdade.
    t._recuperar_no_proximo_poll = False
    t.cursor = type("C", (), {"agora_s": T0, "esquecer": lambda: None})()
    t.parar_ev = threading.Event()
    return t


# --------------------------------------------------------------- o teste
def test_recuperacao_pede_alem_da_janela_do_poll():
    """O poll pede 1 s; a recuperação tem de pedir o buraco inteiro."""
    # buraco: segundos T0+1 .. T0+30, com 1 negócio em cada 5 s
    hist = {}
    for s in range(T0, T0 + 31):
        if s % 5 == 0:
            hist[s] = [_linha(s * 1000)]

    # `cair_em=0`: aqui o teste exercita SÓ a recuperação, chamada depois de
    # a ponte já ter voltado. A queda é representada pelo buraco em si (nada
    # chamou `marcar_coberto` por 30 s), não por uma exceção agora.
    fonte = FonteQueCai(hist, cair_em=0)
    aplica = AplicaConta()
    rec = CursorDeRecuperacao()
    rec.marcar_coberto(T0)          # coleta parou aqui

    t = _thread(fonte, aplica, rec)
    # `_relogio_servidor` é da threads: simula voltar 30 s depois
    t._relogio_servidor = lambda: T0 + 30

    t._recupera_buraco()

    # (a) pediu MAIS que a janela de 1 s do poll normal.
    #      Cada pedaço é de PEDACO_RECUPERACAO_S (4 s), então uma queda de
    #      30 s vira vários pedidos — o que importa é a COBERTURA começar no
    #      primeiro segundo faltante, não o número de round-trips.
    #      Desde 07/12 a recuperação usa `ler_ticks_range` (sem `count`), que
    #      NÃO passa por `pedidos` — é o número de negócios em `aplica` que
    #      prova a cobertura.
    assert aplica.mscs, (
        "nunca recuperou — o buraco de 30 s seria perdido")
    primeiro = (aplica.mscs[0].time_msc // 1000)  # type: ignore[attr-defined]
    assert primeiro <= T0 + 5, (
        f"começou tarde demais: {primeiro} > {T0 + 5}")

    # (b) a cobertura avançou para o presente
    assert rec.ultimo_coberto_s == T0 + 30


def test_recuperacao_nao_declara_lacuna_em_queda_curta():
    hist = {s: [_linha(s * 1000)] for s in range(T0, T0 + 11)}
    fonte = FonteQueCai(hist)
    rec = CursorDeRecuperacao()
    rec.marcar_coberto(T0)

    t = _thread(fonte, AplicaConta(), rec)
    t._relogio_servidor = lambda: T0 + 10
    t._recupera_buraco()

    assert not t.aplica.estado.erros, (
        f"declarou lacuna numa queda de 10 s: {t.aplica.estado.erros}")


def test_falha_na_recuperacao_NAO_derruba_a_coleta():
    """Se o pedido de recuperação estourar, o loop continua do presente."""
    class FonteQueFalhaSempre(FonteQueCai):
        def ler_ticks_janela(self, desde_s, ultimo_msc=0, *, count=None):
            self.pedidos.append((desde_s, count or 0))
            raise ErroDeFonte("ainda caindo")

    fonte = FonteQueFalhaSempre({})
    rec = CursorDeRecuperacao()
    rec.marcar_coberto(T0)
    t = _thread(fonte, AplicaConta(), rec)
    t._relogio_servidor = lambda: T0 + 30

    t._recupera_buraco()      # não pode levantar

    # A cobertura NÃO avançou: o trecho continua pendente para a próxima.
    assert rec.ultimo_coberto_s == T0, (
        "avançou a cobertura sem ter recuperado — o buraco vira silêncio")


def test_queda_longa_declara_lacuna_no_estado():
    """Lacuna tem de aparecer em `estado.erros`, não só no log."""
    from winbookcore.dominio.recuperacao_fita import JANELA_MAX_RECUPERACAO_S

    hist = {s: [_linha(s * 1000)] for s in range(T0, T0 + 10)}
    fonte = FonteQueCai(hist)
    rec = CursorDeRecuperacao()
    rec.marcar_coberto(T0)
    aplica = AplicaConta()
    t = _thread(fonte, aplica, rec)
    t._relogio_servidor = lambda: T0 + JANELA_MAX_RECUPERACAO_S + 3600

    t._recupera_buraco()

    assert aplica.estado.erros, "lacuna de 1 h passou em silêncio"
    assert "LACUNA" in aplica.estado.erros[0]


# ------------------------------------- ordem: recuperar ANTES de cobrir
def test_declara_ANTES_de_marcar_coberto_no_ciclo():
    """Se a ordem inverter, `marcar_coberto(agora)` come o buraco.

    `marcar_coberto(self.cursor.agora_s)` avança a cobertura para o presente.
    Rodando ANTES de `_declara_buraco()`, o plano sai vazio, nada é
    declarado, e o intervalo perdido volta a ser invisível — o defeito
    original, agora disfarçado de código novo.
    """
    import ast
    from pathlib import Path as P

    raiz = P(__file__).resolve().parents[1]
    src = (raiz / "python" / "winbookcore" / "adaptadores" / "coletor.py").read_text()
    arvore = ast.parse(src)

    alvo = next((n for n in ast.walk(arvore)
                 if isinstance(n, ast.FunctionDef) and n.name == "_run_janela"),
                None)
    assert alvo is not None

    pos_declara = pos_marca = None
    for no in ast.walk(alvo):
        if isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute):
            if no.func.attr == "_declara_buraco":
                pos_declara = min(pos_declara or 10**9, no.lineno)
            if no.func.attr == "marcar_coberto":
                pos_marca = min(pos_marca or 10**9, no.lineno)

    assert pos_declara is not None, "_declara_buraco sumiu do _run_janela"
    assert pos_marca is not None, "marcar_coberto sumiu do _run_janela"
    assert pos_declara < pos_marca, (
        f"_declara_buraco (linha {pos_declara}) roda DEPOIS de "
        f"marcar_coberto (linha {pos_marca}) — o buraco é coberto sem ser "
        f"declarado")


def test_reconexao_ADIA_a_recuperacao_para_a_proxima_volta():
    """Na queda, marca pendente; não chama a ponte imediatamente.

    MEDIDO em três quedas: a chamada logo após reconectar leva 2.029 ms
    (ponte aceitando), contra 76 ms em regime. Recuperar na volta seguinte
    evita 30 s de travamento numa queda de 60 s.
    """
    import ast
    from pathlib import Path as P

    raiz = P(__file__).resolve().parents[1]
    src = (raiz / "python" / "winbookcore" / "adaptadores" / "coletor.py").read_text()
    arvore = ast.parse(src)
    alvo = next((n for n in ast.walk(arvore)
                 if isinstance(n, ast.FunctionDef) and n.name == "_run_janela"), None)

    # No except, NÃO pode haver chamada direta a _recupera_buraco.
    for no in ast.walk(alvo):
        if isinstance(no, ast.ExceptHandler):
            tipo = no.type
            if isinstance(tipo, ast.Name) and tipo.id == "ErroDeFonte":
                chamadas = [f.func.attr for f in ast.walk(no)
                            if isinstance(f, ast.Call)
                            and isinstance(f.func, ast.Attribute)]
                assert "_recupera_buraco" not in chamadas, (
                    "o except chama _recupera_buraco direto: recuperação na "
                    "hora da reconexão custa 2 s/peça e trava o laço")


# ================= DECISÃO 03/12/2026: NÃO preencher a mesma série =========
# MEDIDO: a MESMA janela de 60 s dá 234,8 registros/s pelo histórico
# (copy_ticks_from) contra 150,0/s ao vivo — e o 150,0 é o teto do poll
# batendo em TODOS os segundos. São censuras diferentes: ao vivo o segundo é
# truncado em 150; pelo histórico não. Misturar cria degrau de 1,57× na
# densidade, invisível para quem analisa depois.

def test_queda_DECLARA_lacuna_e_nao_grava_historico():
    """O caminho ativo na queda: declara, não preenche.

    Preferir buraco visível a série forjada. Um buraco que aparece no
    diagnóstico é honesto; um trecho preenchido com outra distribuição não
    aparece em lugar nenhum.
    """
    hist = {s: [_linha(s * 1000)] for s in range(T0, T0 + 31)}
    fonte = FonteQueCai(hist, cair_em=0)
    aplica = AplicaConta()
    rec = CursorDeRecuperacao()
    rec.marcar_coberto(T0)

    t = _thread(fonte, aplica, rec)
    t._relogio_servidor = lambda: T0 + 30

    t._declara_buraco()

    # Nada foi pedido à ponte: nenhum tick de histórico entrou.
    assert not aplica.mscs, (
        f"gravou {len(aplica.mscs)} ticks de histórico numa janela morta — "
        f"é a mistura de regimes que a medição reprovou")
    assert not [p for p in fonte.pedidos if p[1] > 0], (
        "pediu histórico para preencher: o caminho ativo não faz isso")

    # Mas o buraco foi DITO.
    assert aplica.estado.erros, "lacuna de 30 s passou em silêncio"
    assert "LACUNA" in aplica.estado.erros[0]


def test_lacuna_avanca_a_referencia_sem_inventar_cobertura():
    """Declarar não pode deixar a lacuna sendo recontada a cada ciclo."""
    hist = {}
    fonte = FonteQueCai(hist, cair_em=0)
    aplica = AplicaConta()
    rec = CursorDeRecuperacao()
    rec.marcar_coberto(T0)

    t = _thread(fonte, aplica, rec)
    t._relogio_servidor = lambda: T0 + 30
    t._declara_buraco()

    assert rec.ultimo_coberto_s == T0 + 30, (
        "a referência não avançou: a mesma lacuna seria declarada de novo "
        "a cada ciclo e o estado viraria spam")

    # No ciclo seguinte, nada novo a declarar.
    t._relogio_servidor = lambda: T0 + 30
    t._declara_buraco()
    assert len(aplica.estado.erros) == 1


def test_recuperacao_NO_RECONNECT_nao_bloqueia_o_laço():
    """A recuperação roda em `_reconectar`, FORA do `except ErroDeFonte`.

    HISTÓRICO
        Entre 03/12 e 07/12 este arquivo exigia que NENHUMA função do
        `_run_janela` chamasse `_recupera_buraco` — leitura que matou o
        recurso: o `_reconectar` chamava por `getattr`, mas sem prova de uso,
        e ninguém notou que a recuperação nunca rodava. Resultado medido no log
        de 07/12: 20+ "LACUNA de Ns" (62 s, 98 s, 427 s) e O MINUTO 10:12
        VAZIO no banco, com o MT5 tendo o histórico.

    A REGRA CERTA (medida em três quedas de 03/12)
        Recuperar DENTRO do `except ErroDeFonte` custa ~2 s por pedaço: a
        ponte acabou de aceitar a conexão e ainda não responde varredura.
        Recuperar no primeiro poll BOM depois dela custa o mesmo de regime
        (medido 5-14 ms). Por isso o laço não chama lá dentro — chama depois
        de `_sucesso()`.
    """
    import ast
    from pathlib import Path as P

    raiz = P(__file__).resolve().parents[1]
    src = (raiz / "python" / "winbookcore" / "adaptadores" / "coletor.py").read_text()
    arvore = ast.parse(src)
    alvo = next((n for n in ast.walk(arvore)
                 if isinstance(n, ast.FunctionDef) and n.name == "_run_janela"), None)
    assert alvo is not None

    for no in ast.walk(alvo):
        if isinstance(no, ast.ExceptHandler) and isinstance(no.type, ast.Name) \
                and no.type.id == "ErroDeFonte":
            dentro = {f.func.attr for f in ast.walk(no)
                      if isinstance(f, ast.Call) and isinstance(f.func, ast.Attribute)}
            assert "_recupera_buraco" not in dentro, (
                "o `except ErroDeFonte` recupera na hora: ~2 s por pedaço com "
                "a ponte ainda subindo, e o laço do presente para")

    chamadas = {f.func.attr for f in ast.walk(alvo)
                if isinstance(f, ast.Call) and isinstance(f.func, ast.Attribute)}
    assert "_declara_buraco" in chamadas, (
        "a queda não declara lacuna: o buraco volta a ser silencioso")
    assert "_recupera_buraco" in chamadas, (
        "o caminho de produção não recupera mais: o primeiro poll bom é a "
        "única hora em que a ponte responde VARREdura (medido 07/12, 10:36: "
        "initialize: result expired) — sem isto a lacuna vira permanente")


def test_reconectar_E_quem_recupera():
    """A recuperação tem de estar LIGADA — o buraco de 10:12 prova o contrário.

    MEDIDO 07/12/2026 (banco `mercado`, 350.437 linhas):
        10:12  0 ticks     (minuto inteiro vazio)
        10:13  51.293      (três minutos num: o furo foi lido como coberto)
        log:   20+ "fita: LACUNA de Ns" com o MT5 tendo o histórico

    A cadeia é `_Leitor._reconectar` -> `self._recupera_buraco()`. Se alguém
    remover o `getattr`/a chamada de novo, este teste morde.
    """
    import ast
    from pathlib import Path as P

    raiz = P(__file__).resolve().parents[1]
    src = (raiz / "python" / "winbookcore" / "adaptadores" / "coletor.py").read_text()
    arvore = ast.parse(src)
    alvo = next((n for n in ast.walk(arvore)
                 if isinstance(n, ast.FunctionDef) and n.name == "_reconectar"),
                None)
    assert alvo is not None, "_reconectar sumiu de coletor.py"

    chamadas = {f.func.attr for f in ast.walk(alvo)
                if isinstance(f, ast.Call) and isinstance(f.func, ast.Attribute)}
    marcha = " ".join(ast.get_source_segment(src, n) or ""
                      for n in ast.walk(alvo))
    assert "recupera()" in marcha, (
        "_reconectar não chama `recupera()` (_recupera_buraco): toda queda "
        "vira LACUNA declarada e o minuto fica vazio no banco")
    assert "_recuperar_no_proximo_poll" in marcha, (
        "_reconectar não agenda a recuperação no primeiro poll bom: a ponte "
        "pode aceitar a conexão e recusar a varredura (07/12, 10:36)")
    assert "_registra_erro" in chamadas


def test_janela_densas_depois_de_queda_sao_recuperadas():
    """Fita densa cai, reconecta: o intervalo perdido tem de ENTRAR.

    CENÁRIO MEDIDO (07/12): rajada a ~1.000 ticks/s, queda de 12 s, ponte de
    volta. Antes desta correção o log dizia "recuperados 3/3 pedacos (12s)"
    e o banco ficava sem os ~11.000 negócios — o `_run_janela` não chamava
    nada e a "recuperação" só existia no papel.
    """
    hist = {}
    for s in range(T0 + 1, T0 + 13):          # T0+1 .. T0+12: o buraco
        hist[s] = [_linha(s * 1000 + i, preco=100.0 + (i % 7) * 0.5)
                   for i in range(1000)]              # 1.000 negócios/segundo
    hist[T0] = [_linha(T0 * 1000)]             # o último negócio antes da queda

    fonte = FonteQueCai(hist, cair_em=0)
    aplica = AplicaConta()
    rec = CursorDeRecuperacao()
    rec.marcar_coberto(T0)                    # última cobertura: T0
    t = _thread(fonte, aplica, rec)
    t._relogio_servidor = lambda: T0 + 12

    t._recupera_buraco()

    assert len(aplica.mscs) >= 11 * 1000, (
        f"recuperou {len(aplica.mscs)} de {12 * 1000} negócios — buraco de "
        f"rajada parcialmente perdido")
    assert rec.ultimo_coberto_s == T0 + 12


def test_recuperacao_cobriu_e_veio_zero_grita():
    """`confirmar()` avança a cobertura mesmo com zero tick — isso tem de ser DITO.

    FOI O DEFEITO DE 07/12 (10:36, 10:42): "LACUNA de 62s" e, na mesma volta,
    o plano de recuperação saía VAZIO com 0 tick. Sem gritar, o buraco some
    da contabilidade — e o próximo minuto não é pedido.
    """
    hist = {}
    for s in range(T0, T0 + 10):
        hist[s] = [_linha(s * 1000)]
    fonte = FonteQueCai(hist, cair_em=0)
    aplica = AplicaConta()
    rec = CursorDeRecuperacao()
    rec.marcar_coberto(T0)
    t = _thread(fonte, aplica, rec)
    t._relogio_servidor = lambda: T0 + 10

    # O MT5 "responde" a janela, mas sem nenhum tick: o caso do relógio do
    # servidor adiantado ou da cobertura avançada além do dado.
    def vazio(desde_s, ate_s=None, *, count=None, ultimo_msc=0):
        fonte.pedidos.append((desde_s, count or 0))
        return []

    fonte.ler_ticks_range = vazio                    # type: ignore[method-assign]
    fonte.ler_ticks_janela = vazio                   # type: ignore[method-assign]

    t._recupera_buraco()

    assert any("0 tick" in e for e in aplica.estado.erros), (
        f"zero tick passou em silêncio: {aplica.estado.erros}")


# ============ A CAUSA REAL (03/12/2026): a ponta fecha e reabre ===========
# MEDIDO: "ponta sem dado: book e tick parados, fechando" -> main.py fecha a
# ponta e chama pedir_reabrir_vigia(). Isso cria um ThreadTick NOVO, e com ele
# um CursorDeRecuperacao zerado. Queda de 40 s, tudo reconectou, `erros: []`:
# a lacuna existiu e não foi dita, porque a memória morreu com o objeto.

def test_cobertura_sobrevive_a_reabertura_da_ponta():
    """Cursor novo a cada reabertura = lacuna nunca declarada."""
    from winbookcore.adaptadores import coletor as mod

    mod.zerar_recuperacao_para_teste()
    a = mod.cursor_de_recuperacao()
    a.marcar_coberto(T0)

    # simula: ponta fecha, main.py reabre -> novo ThreadTick pede o cursor
    b = mod.cursor_de_recuperacao()
    assert b is a, (
        "a reabertura devolveu um cursor NOVO: a cobertura se perde e a "
        "lacuna nunca é declarada")
    assert b.ultimo_coberto_s == T0, (
        "a cobertura zerou na reabertura da ponta")


def test_saida_do_laco_DECLARA_a_lacuna():
    """Sair do _run_janela (ponta fechando) tem de declarar o perdido.

    MEDIDO: "ponta sem dado: book e tick parados, fechando" -> as threads
    morrem sem passar pelo `_sucesso()` que declararia. Queda de 40 s,
    reconexão perfeita, `erros: []` — a lacuna existiu e não foi dita.

    O `finally` do `_run_janela` é a última chance.
    """
    import ast
    from pathlib import Path as P

    raiz = P(__file__).resolve().parents[1]
    src = (raiz / "python" / "winbookcore" / "adaptadores" / "coletor.py").read_text()
    arvore = ast.parse(src)
    alvo = next((n for n in ast.walk(arvore)
                 if isinstance(n, ast.FunctionDef) and n.name == "_run_janela"), None)
    assert alvo is not None

    # O Try que envolve o while precisa ter `finalbody`.
    achou = False
    for no in ast.walk(alvo):
        if isinstance(no, ast.Try) and no.finalbody:
            chamadas = {f.func.attr for f in ast.walk(no)
                        if isinstance(f, ast.Call)
                        and isinstance(f.func, ast.Attribute)}
            if "_declara_buraco" in chamadas:
                achou = True
    assert achou, (
        "_run_janela não declara a lacuna no finally: ao fechar a ponta, o "
        "trecho perdido volta a ser silencioso")
