"""Ponte falsa para testar scripts/comparar_minuto_mt5.py sem MT5.

POR QUE (05/12/2026)
    O script tem duas armadilhas que NAO dao erro visivel quando erradas:

      1. STRING JSON. `exposed_copy_ticks_from` devolve `json.dumps(...)`.
         Iterar direto sobre a string produz um dict por CARACTERE — e
         `t["time_msc"]` estoura ou, pior, devolve default 0 e tudo sai fora
         do minuto (contagem zerada, parecendo "MT5 sem dado").

      2. FUSO. O epoch do MT5 JA E a hora de parede de Brasilia, embalada
         num inteiro que parece UTC: 1796383920 e 04/12 11:32, NAO 08:32.
         Entrada se faz com `calendar.timegm`; leitura com `tz=timezone.utc`.
         Misturar com offset -03 desloca 3 h e a busca sai vazia.

    Um teste que devolva uma LISTA (em vez de string) nao pega a armadilha 1.
    Um teste cujo fuso "coincide" nao pega a armadilha 2. Por isso a ponte
    falsa devolve JSON e registra o intervalo que recebeu.
"""
from __future__ import annotations

import calendar
import json
from datetime import datetime


def epoch_de(quando: datetime) -> int:
    """Hora de parede (Brasilia) -> epoch que o MT5 devolve/espera."""
    return calendar.timegm(quando.replace(tzinfo=None).timetuple())


class PonteFalsa:
    """Imita `rpyc.connect(...).root` com os metodos que os scripts usam.

    `ticks` e a lista COMPLETA de ticks que o "MT5" tem; o método filtra pelo
    intervalo pedido, como o real faz, e serializa em JSON.
    """

    def __init__(self, ticks, barras=None, *, mentir_no_truncamento=False,
                 count_reportado=None):
        self.ticks = list(ticks)
        self.barras = dict(barras or {})
        self.mentir_no_truncamento = mentir_no_truncamento
        self.count_reportado = count_reportado
        self.chamadas: list[tuple] = []
        self.chamadas_rates: list[tuple] = []

    # ------------------------------------------------------------ ticks
    def exposed_copy_ticks_from(self, symbol, from_epoch_s, count, flags):
        self.chamadas.append((symbol, from_epoch_s, count, flags))
        if self.mentir_no_truncamento:
            # Devolve `count` linhas de proposito, para o script detectar
            # resposta cheia como truncamento.
            recorte = self.ticks[:count]
        else:
            recorte = [t for t in self.ticks
                       if t["time_msc"] >= from_epoch_s * 1000]
            recorte = recorte[:count]
        # STRING JSON — o ponto do teste.
        return json.dumps(recorte)

    def exposed_initialize(self):
        return json.dumps({"ok": True, "retcode": 1})

    def exposed_agora_servidor(self, symbol=None):
        return max((t["time_msc"] // 1000 for t in self.ticks), default=0)

    def exposed_symbol_info(self, symbol):
        return json.dumps({"name": symbol, "digits": 0, "point": 1.0,
                           "spread": 5})

    def exposed_copy_rates_range(self, symbol, timeframe, de, ate):
        self.chamadas_rates.append((symbol, timeframe, de, ate))
        barras = [b for b in self.barras.get(timeframe, [])
                  if de <= b["time"] <= ate]
        return json.dumps(barras)

    def close(self):
        pass


def tick(time_msc: int, last: float, volume_real: float,
         bid: float | None = None, ask: float | None = None) -> dict:
    """Um tick no formato que a ponte serializa."""
    return {
        "time": time_msc // 1000,
        "bid": last if bid is None else bid,
        "ask": last if ask is None else ask,
        "last": last,
        "volume": volume_real,
        "time_msc": time_msc,
        "flags": 56,
        "volume_real": volume_real,
    }


def ponte_para_minuto(quando: datetime, *, dentro: int = 3,
                      antes: int = 2, depois: int = 2) -> PonteFalsa:
    """Ponte com ticks ANTES, DENTRO e DEPOIS do minuto.

    `quando` em BRT; usa a mesma regra do script (calendar.timegm), porque e
    a regra que o script tem de aplicar — se ele usar outra, os ticks "dentro"
    caem fora e o teste acusa.
    """
    ini = epoch_de(quando)
    ticks = []
    # antes do minuto
    for k in range(antes, 0, -1):
        ticks.append(tick((ini - k) * 1000 + 500, 170000.0 + k, 1.0))
    # dentro do minuto
    for k in range(dentro):
        ticks.append(tick(ini * 1000 + k * 1000 + 100, 171000.0 + k, 2.0))
    # depois do minuto
    for k in range(depois):
        ticks.append(tick((ini + 60 + k) * 1000 + 100, 172000.0 + k, 3.0))
    return PonteFalsa(ticks)


def barra(quando: datetime, o: float, h: float, l: float, c: float,
          tick_volume: int = 100, real_volume: int = 1000) -> dict:
    """Uma barra OHLC no formato que `exposed_copy_rates_range` devolve."""
    return {"time": epoch_de(quando), "open": o, "high": h, "low": l,
            "close": c, "tick_volume": tick_volume, "real_volume": real_volume,
            "spread": 5}


def ponte_do_caso_real() -> PonteFalsa:
    """A cena de 04/12: os dois extremos do banco + barras M1 e D1.

    Os extremos sao os que o banco tem e o D1 do MT5 escondeu:
        172.630 em 04/12 11:32:09
        170.635 em 04/12 09:32:31
    """
    d = datetime(2026, 12, 4)
    t0932 = epoch_de(d.replace(hour=9, minute=32, second=31))
    t1132 = epoch_de(d.replace(hour=11, minute=32, second=9))
    t1030 = epoch_de(d.replace(hour=10, minute=30, second=0))
    ticks = [
        tick(t0932 * 1000 + 402, 170635.0, 1.0),
        tick(t0932 * 1000 + 718, 170635.0, 3.0),
        # um tick normal no meio, para nao ser so os extremos
        tick(t1030 * 1000 + 100, 171075.0, 5.0),
        # `copy_ticks_from` trabalha em SEGUNDOS na entrada: o tick tem de
        # cair em 11:32:09 para ser encontrado.
        tick(t1132 * 1000 + 37, 172630.0, 1.0),
        tick(t1132 * 1000 + 41, 172630.0, 1.0),
    ]
    barras = {
        1: [  # M1
            barra(d.replace(hour=9, minute=32), 170700.0, 170800.0,
                  170600.0, 170650.0, 450, 4100),
            barra(d.replace(hour=11, minute=32), 172500.0, 172630.0,
                  172450.0, 172600.0, 610, 5200),
            barra(d.replace(hour=13, minute=0), 172000.0, 172100.0,
                  171900.0, 172050.0, 500, 4800),
        ],
        16408: [  # D1
            barra(d, 170920.0, 172630.0, 170635.0, 172215.0, 23268, 720496),
        ],
    }
    return PonteFalsa(ticks, barras)
