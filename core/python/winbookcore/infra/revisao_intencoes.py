"""Revisão das intenções pendentes no boot — sem reenviar nada.

POR QUE (02/12/2026 — P0.1)
    Diário sem leitura é arquivo morto. O valor está em o BOOT perguntar: "há
    ordem que tentei e nunca soube o desfecho?". Se houver, o estado virtual
    pode estar divergente da corretora desde antes do reinício.

POR QUE NÃO REENVIA
    Com resultado desconhecido, o retry pode DUPLICAR a posição. Fechar ou
    abrir exposição assim é decisão de operador, olhando a corretora — não de
    um `for` no boot. Aqui só se detecta e se deixa visível.
"""
from __future__ import annotations

import logging

log = logging.getLogger("core.revisao_intencoes")


def _revisa_intencoes_pendentes(app) -> list:
    """Consulta a corretora sobre intenções sem desfecho. Devolve as achadas.

    Nunca levanta: uma revisão que falha não pode impedir o boot. O que se
    ganha é visibilidade; o pior desfecho aqui é "não deu para verificar",
    que é dito explicitamente no estado.
    """
    decidir = getattr(app, "decidir", None)
    diario = getattr(decidir, "diario", None) if decidir else None
    sessao = getattr(app, "sessao", None)
    if diario is None or sessao is None:
        return []

    try:
        pendentes = diario.pendentes()
    except Exception as e:  # noqa: BLE001
        log.error("[boot] nao consegui ler intencoes pendentes: %s", e)
        return []
    if not pendentes:
        return []

    executor = getattr(decidir, "executor", None)
    consulta = getattr(executor, "posicoes", None) if executor else None
    abertas = None
    if callable(consulta):
        try:
            abertas = consulta()
        except Exception as e:  # noqa: BLE001
            log.error("[boot] positions_get falhou na revisao: %s", e)
            abertas = None

    if abertas is None:
        # Não deu para conferir. Dizer isso é melhor que assumir zerado.
        sessao.estado_indeterminado = {
            "etapa": ",".join(sorted({p.etapa for p in pendentes})),
            "erro": f"{len(pendentes)} intencao(oes) sem desfecho no reinicio",
            "motivo": "positions_get indisponivel no boot",
            "desde": pendentes[0].criada_em,
        }
        sessao.ultimo_erro = (
            f"BOOT: {len(pendentes)} ordem(ns) sem desfecho conhecido e a "
            f"corretora nao respondeu. Conferir a mao antes de operar.")
        log.error("[boot] %s", sessao.ultimo_erro)
        return pendentes

    if abertas:
        # Há posição aberta e havia intenção pendente: provavelmente executou
        # e a resposta se perdeu. NÃO envia nada — só marca para o operador.
        sessao.estado_indeterminado = {
            "etapa": ",".join(sorted({p.etapa for p in pendentes})),
            "erro": f"{len(pendentes)} intencao(oes) pendente(s)",
            "motivo": f"corretora tem {len(abertas)} posicao(oes) aberta(s)",
            "desde": pendentes[0].criada_em,
        }
        sessao.ultimo_erro = (
            f"BOOT: {len(pendentes)} ordem(ns) sem desfecho e a corretora "
            f"tem {len(abertas)} posicao(oes) aberta(s). Estado virtual NAO "
            f"foi alterado e nenhuma ordem foi enviada. Conferir a mao.")
        log.error("[boot] %s", sessao.ultimo_erro)
        return pendentes

    # Corretora sem posição aberta: as pendentes não viraram posição.
    # NÃO se assume "falharam" — pode ter aberto e fechado (aí só o histórico
    # diria). Fecha como indeterminada, que é a leitura honesta.
    for p in pendentes:
        try:
            if p.estado == "criada":
                p.transita("indeterminada",
                           erro="reinicio com intencao sem desfecho; "
                                 "corretora sem posicao aberta")
                diario.atualizar(p)
        except Exception as e:  # noqa: BLE001
            log.error("[boot] nao consegui atualizar %s: %s", p.id, e)
    sessao.ultimo_erro = (
        f"BOOT: {len(pendentes)} ordem(ns) sem desfecho; corretora sem "
        f"posicao aberta. Marca das como indeterminadas — conferir o "
        f"historico de negocios se houver duvida.")
    log.warning("[boot] %s", sessao.ultimo_erro)
    return pendentes
