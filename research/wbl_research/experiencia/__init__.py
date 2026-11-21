"""Captura da EXPERIÊNCIA de cada trade: MAE/MFE, agressão na entrada,
estado do A9 na entrada e (opcional) o caminho do preço.

POR QUE ESTE PACOTE EXISTE
    `TradeDeSimulacao` guarda entrada, saída, motivo e resultado. É o
    suficiente para saber SE o trade deu certo — não o suficiente para
    testar se OUTRA saída teria dado mais. Sem excursão (MAE/MFE), alvo,
    stop, trailing e saída por tempo são todos hipóteses intestáveis: a
    base não contém o que aconteceu entre abrir e fechar.

O QUE ELE NÃO É
    Não decide, não filtra, não otimiza. Só observa e grava. O caminho de
    execução continua sendo `runner.py` — a captura é chamada por ele sobre
    eventos que ele já consome, e nada do que ela vê é passado à estratégia.

CUSTO (medido na base de 51 trades, 4 sessões)
    34.652 mids dentro das janelas de posição (mediana 313/trade)
    346.520 ticks dentro das mesmas janelas (mediana 3.130/trade)
    MAE/MFE por trade: dezenas de milhares de ticks -> 1 linha de 9 campos.
"""

from .amostra import AmostraDeTrade, CapturaDeTrade, CaminhoDoTrade, ResumoTick
from .agressao import (AgressaoEntre, JanelaDeAgressao, agressao_na_entrada,
                       desequilibrio)
from .estado_a9 import EstadoNaEntrada, tirar_foto

__all__ = ["AmostraDeTrade", "CapturaDeTrade", "ResumoTick", "CaminhoDoTrade",
           "AgressaoEntre", "JanelaDeAgressao", "agressao_na_entrada",
           "desequilibrio", "EstadoNaEntrada", "tirar_foto"]
