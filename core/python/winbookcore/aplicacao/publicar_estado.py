"""Caso de uso: montar o snapshot de estado que vai para o app.

RESPONSABILIDADE
    Juntar três fontes num dict com o contrato do WebSocket:
      - o último snapshot do book (mid, bid, ask, ladder);
      - o estado da sessão A9 (zonas, alvo, stop, posição, trades, stats);
      - os contadores de coleta e de arquivo.

O QUE ELE NÃO FAZ
    Não serializa JSON (isso é do adaptador WS), não abre socket, não lê banco.
    Por isso é testável com um dict de retorno de dublês.

INVARIANTE DO CONTRATO (o app quebra se mudar)
    `ts` em SEGUNDOS; `ladder` = [[lado, preco, volume], ...] com bid primeiro;
    `pernadas` é CONTAGEM (int), não a lista; `sigma` é número ou null.
    Ver `app/renderer/nucleo/contrato.js` — ele descarta frame sem `ts`.
"""
from __future__ import annotations

from ..dominio.lado import Lado
from ..dominio.mercado import Snapshot
from ..portas.saidas import Relogio


def _ladder_para_contrato(snap: Snapshot | None) -> list[list]:
    if snap is None:
        return []
    # bid do melhor para o pior, depois ask do melhor para o pior: a mesma
    # leitura de cima para baixo que o bookmap desenha.
    return [[int(lado), preco, vol] for lado, preco, vol in snap.por_lado()]


