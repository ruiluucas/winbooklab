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
    """

    def __init__(self, historico: dict[int, list], cair_em: int = 1):
        """`cair_em` = quantas chamadas falham antes de a ponte voltar.

        O padrão 1 reproduz o caminho real: o poll estoura (`ErroDeFonte`),
        `_trata_falha` reconecta, e `_recupera_buraco` acha a ponte JÁ DE PÉ.
        Se falhasse de novo, o teste estaria medindo a ponte fora do ar, não
        a recuperação.
        """
        self.historico = historico      # {segundo: [linhas]}
        self.pedidos: list[tuple[int, int]] = []   # (desde_s, count)
        self.falhas_restantes = cair_em
        self._lock = threading.Lock()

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

    def tick_de_linha(self, linha):
        """Conversão real do adaptador: tupla crua -> `Tick` de domínio.

        Usa `FonteMT5.tick_de_linha` sobre um objeto mínimo que só carrega o
        `simbolo` — é tudo que o método lê de `self`. Reimplementar a
        conversão aqui faria o teste provar uma coisa diferente da produção.
        """
        from types import SimpleNamespace

        from winbookcore.adaptadores.mt5 import FonteMT5

        # `simbolo` e `ultimo_rtt_ns` é tudo que `tick_de_linha` lê de self.
        falso = SimpleNamespace(simbolo="WINZ26", ultimo_rtt_ns=0)
        return FonteMT5.tick_de_linha(falso, linha)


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
    com_count = [p for p in fonte.pedidos if p[1] > 0]
    assert com_count, (
        "nunca pediu recuperação — o buraco de 30 s seria perdido")
    assert min(p[0] for p in com_count) <= T0 + 1, (
        f"começou tarde demais: {min(p[0] for p in com_count)} > {T0 + 1}")

    # (b) cada pedido respeita o lote: sem truncar
    from winbookcore.dominio.recuperacao_fita import LOTE_RECUPERACAO
    assert all(p[1] <= LOTE_RECUPERACAO for p in com_count), (
        f"pedido acima do lote: {[p[1] for p in com_count]}")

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


def test_run_janela_nao_chama_recupera_na_queda():
    """O caminho de produção declara, não preenche."""
    import ast
    from pathlib import Path as P

    raiz = P(__file__).resolve().parents[1]
    src = (raiz / "python" / "winbookcore" / "adaptadores" / "coletor.py").read_text()
    arvore = ast.parse(src)
    alvo = next((n for n in ast.walk(arvore)
                 if isinstance(n, ast.FunctionDef) and n.name == "_run_janela"), None)
    assert alvo is not None

    chamadas = set()
    for no in ast.walk(alvo):
        if isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute):
            chamadas.add(no.func.attr)

    assert "_recupera_buraco" not in chamadas, (
        "o laço ainda chama _recupera_buraco: preencheria a série ao vivo "
        "com histórico de outra densidade (234,8 vs 150,0 registros/s)")
    assert "_declara_buraco" in chamadas, (
        "a queda não declara lacuna: o buraco volta a ser silencioso")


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
