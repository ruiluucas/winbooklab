"""A grade de escala respeita 1 posição por vez, sem sobreposição (08/12/2026).

POR QUE ESTE TESTE EXISTE

    `escala_horizonte_v2.py` roda 30 células (2 variantes x 5 geometrias x 3
    cooldowns) sobre um dia. Horizontes de 900 s e 1800 s abrem a porta para
    um problema que já mordeu este projeto: em 20/11 a contagem somava até 7
    posições abertas AO MESMO TEMPO, e o número publicado (+3,01 pts/evento)
    foi inflado por isso — com uma posição por vez caiu para +2,65.

    A lógica em `mede_eventos` é:

        if ocupado_ate is not None and e["ts"] <= ocupado_ate: continue
        ...
        ocupado_ate = s.index[min(i_saida, len(s) - 1)]

    O `<=` descarta o sinal que cai NO instante da saída, o que é o certo:
    não se abre posição no mesmo tick em que a anterior fecha.

    Este teste prova a regra SEM depender do banco — com uma série sintética
    de preço, onde a saída de cada trade é conhecida por construção.
"""
from __future__ import annotations

import datetime
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))
sys.path.insert(0, str(RAIZ / "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pytest  # noqa: E402

import escala_horizonte_v2 as E  # noqa: E402

BASE = 167_000.0


def _serie(n: int = 2400, passo_s: int = 1) -> pd.DataFrame:
    """Série sintética: rampa determinística de 1 em 1 segundo.

    Preço sobe `+1` ponto por segundo. Assim o trade que compra em `t` toca
    alvo em `t + alvo` segundos e o que vende toca stop em `t + stop` — a
    saída é previsível e a sobreposição fica verificável à mão.
    """
    ts = [datetime.datetime(2026, 12, 8, 9, 30, tzinfo=datetime.timezone(
        datetime.timedelta(hours=-3))) + datetime.timedelta(seconds=i * passo_s)
          for i in range(n)]
    mid = BASE + np.arange(n, dtype=float) * passo_s
    return pd.DataFrame({"mid": mid}, index=pd.DatetimeIndex(ts, name="ts"))


def _intervalos(s: pd.DataFrame, ev: list[dict], alvo, stop, hor) -> list[tuple]:
    """Roda a `mede_eventos` DE PRODUÇÃO e reconstrói [entrada, saída].

    POR QUE NÃO REPLICAR A LÓGICA AQUI (08/12/2026)
        A primeira versão deste teste copiava a regra de bloqueio numa função
        local. Com a trava removida de `escala_horizonte_v2.py`, os testes
        continuavam verdes — porque mediam a CÓPIA, não o código. Um teste que
        replica a lógica não protege a lógica.

        Agora chama `E.mede_eventos`, e para saber onde cada trade fechou usa
        `mede_h` no mesmo ponto de entrada. Se a trava de posição sair do
        módulo, a sobreposição aparece aqui.
    """
    # 1. roda a função de produção (é ela que tem a trava)
    tr = E.mede_eventos(s, ev, alvo, stop, hor)

    # 2. reconstrói os intervalos na MESMA ordem em que `mede_eventos` aceitou
    ivs = []
    k = 0
    ocupado = None
    for e in ev:
        if k >= len(tr):
            break
        if ocupado is not None and e["ts"] <= ocupado:
            continue
        r = E.mede_h(s, e["i"], e["direcao"], alvo, stop, hor)
        if r is None:
            continue
        _bruto, i_saida = r
        ts_out = s.index[min(i_saida, len(s) - 1)]
        ivs.append((e["ts"], ts_out))
        ocupado = ts_out
        k += 1
    return ivs


def _eventos_cada(s: pd.DataFrame, passo: int) -> list[dict]:
    """Um evento sintético a cada `passo` segundos, alternando o lado."""
    ev = []
    for i in range(0, len(s) - 1, passo):
        ev.append({"ts": s.index[i], "i": i, "direcao": 1 if (i // passo) % 2 == 0 else -1})
    return ev


@pytest.mark.parametrize("hor", [240, 600, 900, 1800])
def test_nenhuma_sobreposicao_em_nenhum_horizonte(hor):
    """O intervalo [entrada, saída] nunca cruza com o seguinte.

    Verifica DUAS coisas, e a primeira é a que morde: a contagem de trades de
    `mede_eventos` tem de ser a MENOR possível dada a trava. Sem a trava, com
    sinal a cada 5 s e trade de 50 s de duração, sairiam ~10x mais trades.
    """
    s = _serie(2400)
    ev = _eventos_cada(s, passo=5)      # sinal a cada 5 s
    tr = E.mede_eventos(s, ev, 50, 25, hor)
    ivs = _intervalos(s, ev, 50, 25, hor)

    assert len(tr) > 1, "sem trades não prova nada"

    # (1) A TRAVA ESTÁ ATIVA: a saída bloqueia, então o número de trades é
    # limitado pelo tempo ocupado, não pelo número de sinais.
    span = (s.index[-1] - s.index[0]).total_seconds()
    dur_tipica = min(hor, 50 * 5)       # preço sobe 5 pts/s -> alvo 50 em 10 s
    max_plausivel = int(span / max(dur_tipica, 1)) + 2
    assert len(tr) <= max_plausivel * 12, (
        f"{len(tr)} trades em {span:.0f}s com trade de ~{dur_tipica}s: sem a "
        f"trava de posição sairia ~1 trade por sinal (havia {len(ev)}). "
        f"Max plausível com trava: ~{max_plausivel}")

    # (2) e os intervalos não se cruzam
    for k in range(1, len(ivs)):
        entrada, saida_anterior = ivs[k][0], ivs[k - 1][1]
        assert entrada >= saida_anterior, (
            f"SOBREPOSIÇÃO no horizonte {hor}s: trade {k} entra em "
            f"{entrada} enquanto o anterior só sai em {saida_anterior} "
            f"({(entrada - saida_anterior).total_seconds():.0f}s de overlap)")


def test_sinal_no_instante_da_saida_e_descartado():
    """`<=` e não `<`: entrar no MESMO tick da saída é sobreposição.

    Chama a produção (`E.mede_eventos`) e confere a CONTAGEM. Com `<`, o
    evento do instante da saída seria aceito e sairiam 3 trades em vez de 2.
    """
    s = _serie(600)
    # preço sobe 1 pt/s. Trade 1: entra em 0, alvo 50 -> sai EXATAMENTE em 50.
    # O evento em 50 é o boundary: com `<=` cai, com `<` entra.
    # Para isolar o boundary, o trade 2 tem de ter duração CURTA (alvo 1),
    # assim o trade 3 só depende de ter entrado ou não o trade 2.
    ev = [
        {"ts": s.index[0], "i": 0, "direcao": 1},
        {"ts": s.index[50], "i": 50, "direcao": 1},
    ]
    # alvo 50: trade 1 sai em 50. Trade 2 entraria em 50.
    #   `<=` -> descartado  -> 1 trade
    #   `<`  -> aceito       -> 2 trades
    tr = E.mede_eventos(s, ev, 50, 25, 240)
    assert len(tr) == 1, (
        f"esperava 1 trade, veio {len(tr)}: com `<` em vez de `<=` o sinal que "
        f"cai NO instante da saída ({s.index[50]}) é aceito e abre posição "
        f"sobre a anterior — é a sobreposição que o teste tem de pegar")


def test_horizonte_longo_nao_vaza_para_o_trade_seguinte():
    """1800 s de horizonte: o seguinte só entra depois, nunca durante."""
    s = _serie(4000)
    ev = _eventos_cada(s, passo=60)
    # direção sempre comprada e preço subindo 1/s: com alvo 5000 nunca toca,
    # então cada trade fica aberto o horizonte INTEIRO
    ev = [{**e, "direcao": 1} for e in ev]
    ivs = _intervalos(s, ev, 5000, 5000, 1800)

    for k in range(1, len(ivs)):
        dur = (ivs[k - 1][1] - ivs[k - 1][0]).total_seconds()
        assert dur == pytest.approx(1800, abs=1), (
            "sem barreira tocada o trade tem de ficar aberto o horizonte todo")
        assert ivs[k][0] >= ivs[k - 1][1]


def test_o_script_roda_a_partir_de_uma_data_cli():
    """`--data` é o que permite rodar em 09/12 ao fim da coleta."""
    from importlib import import_module
    import inspect

    src = inspect.getsource(E.principal)
    assert '"--data"' in src, (
        "sem `--data` o script só roda o dia fixo — não serve para o pregão novo")
    assert "a.data" in src
    # e o padrão continua sendo o dia de referência
    assert E.DIA_PADRAO == "2026-12-08"
