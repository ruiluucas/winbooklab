"""winbookcore — nucleo do WIN Book Lab.

Modulos:
    mt5_cliente   transporte RPyC ate a ponte MT5 (com reconexao e backoff)
    coletor       threads de leitura do book/tick -> Estado em memoria
    estrategia    A9 puro (zigzag, zonas, percentis) + MotorA9 sobre a memoria
    servidor_ws   WebSocket :8765, push de estado e comandos com autorizacao
    banco         gravador em lote (o ULTIMO passo, fora do caminho critico)

A seta de dependencia e sempre para dentro do microestado:
    servidor_ws -> estrategia
    coletor     -> mt5_cliente
    banco       <- (ninguem importa banco; o main injeta)
"""

__version__ = "0.1.0"
