"""Cursor da fita: consome `copy_ticks_from` sem perder nem duplicar negócio.

O PROBLEMA QUE ELE RESOLVE
    O coletor antigo lia `symbol_info_tick` (polling do ÚLTIMO tick) e
    descartava o repetido com `if t.time_msc != ant`. Isso tem dois defeitos,
    e os dois são silenciosos:

      1. RAJADA: dois negócios no mesmo milissegundo nunca são vistos. O
         segundo é "o mesmo time_msc", então é jogado fora. Numa varredura de
         book (vários lotes no mesmo ms) o Delta perde justamente a parte
         agressiva.
      2. SALTO: entre dois polls podem passar centenas de negócios. O
         `symbol_info_tick` não tem buffer — o que não foi lido na janela
         some. Só o último sobrevive.

    `copy_ticks_from` resolve (2) porque devolve a JANELA, não o instante. O
    cursor resolve (1) porque deduplica por identidade do negócio, não por
    `time_msc` — e conta ocorrências, então dois negócios genuinamente
    idênticos no mesmo ms entram os dois.

COMO DEDUPLICA
    Assinatura `(time_msc, last, volume_real, flags)`: tudo que o servidor
    garante estável para um negócio. Guarda-se o número de ocorrências vistas
    daquela assinatura no último ms completo. No próximo poll, o primeiro `k`
    itens com a mesma assinatura já foram contados — os `k` seguintes são
    novos.

POR QUE NÃO DEDUPLICAR POR `time_msc` SOZINHO
    Porque o defeito do coletor antigo era exatamente esse.

POR QUE NÃO REBUSCAR SEMPRE A JANELA TODA E COMPARAR TUDO
    Custo O(janela) por poll com até 2000 itens a 20 Hz. O cursor por
    assinatura é O(n_novos) no caso comum — os polls quase sempre trazem
    poucos negócios, porque o intervalo (50 ms) é menor que a rajada.
"""
from __future__ import annotations

from collections import defaultdict

#: Quantos ms para trás refazer a busca. `copy_ticks_from` recebe SEGUNDOS;
#: pedir 1 s a menos garante que o último ms conhecido venha na janela e possa
#: ser desambiguado por contagem.
FOLGA_S = 1

#: Quantos segundos para trás pedir a cada poll.
#:
#: De 3 s para 1 s (23/11/2026). Com 3 s de janela a 123 ticks/s o MT5
#: devolvia ~370 negócios por poll e batia no teto de `COUNT_TICKS`, que
#: re-serializa tudo a cada chamada. 1 s ≈ 123 negócios, cabe em 150 com
#: folga e o poll fica curto. A desambiguação de repetidos é do `novos()`,
#: então sobreposição não duplica nada.
JANELA_PEDIDO_S = 1

#: Índices na tupla que a ponte devolve.
#: (time, bid, ask, last, volume, time_msc, flags, volume_real)
I_TIME, I_BID, I_ASK, I_LAST, I_VOL, I_MS, I_FLAGS, I_VOL_REAL = range(8)

#: Margem (ms) somada ao RTT para declarar um `time_msc` FECHADO (07/12/2026).
#:
#: POR QUE (07/12/2026 — -0,27% de volume medido em minutos SEM queda)
#:     O cursor desambiguava o último ms por CONTAGEM: guardava quantas
#:     ocorrências da assinatura tinha visto e, no poll seguinte, só aceitava
#:     as que excediam. Isso deduplica certo quando o lote do último ms chega
#:     numa ENTREGA só — e perde a diferença quando ele chega em duas.
#:
#:     MEDIDO (banco de 07/12, 350.437 linhas): minuto 10:10 tem 5.594 ticks
#:     contra 5.596 do MT5 (dif -2). O minuto estava COBERTO (60/60 s) e o
#:     cursor nunca foi esquecido ali — não houve queda. Logo, os 2 negócios
#:     foram descartados pelo cursor ou pela chave do banco, não por lacuna.
#:
#: O DESAMBIGUADOR (`CursorFita._fechado`)
#:     Não dá para distinguir "mesma assinatura repetida na entrega" de "dois
#:     negócios iguais" só com o conteúdo. Mas o MT5 entrega ticks atrasados
#:     de até ~50 ms (o `_pagina_o_resto` já passou de 60 ms nos comentários).
#:     Depois disso, um lote idêntico é RE-ENTREGA, e a contagem antiga vale.
#:
#:     120 ms cobre ~2× o pior atraso observado. Passou da janela, o ms está
#:     FECHADO: contagem inteira vira dedupe. Dentro da janela, cada
#:     ocorrência nova é aceita como negócio — e se for duplicata real, a
#:     chave natural do banco (`symbol,time_msc,t_recv_ns`) e o próprio
#:     re-poll do MT5 a colapsam.
MARGEM_FECHAMENTO_MS = 120.0
MARGEM_FECHAMENTO_NS = 120_000_000

