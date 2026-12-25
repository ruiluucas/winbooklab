"""Oraculo independente de Wilder RSI (close-to-close), RMA n=14.

Nao importa core.dominio.ifr nem qualquer codigo de producao.
Convencoes fixas (doc v3, Entregavel 7):
 - n = 14
 - g_i = max(close_i - close_{i-1}, 0); p_i = max(close_{i-1} - close_i, 0)
 - inicializacao: SMA dos primeiros n pares (g, p)
 - suavizacao: m = (m*(n-1) + x)/n
 - zero-denominador: (0,0) -> 50.0; p==0 e g>0 -> 100.0; g==0 e p>0 -> 0.0
 - primeiro IFR valido exige n pares = n+1 closes fechados
 - periodo n: 14
"""
from __future__ import annotations

PERIODO_PADRAO = 14


def ref_wilder_rsi(closes, periodo: int = PERIODO_PADRAO):
    """RSI de Wilder close-to-close. Retorna float ou None se faltam closes."""
    n = int(periodo)
    if n < 1:
        raise ValueError("periodo >= 1")
    series = list(closes)
    if len(series) < n + 1:
        return None
    deltas = [series[i] - series[i - 1] for i in range(1, n + 1)]
    ganhos = [d if d > 0 else 0.0 for d in deltas]
    perdas = [-d if d < 0 else 0.0 for d in deltas]
    media_g = sum(ganhos) / n
    media_p = sum(perdas) / n
    for i in range(n + 1, len(series)):
        d = series[i] - series[i - 1]
        media_g = (media_g * (n - 1) + (d if d > 0 else 0.0)) / n
        media_p = (media_p * (n - 1) + (-d if d < 0 else 0.0)) / n
    return _ifr(media_g, media_p)


def ref_wilder_rsi_provisorio(closes_fechados, close_atual,
                               periodo: int = PERIODO_PADRAO):
    """RSI intra-era: fecha a serie com o close provisorio do candle corrente.

    Contrato esperado de `ifr_atual`: mesma formula Wilder, incluindo a
    variacao `close_atual - closes_fechados[-1]` como mais um passo de RMA.
    Requer len(closes_fechados) >= periodo+1 (aquecimento do ifr_fechado).
    """
    n = int(periodo)
    fech = list(closes_fechados)
    if len(fech) < n + 1:
        return None
    deltas = [fech[i] - fech[i - 1] for i in range(1, n + 1)]
    media_g = sum(d for d in deltas if d > 0) / n
    media_p = sum(-d for d in deltas if d < 0) / n
    for i in range(n + 1, len(fech)):
        d = fech[i] - fech[i - 1]
        media_g = (media_g * (n - 1) + (d if d > 0 else 0.0)) / n
        media_p = (media_p * (n - 1) + (-d if d < 0 else 0.0)) / n
    d = close_atual - fech[-1]
    media_g = (media_g * (n - 1) + (d if d > 0 else 0.0)) / n
    media_p = (media_p * (n - 1) + (-d if d < 0 else 0.0)) / n
    return _ifr(media_g, media_p)


def _ifr(media_g: float, media_p: float) -> float:
    if media_g <= 0.0 and media_p <= 0.0:
        return 50.0
    if media_p <= 0.0:
        return 100.0
    if media_g <= 0.0:
        return 0.0
    rs = media_g / media_p
    return 100.0 - 100.0 / (1.0 + rs)


# ---- Vetores canonicos v3 (n=14) ----
def _closes_v_a():
    # Serie que produz 28.40297256293212 (a do relatorio numerical-validation-qr.md e a
    # repro original): 15 subidas 100..114, depois 15 descidas 128..114, depois 15 x 100.
    # ATENCAO: o texto do doc v3 escreveu "15 descidas 114..100 (114-k, k=1..15)" — isso
    # produz 37.695238, NAO 28.40297. A serie real e `114-(i-14)` para i=0..14 -> 128..114.
    subidas = [100 + i for i in range(0, 15)]                     # 100..114
    descidas = [114 - (i - 14) for i in range(0, 15)]             # 128,127,...,114
    return subidas + descidas + [100] * 15                        # 45 candles


def _closes_v_b():
    return [100 + i for i in range(0, 14)] + [113, 90]  # 100..113, 113, 90


V_A_CLOSES = _closes_v_a()
V_B_CLOSES = _closes_v_b()
# Valores publicados no doc v3 (Tabela "Vetores de referencia do IFR"):
V_A_DOC = 28.40297256293212
V_B_DOC = 34.419551934826885
# Valores efetivamente produzidos pela formula Wilder sobre as series acima:
V_A_CALCULADO = 28.40297256293212
V_B_CALCULADO = 34.419551934826885


def v_a_rsi() -> float:
    return ref_wilder_rsi(V_A_CLOSES, 14)


def v_b_rsi() -> float:
    return ref_wilder_rsi(V_B_CLOSES, 14)


if __name__ == "__main__":
    print("V-A (formula Wilder sobre serie canonica):", repr(v_a_rsi()))
    print("V-A (valor publicado no doc v3):      ", repr(V_A_DOC))
    print("V-B (formula Wilder sobre serie canonica):", repr(v_b_rsi()))
    print("V-B (valor publicado no doc v3):      ", repr(V_B_DOC))
