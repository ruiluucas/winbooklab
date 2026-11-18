"""winbookcore — núcleo do WIN Book Lab, em camadas explícitas.

MAPA (a seta de dependência aponta só para dentro)

    infra/        config, logging, wiring              pode importar TUDO
      └─> adaptadores/   mt5, postgres, websocket      implementa portas
            └─> aplicacao/  casos de uso               usa portas + domínio
                  └─> portas/   interfaces             só domínio + stdlib
                        └─> dominio/  A9 e entidades   NADA de fora

    compat/       fachadas com os nomes antigos (winbookcore.estrategia etc.)
                  existem para os testes originais rodarem contra o código novo.

ONDE ESTÁ O QUÊ
    dominio/a9.py          zigzag, zonas_de, pct, decisao_entrada (puros)
    dominio/parametros.py  alvo p60, stop p30, custo 7.5 — num só lugar
    aplicacao/sessao.py    SessaoA9: janelas, posição, trades, modo
    aplicacao/*.py         os casos de uso
    portas/*.py            FonteDeMercado, RepositorioDeBook, ExecutorDeOrdem...
    adaptadores/*.py       ClienteMT5, Gravador, ServidorWS vestidos nas portas
    infra/config.py        Config.do_ambiente()
    infra/wiring.py        montar() — composition root

A REGRA DE OURO (verificada por core/tests/test_arquitetura.py)
    dominio/ não importa nada de fora (nem numpy).
    aplicacao/ não importa adaptadores/ nem infra/.
    adaptadores/ implementa portas/.
"""
from __future__ import annotations

__version__ = "0.2.0"
