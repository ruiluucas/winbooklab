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
    # P0 (09/12/2026) — DIÁRIO LIMPO NÃO SIGNIFICA CONTA ZERADA.
    #
    #   Antes: `if not pendentes: return []`. Se o processo caía DEPOIS do
    #   retcode 10009 e ANTES de `diario.atualizar`, existia posição real
    #   aberta na corretora, o diário estava limpo, e o core subia com
    #   `posicao=None`. A próxima entrada abria uma SEGUNDA posição —
    #   exposição dobrada, invisível, sem nenhum erro.
    #
    #   Só a corretora sabe se há posição. Perguntar sempre é o único jeito
    #   de trocar "não sei" por "sei". O custo é uma chamada no boot.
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
        # Com pendentes, a mensagem fala delas; sem pendentes, a conta
        # inteira está às cegas — e isso também tem de aparecer.
        sessao.estado_indeterminado = {
            "etapa": ",".join(sorted({p.etapa for p in pendentes})),
            "erro": (f"{len(pendentes)} intencao(oes) sem desfecho no reinicio"
                     if pendentes else "corretora nao respondeu no boot"),
            "motivo": "positions_get indisponivel no boot",
            "desde": pendentes[0].criada_em if pendentes else None,
        }
        sessao.ultimo_erro = (
            f"BOOT: {len(pendentes)} ordem(ns) sem desfecho conhecido e a "
            f"corretora nao respondeu. Conferir a mao antes de operar."
            if pendentes else
            "BOOT: corretora nao respondeu — nao da para afirmar que a conta "
            "esta zerada. Conferir a mao antes de operar.")
        log.error("[boot] %s", sessao.ultimo_erro)
        return pendentes

    if abertas:
        # POSIÇÃO ABERTA NA CORRETORA QUE O CORE NÃO CONHECE (09/12/2026).
        #
        #   Dois casos, mesma gravidade, mensagens diferentes:
        #   (a) havia intenção pendente → provavelmente executou e a resposta
        #       se perdeu;
        #   (b) NÃO havia — o crash engoliu a escrita do diário. É o P0: antes
        #       desta correção o boot nem chegava a perguntar.
        #   Em ambos NÃO se envia nada; marca para o operador olhar.
        if pendentes:
            etapa = ",".join(sorted({p.etapa for p in pendentes}))
            erro = f"{len(pendentes)} intencao(oes) pendente(s)"
            desde = pendentes[0].criada_em
        else:
            etapa = "boot"
            erro = "posicao aberta na corretora sem intencao no diario"
            desde = None
        sessao.estado_indeterminado = {
            "etapa": etapa,
            "erro": erro,
            "motivo": f"corretora tem {len(abertas)} posicao(oes) aberta(s)",
            "desde": desde,
        }
        sessao.ultimo_erro = (
            f"BOOT: a corretora tem {len(abertas)} posicao(oes) aberta(s) "
            f"que o estado virtual NAO conhece"
            + (f" e {len(pendentes)} ordem(ns) sem desfecho"
               if pendentes else " (e nenhuma intencao no diario — o crash "
                                 "engoliu o registro)")
            + ". Nenhuma ordem foi enviada. Conferir a mao: uma nova entrada "
              "dobraria a exposicao.")
        log.error("[boot] %s", sessao.ultimo_erro)
        return pendentes

    # Corretora sem posição aberta E diário limpo: o caso normal de boot.
    # Não há o que revisar e NÃO se escreve erro — mensagem de boot normal
    # vira ruído permanente no painel (o operador lê "0 ordens sem desfecho"
    # toda vez que sobe).
    if not pendentes:
        return []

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
