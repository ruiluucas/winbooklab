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
        # time_msc -> {assinatura: ocorrências já consumidas}
        self._vistos: dict[int, dict[tuple, int]] = {}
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
    def novos(self, lote) -> list:
        """Filtra o lote: devolve só os negócios ainda não consumidos.

        Ordena por `time_msc` (o MT5 já devolve ordenado; ordenar de novo é
        barato e protege contra lote fora de ordem).
        """
        if not lote:
            return []
        ordenado = sorted(lote, key=lambda t: int(t[I_MS]))

        # 1) Quais assinaturas já foram consumidas no último ms?
        consumido = self._vistos.get(self.ultimo_msc, {}) if self.ultimo_msc else {}
        contador: dict[tuple, int] = defaultdict(int)
        saida = []

        for t in ordenado:
            msc = int(t[I_MS])
            if msc < self.ultimo_msc:
                continue                      # já passou: descarta
            if msc == self.ultimo_msc:
                # Mesmo ms do último consumido: desambigua por CONTAGEM.
                assinatura = (msc, float(t[I_LAST]), float(t[I_VOL_REAL]),
                              int(t[I_FLAGS]))
                vistos = consumido.get(assinatura, 0)
                contador[assinatura] += 1
                if contador[assinatura] <= vistos:
                    continue                  # repetição do poll anterior
                saida.append(t)
                continue
            # ms novo: entra, e passa a ser o novo ponto de referência
            saida.append(t)

        if not saida:
            return []

        # 2) Recalcula o estado a partir dos negócios ACEITOS.
        novo_msc = max(int(t[I_MS]) for t in saida)
        novo_time = max(int(t[I_TIME]) for t in saida)
        # Preserva quantas ocorrências do último ms já foram ditas.
        ocor: dict[int, dict[tuple, int]] = {}
        for t in ordenado:
            msc = int(t[I_MS])
            if msc != novo_msc:
                continue
            assinatura = (msc, float(t[I_LAST]), float(t[I_VOL_REAL]),
                          int(t[I_FLAGS]))
            ocor.setdefault(msc, {})
            ocor[msc][assinatura] = ocor[msc].get(assinatura, 0) + 1
        # Só o último ms precisa de memória; os anteriores estão fechados.
        self._vistos = ocor
        self.ultimo_msc = novo_msc
        self.ultimo_time_s = max(self.ultimo_time_s, novo_time)
        self.total += len(saida)
        return saida

    def esquecer(self) -> None:
        """Zera o cursor. Chamar na virada de dia: o novo pregão não tem
        relação de identidade com o anterior."""
        self.ultimo_msc = 0
        self.ultimo_time_s = 0
        self._vistos.clear()