#: Quem RECEBE ticks atrasados da entrega anterior. Só o (ou os) últimos
#: `time_msc` do poll anterior pode estar incompleto; todo ms anterior a eles
#: já chegou inteiro e um lote idêntico é re-entrega, não negócio novo.
#:
#: MEDIDO 07/12 no dublê (32 negócios empatados num ms, lote reentregue a cada
#: 50 ms): sem a lista de abertos, o re-poll INSISTIA naquele ms enquanto ele
#: estivesse dentro dos 120 ms, e cada poll aceitava 1 negócio FALSO. Com a
#: lista, a segunda entrega não acha ms aberto e ACEITA ZERO — e o cursor
#: volta a avançar, que é o que impede o laço de travar.
ABERTOS_MAX = 4

#: Teto de `time_msc` guardados para o desambiguador. Só os abertos e o
#: último entregue precisam sobreviver entre polls.
JANELA_FECHAMENTO_MS = 2000


class CursorFita:
    """Traduz `copy_ticks_from` em fluxo de negócios sem perda nem repetição.

    Uso típico na thread:

        cur = CursorFita()
        while rodando:
            lote = cliente.copy_ticks_from(cur.desde(), count=2000)
            for t in cur.novos(lote):
                aplicar(t)

    `ultimo_msc` em 0 significa "nunca leu": a primeira chamada devolve tudo
    que o servidor tiver na janela, e `novos()` aceita tudo. Semear isso no
    start do dia evita perder a abertura.

    FUSO DO SERVIDOR (bug de 23/11/2026 — coleta parada)
        `copy_ticks_from` compara `from` com o relógio DO SERVIDOR MT5, que
        aqui roda 3 h atrás do relógio local (UTC vs BRT). Usar `time.time()`
        local fazia a busca começar no FUTURO e o MT5 devolver 0 negócios —
        indistinguível de "mercado parado", e a thread do tick morria em loop
        tentando reconectar.

        `ultimo_time_s`/`desde()` são baseados no `time` dos negócios que o
        servidor devolveu, nunca no relógio local. Enquanto não houver negócio,
        `desde()` devolve `fallback_s` (calculado pelo chamador com o offset
        medido), e não o relógio local.
    """

    def __init__(self, fallback_s: int = 0) -> None:
        self.ultimo_msc = 0
        self.ultimo_time_s = 0
        #: Segundo atual NO RELÓGIO DO SERVIDOR. Quem lê atualiza a cada poll;
        #: é a base de `desde()`. Zero = ainda não medido, usa `fallback_s`.
        self.agora_s = 0
        #: Segundo a usar quando ainda não há negócio conhecido. Quem cria
        #: passa aqui `agora_do_servidor` — não `time.time()`.
        self.fallback_s = int(fallback_s or 0)
        # time_msc -> {assinatura: ocorrências já consumidas}. Guarda os ms
        # ABERTOS (os últimos entregues, que ainda recebem atrasado) — não só
        # o último. Ver `_fechado`.
        self._vistos: dict[int, dict[tuple, int]] = {}
        #: Instante (ns monotônico) em que `novos()` foi chamado pela última
        #: vez. `None` = ainda não houve poll: o primeiro lote é aceito por
        #: inteiro, como sempre foi (semear no start).
        self._agora_ultimo_poll_ns: int | None = None
        #: Os últimos `time_msc` da entrega anterior — os únicos que ainda
        #: podem receber negócios atrasados. Ver `_fechado`.
        self._abertos: frozenset[int] = frozenset()
        #: Segundo até onde a coleta afirma ter COBERTO, pelo lado do DADO
        #: (último `time_msc // 1000` aceito). Piso de `coberto_ate_s()`.
        self.coberto_s = 0
        self.total = 0

    # ------------------------------------------------------------- cursor
    def desde(self) -> int:
        """Segundo epoch (relógio DO SERVIDOR) a pedir ao MT5.

        Pede `agora - JANELA_PEDIDO_S`, e não o segundo do último negócio.

        BUG CORRIGIDO (23/11/2026 — coleta travava em ~500-1500 negócios)
            Antes: `desde()` devolvia o segundo do último aceito. Com
            `COUNT_TICKS=500`, o MT5 devolve os 500 negócios MAIS ANTIGOS a
            partir daquele segundo. Num pico (abertura, leilão), há mais de
            500 negócios no mesmo segundo: a lista enchia com os antigos, os
            novos ficavam no FIM e nunca chegavam. `novos()` descartava tudo
            e o cursor não avançava — a thread ficava re-lendo o mesmo lote
            para sempre. Medido: 500 ticks e congelamento, sem erro.

            Segunda tentativa que também falhou: recuar 1 s (`- FOLGA_S`).
            Mesmo efeito, janela ainda mais atrás.

        Pede uma janela CURTA terminando no relógio do SERVIDOR. A
        desambiguação de repetidos continua sendo do `novos()` (assinatura +
        contagem), então repetir negócios na janela não duplica nada.

        `agora_s` é o segundo ATUAL medido no servidor (ver
        `FonteMT5.agora_servidor`), não o do último negócio: se o mercado
        parou de negociar, o do último negócio ficaria velho e a janela
        congelaria junto.
        """
        base = int(self.agora_s) if self.agora_s else (
            self.ultimo_time_s or int(self.fallback_s))
        if not base:
            return 0
        return max(0, base - JANELA_PEDIDO_S)

    # ----------------------------------------------------------- consumo
    def _agora_poll_anterior(self) -> int | None:
        """Fim do poll ANTERIOR, em ns monotônicos (07/12/2026).

        O lote que está chegando agora foi lido pelo MT5 durante o poll
        anterior, que terminou em `inicio_anterior + rtt_anterior`. Comparamos
        o `time_msc` com esse instante para dizer se o ms já estava no passado
        quando o MT5 fez a leitura — ou seja, se ele chegou INTEIRO então.
        """
        if self._agora_ultimo_poll_ns is None:
            return None
        return self._agora_ultimo_poll_ns

    def _fechado(self, msc: int, fim_poll_anterior_ns: int | None) -> bool:
        """O `time_msc` já chegou inteiro antes? Então é re-entrega, não negócio novo.

        TIMESTAMP IGUAL NÃO É DUPLICATA (07/12/2026 — medido)
            Dois negócios no MESMO milissegundo, mesmo preço e mesmo lote, são
            duas execuções. O MT5 só carimba em ms; numa varredura vários
            lotes caem no mesmo ms. Descartar "o igual" apaga volume real — é
            o defeito que o `CursorFita` nasceu para corrigir.

            Mas o re-poll do MT5 REENTREGA o mesmo lote: sem dedupe, o mesmo
            negócio entra duas vezes. A distinção não está no conteúdo (é
            idêntico) — está em QUEM PODE RECEBER MAIS:

              - o último (ou últimos) ms da entrega anterior pode ganhar
                negócios atrasados. Ele está ABERTO: cada ocorrência nova é
                negócio novo, e a re-entrega do que já foi aceito é dedupe por
                contagem (o `consumido` do laço).
              - ms anterior aos abertos: já chegou inteiro. O cursor não
                consegue provar contagem (só guarda o último ms), então NAO
                aceita nada daquele ms. Um ms ANTIGO que reaparece é
                re-entrega; aceitar "porque não lembro" seria duplicar.

            `ABERTOS_MAX` limita quantos ms ficam abertos (rajada pode empatar
            em vários). Fora deles, `msc <= agora + MARGEM` prova que o ms é
            do passado recente — negócio dele que não é o último não existe
            mais para o feed.
        """
        if fim_poll_anterior_ns is None:
            # Primeiro poll da sessão (ou após `esquecer()`): não há referência
            # temporal. Aceita tudo — é como o cursor sempre fez no start.
            return False
        if msc in self._abertos:
            # O ÚLTIMO ms entregue pode receber negócios atrasados (o feed
            # completa a rajada com poucos ms de atraso). Ele continua aberto
            # até que entre um ms novo E a margem passe. A re-entrega do que
            # já foi aceito é resolvida por CONTAGEM logo na primeira passada,
            # não aqui — por isso "<=" e não "<": dois negócios idênticos no
            # mesmo ms entram os dois, e só eles.
            return False
        if msc < self.ultimo_msc:
            # TENTATIVA REVERTIDA (07/12/2026) — registrada para não repetir
            #
            #   Medi o feed (224.324 linhas): 86,5% avançou, 13,5% mesmo ms,
            #   e apenas 2 linhas (0,0009%) fora de ordem. Concluí que o feed
            #   é monotônico e troquei este `return True` por `return False`,
            #   argumentando que aceitar demais é barato (a UNIQUE do banco
            #   barra) e rejeitar demais é irrecuperável.
            #
            #   ERRADO. A UNIQUE só barra se `t_recv_ns` e `ts` também
            #   coincidirem — e eles são gerados de novo a cada poll. Medido
            #   com a mudança aplicada: `test_once_entrega_varios_ms...`
            #   devolveu [1000, 1001, 1003] onde deveria devolver [1003] —
            #   DUPLICOU ms já fechados em todo poll. A re-entrega não é
            #   barrada pelo banco; ela entra.
            #
            #   A premissa original está certa: o cursor não guarda contagem
            #   de ms antigo, então aceitar "porque não lembro" é duplicar.
            #   O preço é perder o atrasado — e os 2 de 224.324 mostram que
            #   esse preço é baixo.
            #
            #   Lição: o custo de aceitar não é uma linha barrada. É uma
            #   linha GRAVADA. A assimetria que eu supus não existe.
            return True
        return msc * 1_000_000 <= fim_poll_anterior_ns + MARGEM_FECHAMENTO_NS

    def novos(self, lote, *, agora_ns: int | None = None) -> list:
        """Filtra o lote: devolve só os negócios ainda não consumidos.

        Ordena por `time_msc` (o MT5 já devolve ordenado; ordenar de novo é
        barato e protege contra lote fora de ordem).

        `agora_ns` (07/12/2026): instante monotônico em que o poll começou,
        MEDIDO PELO CHAMADOR. O domínio não lê relógio (regra de
        `test_arquitetura`): sem o argumento, o desambiguador trata como
        "primeiro poll" e aceita o lote inteiro — mais negócios, nunca menos.
        """
        if not lote:
            return []
        ordenado = sorted(lote, key=lambda t: int(t[I_MS]))

        fim_anterior = self._agora_poll_anterior() if agora_ns is not None else None
        fechado = self._fechado if agora_ns is not None else (lambda m, f: False)

        # 1) O que já foi consumido, POR ms — não só o último.
        #    A versão até 07/12 guardava só o último ms e, para qualquer ms
        #    anterior, descartava tudo. Isso fechava os dois lados errados:
        #    perdia negócio num ms antigo que ainda recebia atrasados e
        #    DUPLICAVA o ms reentregue quando ele não era o último.
        consumido = dict(self._vistos)
        contador: dict[int, dict[tuple, int]] = {}
        saida = []
        ultimo_lote = int(ordenado[-1][I_MS])

        for t in ordenado:
            msc = int(t[I_MS])
            if msc < self.ultimo_msc and not fechado(msc, fim_anterior):
                # ms ANTIGO que ainda está aberto: pode receber atrasado.
                pass
            elif msc < self.ultimo_msc and msc != ultimo_lote:
                continue                      # fechado e já passou: re-entrega
            contagem = contador.setdefault(msc, defaultdict(int))
            assinatura = (msc, float(t[I_LAST]), float(t[I_VOL_REAL]),
                          int(t[I_FLAGS]))
            contagem[assinatura] += 1
            # CONTAGEM SEMPRE, NÃO SÓ QUANDO FECHADO (07/12/2026)
            #   Antes o ms ABERTO aceitava tudo — e o re-poll, que reentrega
            #   o lote com este ms no FIM da lista, duplicava o que já tinha
            #   entrado. Medido no dublê: 37 aceitos de 32. Contar também no
            #   aberto preserva o que importa: dois negócios genuínos no mesmo
            #   ms, mesmo preço e mesmo lote aparecem DUAS vezes no lote e
            #   entram os dois (o `consumido` começa vazio; o contador passa
            #   de 1 e 2). A diferença para o fechado é o que o `consumido`
            #   tem para o ms: para o aberto, só o que foi aceito antes.
            if contagem[assinatura] <= consumido.get(msc, {}).get(assinatura, 0):
                continue
            saida.append(t)

        if not saida:
            return []

        # 2) Recalcula o estado a partir dos negócios ACEITOS e do lote.
        novo_msc = max(int(t[I_MS]) for t in saida)
        novo_time = max(int(t[I_TIME]) for t in saida)
        # Contagem do lote inteiro, por ms: é a memória que o próximo poll usa.
        vistos: dict[int, dict[tuple, int]] = {}
        for t in ordenado:
            msc = int(t[I_MS])
            assinatura = (msc, float(t[I_LAST]), float(t[I_VOL_REAL]),
                          int(t[I_FLAGS]))
            vistos.setdefault(msc, {})
            vistos[msc][assinatura] = vistos[msc].get(assinatura, 0) + 1
        # Mantém a memória dos ms ABERTOS que continuam abertos e saíram do
        # lote (o MT5 manda só o que mudou); os fechados não voltam.
        for msc in self._abertos:
            if msc not in vistos and msc in self._vistos:
                vistos[msc] = self._vistos[msc]
        self._vistos = vistos
        self.ultimo_msc = novo_msc
        self.ultimo_time_s = max(self.ultimo_time_s, novo_time)
        self.total += len(saida)

        # 3) Abertos: só o ÚLTIMO ms entregue pode receber atrasado. Um ms
        #    antigo que está aberto é justamente o que precisa de contagem
        #    por assinatura — e o próximo lote o traz com a contagem certa.
        if agora_ns is not None:
            ultimo = max(vistos) if vistos else 0
            self._abertos = frozenset(
                {ultimo} if ultimo and not fechado(ultimo, agora_ns) else set())
            self._agora_ultimo_poll_ns = agora_ns
            # Poda: só os abertos precisam de memória entre polls. Um ms
            # FECHADO e fora do lote atual não pode mais ser verdade —
            # guardá-lo só faria `consumido` crescer com o dia.
            self._vistos = {m: c for m, c in vistos.items()
                            if m in self._abertos or m == self.ultimo_msc}
        return saida

    # ------------------------------------------------- cobertura do dado
    def atualizar_cobertura(self) -> None:
        """Avança a cobertura até o SEGUNDO do último negócio aceito.

        POR QUE ESTE CAMPO É SEPARADO DO `ultimo_time_s` (07/12/2026)
            O lote típico não alcança o relógio: numa rajada o MT5 entrega os
            negócios mais antigos do segundo e os recentes vêm no poll
            seguinte. O coletor marcava cobertura em `agora_s` — e quando a
            ponte reconectava logo DEPOIS do último tick com lotes cheios, o
            "buraco" calculado era zero:

                MEDIDO 07/12, minutos 10:36 e 10:42 — LACUNA declarada de 62 s
                cada, com ZERO tick recuperado. O MT5 tinha os 62 ticks; o
                plano vazio fez o coletor pedir nada.

            `coberto_s` é o piso: até o segundo do último dado real. O teto é
            o relógio — e só quando houve lote, porque lote vazio não é
            evidência de nada (a correção de `marcar_coberto(tem_dado=False)`).
        """
        if self.ultimo_msc <= 0:
            return
        self.coberto_s = max(self.coberto_s, self.ultimo_msc // 1000)

    def coberto_ate_s(self) -> int:
        """Até que segundo a coleta pode afirmar que cobriu.

        `max(dado, relógio)`: o dado garante o piso; o relógio só conta
        quando o poll trouxe alguma coisa (ver `atualizar_cobertura`).
        """
        base = self.coberto_s or self.ultimo_time_s
        return max(base, int(self.agora_s or 0))

    def esquecer(self) -> None:
        """Zera o cursor. Chamar na virada de dia: o novo pregão não tem
        relação de identidade com o anterior.

        `_visto_em_ns`/`_agora_ultimo_poll_ns`: o desambiguador temporal
        (07/12/2026) também esquece. Depois de uma queda, o relógio de antes
        não diz nada sobre o que chega agora — e manter o watermark faria o
        primeiro lote pós-reconexão ser deduplicado contra um poll velho.
        """
        self.ultimo_msc = 0
        self.ultimo_time_s = 0
        self._vistos.clear()
        self._agora_ultimo_poll_ns = None
        self._abertos = frozenset()
        self.coberto_s = 0
