from __future__ import annotations

import sys
import threading
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.adaptadores.coletor import ThreadTick  # noqa: E402
from winbookcore.adaptadores.mt5 import ErroDeFonte  # noqa: E402
from winbookcore.dominio.recuperacao_fita import CursorDeRecuperacao  # noqa: E402

T0 = 1_000_000

def _linha(msc: int, preco: float = 100.0) -> tuple:
    return (msc // 1000, 100.0, 101.0, preco, 1.0, msc, 0, 1.0)

class FonteQueCai:

    def __init__(self, historico: dict[int, list], cair_em: int = 1):
        self.historico = historico
        self.pedidos: list[tuple[int, int]] = []
        self.falhas_restantes = cair_em
        self._lock = threading.Lock()

    def _cai(self) -> None:
        if self.falhas_restantes > 0:
            self.falhas_restantes -= 1
            raise ErroDeFonte("ponte caiu")

    def ler_ticks_range(self, de_s: int, ate_s: int) -> list:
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
                self.historico.setdefault(desde_s, self.historico.get(desde_s, []))
                raise ErroDeFonte("ponte caiu")
        fim = desde_s + (60 if count else 1)
        saida = []
        for s in range(desde_s, fim + 1):
            saida.extend(self.historico.get(s, []))
        return saida

    def tick_de_linha(self, linha, seq: int = 0):
        from types import SimpleNamespace

        from winbookcore.adaptadores.mt5 import FonteMT5

        falso = SimpleNamespace(simbolo="WINZ26", ultimo_rtt_ns=0)
        return FonteMT5.tick_de_linha(falso, linha, seq=seq)

class AplicaConta:

    def __init__(self):
        self.mscs: list[int] = []
        self.estado = type("E", (), {"erros": [], "n_tick": 0})()

    def aplicar_tick(self, tick):
        self.mscs.append(tick)

def _thread(fonte, aplica, recuperacao):
    t = ThreadTick.__new__(ThreadTick)
    t.fonte = fonte
    t.aplica = aplica
    t.recuperacao = recuperacao
    t._recuperar_no_proximo_poll = False
    t.cursor = type("C", (), {"agora_s": T0, "esquecer": lambda: None})()
    t.parar_ev = threading.Event()
    return t

def test_recuperacao_pede_alem_da_janela_do_poll():
    hist = {}
    for s in range(T0, T0 + 31):
        if s % 5 == 0:
            hist[s] = [_linha(s * 1000)]

    fonte = FonteQueCai(hist, cair_em=0)
    aplica = AplicaConta()
    rec = CursorDeRecuperacao()
    rec.marcar_coberto(T0)

    t = _thread(fonte, aplica, rec)
    t._relogio_servidor = lambda: T0 + 30

    t._recupera_buraco()

    assert aplica.mscs, (
        "nunca recuperou — o buraco de 30 s seria perdido")
    primeiro = (aplica.mscs[0].time_msc // 1000)  # type: ignore[attr-defined]
    assert primeiro <= T0 + 5, (
        f"começou tarde demais: {primeiro} > {T0 + 5}")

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
    class FonteQueFalhaSempre(FonteQueCai):
        def ler_ticks_janela(self, desde_s, ultimo_msc=0, *, count=None):
            self.pedidos.append((desde_s, count or 0))
            raise ErroDeFonte("ainda caindo")

    fonte = FonteQueFalhaSempre({})
    rec = CursorDeRecuperacao()
    rec.marcar_coberto(T0)
    t = _thread(fonte, AplicaConta(), rec)
    t._relogio_servidor = lambda: T0 + 30

    t._recupera_buraco()

    assert rec.ultimo_coberto_s == T0, (
        "avançou a cobertura sem ter recuperado — o buraco vira silêncio")

def test_queda_longa_declara_lacuna_no_estado():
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

def test_declara_ANTES_de_marcar_coberto_no_ciclo():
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
    import ast
    from pathlib import Path as P

    raiz = P(__file__).resolve().parents[1]
    src = (raiz / "python" / "winbookcore" / "adaptadores" / "coletor.py").read_text()
    arvore = ast.parse(src)
    alvo = next((n for n in ast.walk(arvore)
                 if isinstance(n, ast.FunctionDef) and n.name == "_run_janela"), None)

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

def test_queda_DECLARA_lacuna_e_nao_grava_historico():
    hist = {s: [_linha(s * 1000)] for s in range(T0, T0 + 31)}
    fonte = FonteQueCai(hist, cair_em=0)
    aplica = AplicaConta()
    rec = CursorDeRecuperacao()
    rec.marcar_coberto(T0)

    t = _thread(fonte, aplica, rec)
    t._relogio_servidor = lambda: T0 + 30

    t._declara_buraco()

    assert not aplica.mscs, (
        f"gravou {len(aplica.mscs)} ticks de histórico numa janela morta — "
        f"é a mistura de regimes que a medição reprovou")
    assert not [p for p in fonte.pedidos if p[1] > 0], (
        "pediu histórico para preencher: o caminho ativo não faz isso")

    assert aplica.estado.erros, "lacuna de 30 s passou em silêncio"
    assert "LACUNA" in aplica.estado.erros[0]

def test_lacuna_avanca_a_referencia_sem_inventar_cobertura():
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

    t._relogio_servidor = lambda: T0 + 30
    t._declara_buraco()
    assert len(aplica.estado.erros) == 1

def test_recuperacao_NO_RECONNECT_nao_bloqueia_o_laço():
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
    hist = {}
    for s in range(T0 + 1, T0 + 13):
        hist[s] = [_linha(s * 1000 + i, preco=100.0 + (i % 7) * 0.5)
                   for i in range(1000)]
    hist[T0] = [_linha(T0 * 1000)]

    fonte = FonteQueCai(hist, cair_em=0)
    aplica = AplicaConta()
    rec = CursorDeRecuperacao()
    rec.marcar_coberto(T0)
    t = _thread(fonte, aplica, rec)
    t._relogio_servidor = lambda: T0 + 12

    t._recupera_buraco()

    assert len(aplica.mscs) >= 11 * 1000, (
        f"recuperou {len(aplica.mscs)} de {12 * 1000} negócios — buraco de "
        f"rajada parcialmente perdido")
    assert rec.ultimo_coberto_s == T0 + 12

def test_recuperacao_cobriu_e_veio_zero_grita():
    hist = {}
    for s in range(T0, T0 + 10):
        hist[s] = [_linha(s * 1000)]
    fonte = FonteQueCai(hist, cair_em=0)
    aplica = AplicaConta()
    rec = CursorDeRecuperacao()
    rec.marcar_coberto(T0)
    t = _thread(fonte, aplica, rec)
    t._relogio_servidor = lambda: T0 + 10

    def vazio(desde_s, ate_s=None, *, count=None, ultimo_msc=0):
        fonte.pedidos.append((desde_s, count or 0))
        return []

    fonte.ler_ticks_range = vazio                    # type: ignore[method-assign]
    fonte.ler_ticks_janela = vazio                   # type: ignore[method-assign]

    t._recupera_buraco()

    assert any("0 tick" in e for e in aplica.estado.erros), (
        f"zero tick passou em silêncio: {aplica.estado.erros}")

def test_cobertura_sobrevive_a_reabertura_da_ponta():
    from winbookcore.adaptadores import coletor as mod

    mod.zerar_recuperacao_para_teste()
    a = mod.cursor_de_recuperacao()
    a.marcar_coberto(T0)

    b = mod.cursor_de_recuperacao()
    assert b is a, (
        "a reabertura devolveu um cursor NOVO: a cobertura se perde e a "
        "lacuna nunca é declarada")
    assert b.ultimo_coberto_s == T0, (
        "a cobertura zerou na reabertura da ponta")

def test_saida_do_laco_DECLARA_a_lacuna():
    import ast
    from pathlib import Path as P

    raiz = P(__file__).resolve().parents[1]
    src = (raiz / "python" / "winbookcore" / "adaptadores" / "coletor.py").read_text()
    arvore = ast.parse(src)
    alvo = next((n for n in ast.walk(arvore)
                 if isinstance(n, ast.FunctionDef) and n.name == "_run_janela"), None)
    assert alvo is not None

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
