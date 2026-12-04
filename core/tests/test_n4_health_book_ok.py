"""N4 — `health_core` calcula `book_ok` e depois IGNORA o próprio cálculo.

O DEFEITO (auditoria 03/12/2026, achado N4)
    Em `scripts/health_core.py`:

        book_ok = coleta.get("book_ok", stats.get("book_ok", True))   # linha 107
        ...
        if not stats.get("book_ok", True):                            # linha 127
            return False, "core marcou book_ok=false"

    A linha 107 lê da COLETA (onde o core publica o veredito). A 127 relê de
    `stats` — que, como o próprio docstring do arquivo explica, NÃO tem
    `book_ok` (é o bloco do A9: `{n, total, mediana, acerto}`).

    Resultado: `coleta.book_ok = False` vira `stats.get("book_ok", True)` =
    `True`, e o health responde SAUDÁVEL com o book parado.

    É a mesma classe de defeito que o arquivo já corrigiu uma vez para
    `idade_tick_s` (ler `stats` em vez de `coleta`) — só que aqui sobrou uma
    linha. O comentário acima dela diz "respeitamos o veredito dele", e é
    exatamente o que não estava sendo feito.

POR QUE ISSO IMPORTA ALÉM DA ESTÉTICA
    `book_ok=false` com idade fresca é o caso "o coletor está vivo mas o book
    não atualiza" — book congelado numa tela de operação é pior que book
    ausente, porque o preço para de acompanhar o mercado e nada avisa.

ESTES TESTES RODAM A FUNÇÃO REAL (`avaliar`), não um grep.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "health_core.py"


def _modulo():
    """Carrega `health_core.py` sem executar `main()`."""
    spec = importlib.util.spec_from_file_location("wbl_health_core", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["wbl_health_core"] = mod
    spec.loader.exec_module(mod)
    return mod


def _dados(**coleta_extra):
    coleta = {
        "n_tick": 100,
        "n_snap": 50,
        "tick_ok": True,
        "book_ok": True,
        "idade_tick_s": 0.3,
        "idade_book_s": 0.4,
    }
    coleta.update(coleta_extra)
    return {"coleta": coleta, "stats": {"n": 5, "total": 10, "mediana": 1.0,
                                        "acerto": 0.5}}


def test_n4_book_parado_reprova_o_health():
    """O caso do achado: book_ok=false com idade fresca."""
    mod = _modulo()
    ok, motivo = mod.avaliar(_dados(book_ok=False))

    assert ok is False, (
        "health respondeu SAUDÁVEL com `coleta.book_ok=false` — o book parou "
        "e o operador não é avisado. É o N4: a linha 127 relê `stats` no "
        "lugar do valor calculado na 107.")
    assert "book" in motivo.lower(), f"motivo não cita o book: {motivo!r}"


def test_n4_tick_parado_reprova_o_health():
    """Contrapositivo: o caminho `tick_ok` já estava certo — não regredir."""
    mod = _modulo()
    ok, motivo = mod.avaliar(_dados(tick_ok=False))

    assert ok is False, f"tick_ok=false passou como saudável: {motivo!r}"
    assert "tick" in motivo.lower(), motivo


def test_n4_tudo_certo_e_saudavel():
    """Sem falso positivo: book e tick frescos = saudável."""
    mod = _modulo()
    ok, motivo = mod.avaliar(_dados())

    assert ok is True, f"alarme falso com a coleta sã: {motivo!r}"


def test_n4_book_velho_continua_reprovando():
    """A checagem de IDADE não pode ter sido perdida na correção."""
    mod = _modulo()
    ok, motivo = mod.avaliar(_dados(idade_book_s=999.0))

    assert ok is False, "book com 999 s passou como saudável"
    assert "s" in motivo, motivo


def test_n4_stats_sem_book_ok_nao_vira_verdade_absoluta():
    """`stats` não tem `book_ok` — e a ausência não pode significar 'ok'.

    É a raiz do defeito: `stats.get("book_ok", True)` transforma ausência em
    aprovação. O valor verdadeiro vem da coleta.
    """
    mod = _modulo()
    dados = _dados(book_ok=False)
    dados["stats"]["book_ok"] = None      # explícito: não há veredito aqui

    ok, _ = mod.avaliar(dados)
    assert ok is False, (
        "com stats.book_ok=None o health aprovou; o veredito tem de vir da "
        "coleta, não do bloco do A9")
