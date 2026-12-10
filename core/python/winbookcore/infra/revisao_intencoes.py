from __future__ import annotations

import logging

log = logging.getLogger("core.revisao_intencoes")

def _revisa_intencoes_pendentes(app) -> list:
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

    if not pendentes:
        return []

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
