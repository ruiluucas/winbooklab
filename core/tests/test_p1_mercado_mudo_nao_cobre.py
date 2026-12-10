from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.dominio.recuperacao_fita import CursorDeRecuperacao  # noqa: E402

T0 = 1_790_000_000

class _Espia:

    def __init__(self):
        self.chamadas: list[tuple[int, bool]] = []
        self.ultimo_coberto_s = T0

    def marcar_coberto(self, agora_s: int, *, tem_dado: bool = True) -> None:
        self.chamadas.append((int(agora_s), bool(tem_dado)))

def _codigo_do_miolo() -> str:
    import re
    src = (CORE / "python/winbookcore/adaptadores/coletor.py").read_text(
        encoding="utf-8")
    m = re.search(r"self\.recuperacao\.marcar_coberto\((.*?)\)\s*\n",
                  src, re.S)
    assert m, "não achei a chamada de marcar_coberto no coletor"
    return m.group(1)

def test_chamador_do_coletor_passa_tem_dado_para_lote_vazio():
    args = _codigo_do_miolo()

    assert "tem_dado" in args, (
        "o chamador de `marcar_coberto` não passa `tem_dado` — com lote vazio "
        "a cobertura avança até o relógio e o furo some da contabilidade "
        f"(é o defeito de 07/12). Chamada encontrada: marcar_coberto({args.strip()})")

def test_chamador_condiciona_o_avanco_ao_lote():
    args = _codigo_do_miolo()

    assert "lote" in args, (
        "`tem_dado` não depende do lote — se for constante, mercado mudo "
        f"continua avançando a cobertura. Chamada: marcar_coberto({args.strip()})")

def test_dominio_ignora_avanco_sem_dado():
    c = CursorDeRecuperacao()
    c.semear(T0)

    c.marcar_coberto(T0 + 500, tem_dado=False)

    assert c.ultimo_coberto_s == T0, (
        "`tem_dado=False` foi ignorado: a cobertura avançou mesmo sem dado")

def test_dominio_avanca_quando_ha_dado():
    c = CursorDeRecuperacao()
    c.semear(T0)

    c.marcar_coberto(T0 + 5, tem_dado=True)

    assert c.ultimo_coberto_s == T0 + 5, (
        "dado real não moveu a cobertura — a correção travou a coleta")

def test_cobertura_nunca_anda_para_tras():
    c = CursorDeRecuperacao()
    c.semear(T0 + 100)

    c.marcar_coberto(T0, tem_dado=True)

    assert c.ultimo_coberto_s == T0 + 100, "cobertura andou para trás"