def montar_estado(snap: Snapshot | None, estado_a9: dict, agressao: tuple[int, int],  # noqa: PLR0913
                  stats_coleta: dict, stats_arquivo: dict,
                  ciclo_ms: float = 0.0, ciclos: int = 0,
                  # RISCO (02/12/2026). Opcional para não quebrar chamadores
                  # antigos (replay, testes). `None` = camada não ligada; o
                  # painel trata como "sem risco armado", não como liberado.
                  risco: dict | None = None,
                  # Percentis do ciclo (02/12/2026). Opcionais para não
                  # quebrar chamadores antigos (replay, testes), mas o painel
                  # precisa deles: `ciclo_ms` sozinho é UM instante, e a
                  # decisão de arquitetura depende da CAUDA.
                  ciclo_p50: float | None = None,
                  ciclo_p95: float | None = None,
                  ciclo_p99: float | None = None,
                  watchdog: dict | None = None,
                  relogio: Relogio | None = None,
                  volume_agressao: tuple[float, float] | None = None,
                  microestrutura: dict | None = None,
                  vol_por_segundo: list | None = None) -> dict:
    """Dict completo do contrato. Puro: não toca em I/O.

    `microestrutura` vem de `RastreadorMicroestrutura.leitura().como_dict()`.
    É opcional para não quebrar chamadores antigos (testes, replay): quando
    ausente a chave existe e vem `None`, nunca omitida — contrato estável é
    o que o app depende.
    """
    import time
    agora = (relogio or time.time)()

    ts = snap.ts.timestamp() if snap is not None else agora
    mid = snap.mid if snap is not None else None
    bid = snap.bid if snap is not None else None
    ask = snap.ask if snap is not None else None
    spread = (ask - bid) if (bid is not None and ask is not None) else None

    return {
        "ts": ts,
        "mid": mid,
        "bid": bid,
        "ask": ask,
        "spread": spread,
        "ladder": _ladder_para_contrato(snap),
        "zonas": estado_a9["zonas"],
        "pernadas": estado_a9["pernadas"],
        "pernada_mediana": estado_a9.get("pernada_mediana"),
        "alvo": estado_a9["alvo"],
        "stop": estado_a9["stop"],
        "posicao": estado_a9["posicao"],
        "trades": estado_a9["trades"],
        "stats": estado_a9["stats"],
        "sigma": estado_a9["sigma"],
        # CONTRATO: `ponte` é LIGA/DESLIGA (boolean). Antes ia o texto interno
        # (desligada|ligando|ligada) e o app tratava texto; a faixa de aviso
        # chegou a acender com tudo funcionando.
        "ponte": estado_a9.get("ponte") == "ligada",
        "ponte_estado": estado_a9.get("ponte", "ligada"),
        "ativo": estado_a9["ativo"],
        "modo": estado_a9["modo"],
        "ponte_erro": estado_a9.get("ponte_erro"),
        # DUAS UNIDADES DIFERENTES, com nomes diferentes de propósito:
        #   `agressao`     = CONTAGEM de negócios — é o que a REGRA usa
        #                    (`AGRESSAO_MIN=50`, `FATOR=1.5`: A9 medido assim);
        #   `volAgressivo` = VOLUME real negociado — é o que o bookmap DESENHA.
        # Antes `volAgressivo` repetia a contagem: o painel mostrava ~2x o
        # volume real que existe na fita (medido 19/11: 319 vs 151).
        "agressao": list(agressao),
        "volAgressivo": {"compra": round(volume_agressao[0], 1) if volume_agressao else 0.0,
                         "venda": round(volume_agressao[1], 1) if volume_agressao else 0.0},
        # VOLUME POR SEGUNDO — o que o bookmap deve desenhar por coluna.
        #
        # `volAgressivo` acima é a soma de uma JANELA MÓVEL de 30 s. Plotar
        # isso em cada coluna produz rampa: a janela vai expirando e o valor
        # cai sozinho, mesmo sem o mercado mudar; e as colunas do presente
        # ficam vazias enquanto a janela não enche.
        #
        # `volPorSegundo` é discreto: `[[epoch_s, compra, venda], ...]` do mais
        # antigo ao mais recente. Cada coluna do bookmap pega o balde do SEU
        # segundo — zero rampa, zero vazio à direita.
        #
        # Lista de listas (não dict) porque a ordem importa e o JSON fica
        # menor: dict com chave numérica vira string no JSON e o app teria de
        # reordenar a cada frame.
        # EM DÉCIMOS INTEIROS (09/12/2026 — medido)
        #
        #   Antes: `round(c, 1)` → floats como 10.5. Medido no payload real
        #   desta lista (300 segundos, 69% do frame inteiro):
        #       float  -> 7.276 B medidos
        #       int x10 -> 6.718 B medidos com valores realistas
        #   MEDIDO DEPOIS, com dados do projeto: 8,2% desta lista, ~5,7% do
        #   frame. A estimativa anterior (30%) supunha mais casas decimais do
        #   que os valores reais têm. O ganho é menor que o anunciado, mas é
        #   positivo e sem dependência nova — e o Protobuf, medido, também
        #   só economiza ~9%.
        #
        #   O app divide por 10 ao ler (contrato.ts:volPorSegundo).
        #
        #   "décimos" no nome, não no comentário: quem ler o JSON na unha
        #   tem de saber que 105 é 10,5.
        "volPorSegundo": [[int(s), int(round(c * 10)), int(round(v * 10))]
                          for s, c, v in (vol_por_segundo or [])],
        "coleta": stats_coleta,
        "arquivo": stats_arquivo,
        "motor": {"ciclo_ms": round(ciclo_ms, 2), "ciclos": ciclos,
                  # Janela móvel (~30 s). None até o laço encher — "não sei"
                  # é honesto, 0.0 não é.
                  "ciclo_p50": ciclo_p50, "ciclo_p95": ciclo_p95,
                  "ciclo_p99": ciclo_p99,
                  # None quando não há watchdog (replay, testes). O app
                  # trata None como "sem informação", não como "saudável".
                  "watchdog": watchdog},
        # MOTOR DE MICROESTRUTURA (Fase 3, 21/11/2026).
        # Volume Profile (sessão + D-1), Delta, Microprice, Book Skew, OFI e
        # detectores de absorção/exaustão. Calculado em O(1) por evento no
        # `RastreadorMicroestrutura`; aqui só se COPIA o retrato.
        # Chave sempre presente: `None` quando o motor não foi passado.
        "microestrutura": microestrutura,
        "erro": estado_a9.get("erro"),
        # RISCO (02/12/2026): por que a entrada está (ou não) liberada.
        # `None` = camada desligada. `permitido` é o veredito do ÚLTIMO
        # ciclo — não uma promessa de que segue liberado.
        "risco": risco,
        # HÁ QUANTO TEMPO O DADO PAROU (segundos), ou null se está fluindo.
        #
        # POR QUE ESTE CAMPO EXISTE
        #   Medido em 19/11, com o mercado fechado às 18:25: o app mostrava
        #   `ponte=true, ativo=true, mid=167567.5` e o book a 0 snapshot/s. Tudo
        #   verde com preço congelado — o pior erro possível num painel que o
        #   operador usa para decidir.
        #
        #   O core JÁ sabia (`leitura_muda`, log "ponta sem dado"), mas fechava e
        #   reabria a leitura em ciclo de 3 s, e o app sempre lia o instante
        #   "religado". Este campo leva o fato até a tela, calculado aqui (que é
        #   onde o relógio e o `snap` estão), sem o app precisar inferir.
        #
        #   `ts` é o do SNAPSHOT, não `agora`: com o book parado, `agora - ts`
        #   cresce sozinho e é exatamente o número que o operador quer ver.
        "sem_dado_s": (round(max(0.0, agora - ts), 1) if mid is not None else None),
    }


__all__ = ["montar_estado", "Lado"]
