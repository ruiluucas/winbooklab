"""Caminho de coleta LEGADO — polling de `symbol_info_tick`. NÃO usar em produção.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
STATUS: LEGADO. Substituído em 23/11/2026 pelo caminho de JANELA
        (`CursorFita` + `ler_ticks_janela`), que é o único usado em produção.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

POR QUE ESTE ARQUIVO EXISTE (e por que não foi apagado)
    Fica como registro executável do que foi tentado, com os defeitos
    medidos anotados. Apagar perderia a razão pela qual o caminho de janela
    tem o desenho que tem — e é comum alguém "simplificar" de volta para
    polling sem saber que foram medidos dois defeitos fatais:

      1. RAJADA: dois negócios no mesmo milissegundo nunca são vistos. O
         segundo é "o mesmo time_msc", então é jogado fora. Numa varredura
         de book o Delta perde justamente a parte agressiva.
      2. SALTO: entre dois polls podem passar centenas de negócios.
         `symbol_info_tick` não tem buffer — o que não foi lido na janela
         some, e só o último sobrevive.

    Com o feed BTG esses defeitos eram parcialmente mascarados pela taxa
    baixa. Com a Clear (medido em 05/12/2026: 1.250.606 ticks numa sessão,
    picos acima de 600/s) eles seriam catastróficos.

QUEM AINDA CHAMA ISTO
    `ThreadTick.run()` só cai aqui quando a fonte NÃO implementa
    `ler_ticks_janela` — ou seja, em dublês de teste antigos. `FonteMT5` de
    produção sempre implementa, então este laço nunca roda em produção.

    `FonteMT5.ler_tick()` também está na mesma situação (ver
    `adaptadores/mt5.py`).

SE FOR PRECISO RESSUSCITAR
    Não. Reescreva o caminho de janela. Estes dois defeitos não têm conserto
    dentro do modelo de polling: a informação não existe no instante lido.
"""
from __future__ import annotations

import time

import logging

from ...portas.fonte_mercado import ErroDeFonte

log = logging.getLogger("core.coletor")

__all__ = ["laco_de_polling"]


def laco_de_polling(thread) -> None:
    """O laço do caminho legado. Recebe o `ThreadTick` para não duplicar estado.

    Assinatura escolhida para poder mover sem reescrever a lógica: tudo que o
    laço usa vem do objeto que o chamava (`self`), então o corpo abaixo é
    idêntico ao original — só `self` virou `thread`.
    """
    ant = None
    while not thread.parar_ev.is_set():
        t0 = time.time_ns()
        try:
            # `ler_tick()` foi REMOVIDO da porta e do `FonteMT5` em
            # 05/12/2026. Este caminho só existe para dublê antigo: se nem o
            # dublê tiver o método, é falha de CONSTRUÇÃO do teste, não de
            # mercado — tem de estourar, não virar "sem dado".
            ler = getattr(thread.fonte, "ler_tick", None)
            if ler is None:
                raise ErroDeFonte(
                    f"{type(thread.fonte).__name__} nao tem ler_tick nem "
                    f"ler_ticks_janela: implemente a JANELA (modelo atual)")
            t = ler()
            thread._sucesso()
            if t is None:
                thread.parar_ev.wait(thread.INTERVALO_TICK_S)
                continue
            # O defeito nº1 está nestas três linhas: descarta o segundo
            # negócio do mesmo milissegundo.
            if t.time_msc == ant:
                thread.parar_ev.wait(0.02)
                continue
            ant = t.time_msc
            thread.aplica.aplicar_tick(t)
        except ErroDeFonte as e:
            if not thread._trata_falha("tick", e):
                return
            ant = None
            continue
        except Exception:  # noqa: BLE001
            log.exception("[tick] erro inesperado (legado)")
            thread.parar_ev.wait(1.0)
            continue
        thread._espera(t0, thread.INTERVALO_TICK_S)
