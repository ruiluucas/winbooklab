"""Cursor de recuperação: não perder negócio quando a ponte cai.

POR QUE (03/12/2026 — achado B da revisão da coleta)
    `ThreadTick._run_janela` faz, no `except ErroDeFonte`:

        self.cursor.esquecer()

    E `CursorFita.desde()` pede `agora - JANELA_PEDIDO_S` (1 s). Então:
    a ponte cai 30 s, o cursor zera, a consulta seguinte começa no ÚLTIMO
    SEGUNDO — e os negócios daqueles 30 s nunca são pedidos.

    MEDIDO: a 385 ticks/s, 30 s de queda = ~11.550 negócios perdidos.
    E `tick_ok` volta a `True`: nada acusa. O buraco só aparece olhando o
    banco depois.

    O MT5 TEM o histórico e é barato: medido 60 s em 151 ms e 180 s em
    503 ms. Não recuperar é escolha, não limitação.

O QUE ESTE MÓDULO FAZ
    Guarda o último instante CONFIRMADO (msc + segundo) separado do cursor
    operacional. Quando o coletor reconecta, pergunta "o que eu perdi?" e
    devolve os intervalos a pedir.

    O cursor operacional continua sendo descartado — ele é sobre identidade
    de negócio, e após uma queda não há garantia de continuidade. Este aqui é
    sobre COBERTURA temporal, que é o que se precisa recuperar.

LIMITE DECLARADO NA SAÍDA
    Recuperação é best-effort. Se o intervalo for grande demais, ou o MT5 já
    tiver descartado, o resultado é `LACUNA` — e lacuna é DITA, não
    silenciada. O operador precisa saber que aquele trecho não existe.
"""
from __future__ import annotations

from dataclasses import dataclass, field

#: Teto de ticks por pedido de recuperação.
#:
#: MEDIDO 03/12/2026 — 60.000 estourava o timeout do RPyC.
#:   direto no Wine, 56 s com count=60000 respondeu em 3.015 ms. Mas PELA
#:   PONTE, com o container e o serializador no meio, o mesmo pedido devolveu
#:   `copy_ticks_from no Wine: result expired` e o laço ficou 60.000 ms
#:   travado (`ciclo=60000.64ms`, watchdog disparando, captura parada).
#:
#:   10.000 ticks em 76 ms — e 56 s de fita a ~380/s cabem em pedaços de
#:   10 s. O pedaço é o que limita o pior caso: cada round-trip tem custo
#:   previsível em vez de crescer com o tamanho da queda.
LOTE_RECUPERACAO = 10_000

#: Quanto tempo atrás vale a pena tentar. 1 h é o teto prático: acima disso
#: o MT5 pode ter rotacionado a fita e o pedido volta truncado.
JANELA_MAX_RECUPERACAO_S = 3600

#: Intervalo mínimo para valer um pedido. Abaixo de 2 s, o poll normal já
#: cobre — pedir recuperação seria round-trip desperdiçado.
MINIMO_PARA_RECUPERAR_S = 2

#: ORÇAMENTO DE PAREDE da recuperação inteira, em segundos.
#:
#: MEDIDO 03/12/2026 — duas quedas reais, mesmo sintoma: a recuperação
#: chamava a ponte logo após reconectar, a ponte ainda aceitando, e o
#: `copy_ticks_from` ficava 60 s até o `result expired`. Enquanto isso o
#: laço principal NÃO RODAVA: `ciclo=60000.64ms`, watchdog disparando,
#: captura parada — a correção causava o dano que existia para evitar.
#:
#: 5 s é o teto que aceito perder do presente para recuperar o passado.
#: Passou disso, PARA e tenta na próxima queda: o presente vale mais.
ORCAMENTO_RECUPERACAO_S = 5

#: Segundos por pedaço de recuperação.
#:
#: CALCULADO do pior caso MEDIDO, não escolhido: o pico foi 2.318 ticks/s
#: (docs/legado/DIAGNOSTICO_FITA_20261203.md). Com LOTE_RECUPERACAO=10.000,
#: um pedaço de 10 s pediria até 23.180 linhas — TRUNCARIA sem avisar, e o
#: próprio defeito que a recuperação existe para consertar voltaria.
#:
#: 10.000 // 2.318 = 4,3 -> adotado 4 s (folga para um pico maior).
#: Custo: 4 s de fita saem em ~76 ms. Uma queda de 60 s = 15 pedidos,
#: ~1,2 s no total. Aceitável e previsível.
PEDACO_RECUPERACAO_S = 4


@dataclass
class Intervalo:
    """Faixa de tempo a recuperar, em segundos epoch (relógio do MT5)."""

    de_s: int
    ate_s: int

    @property
    def duracao_s(self) -> int:
        return max(0, self.ate_s - self.de_s)

    def pedacos(self, tamanho_s: int) -> list["Intervalo"]:
        """Divide em pedaços — `copy_ticks_from` é limitado em count."""
        if tamanho_s <= 0 or self.duracao_s <= tamanho_s:
            return [self]
        saida = []
        cursor = self.de_s
        while cursor < self.ate_s:
            fim = min(cursor + tamanho_s, self.ate_s)
            saida.append(Intervalo(cursor, fim))
            cursor = fim
        return saida


@dataclass
class Recuperacao:
    """O que fazer após uma queda. `lacuna` nunca é escondida."""

    intervalos: list[Intervalo] = field(default_factory=list)
    #: Faixas que NÃO serão recuperadas. Vazio = cobertura completa.
    lacunas: list[Intervalo] = field(default_factory=list)
    #: Por que há lacuna (para o log e o estado publicado).
    motivo_lacuna: str = ""

    @property
    def precisa_pedir(self) -> bool:
        return bool(self.intervalos)

    @property
    def cobertura_completa(self) -> bool:
        return not self.lacunas

    def como_dict(self) -> dict:
        return {
            "intervalos": [[i.de_s, i.ate_s] for i in self.intervalos],
            "lacunas": [[i.de_s, i.ate_s] for i in self.lacunas],
            "motivo_lacuna": self.motivo_lacuna,
            "segundos_a_recuperar": sum(i.duracao_s for i in self.intervalos),
            "segundos_lacuna": sum(i.duracao_s for i in self.lacunas),
        }


class CursorDeRecuperacao:
    """Lembra até onde a coleta estava COBERTA, independente do operacional.

    `marcar_coberto(t)` a cada lote aceito. Se `t` pular para frente, houve
    queda: `planejar(agora)` devolve o que falta entre o último coberto e
    agora.

    POR QUE NÃO REUSAR `CursorFita`
        Ele deduplica por `msc` e mantém `_vistos`. Após uma queda isso é
        ruído: a pergunta não é "este negócio é novo?", é "que SEGUNDOS não
        foram cobertos?". Misturar as duas responsabilidades foi o que fez
        `esquecer()` apagar a única memória útil no pior momento.
    """

    def __init__(self, relogio=None) -> None:
        #: Último segundo cujo CONTEÚDO foi integralmente pedido ao MT5.
        self.ultimo_coberto_s: int = 0
        #: Total de segundos recuperados nesta sessão (métrica).
        self.segundos_recuperados: int = 0
        #: Segundos que viraram lacuna declarada.
        self.segundos_lacuna: int = 0
        self._relogio = relogio
        #: Último valor ENTREGUE ao persistidor (evita write por lote).
        #: `semear()` marca aqui também: o que veio do banco não precisa ser
        #: regravado, senão todo boot reescreve a mesma linha.
        self.ultimo_persistido_s: int = 0

    # ------------------------------------------------------------ marcas
    def marcar_coberto(self, agora_s: int, *, tem_dado: bool = True) -> None:
        """Marca até onde a coleta REALMENTE cobriu. Nunca anda para trás.

        `tem_dado=False` — CORREÇÃO DE 07/12/2026, medida no pregão do dia
            O coletor chamava isto a cada volta do laço, inclusive com lote
            VAZIO, passando o relógio do servidor. Resultado medido às 09:03 de
            07/12, com o MT5 entregando 0 barras M1 e 0 níveis de book:

                cobertura.ultimo_s = 1796634159 (07/12 06:02:39)
                último tick real  = 04/12 14:37

            O sistema se declarou coberto por TRÊS DIAS de pregão que nunca
            existiram. `planejar()` lê `ultimo_coberto_s` como "até aqui eu
            tenho" — então a recuperação jamais pediria aquele intervalo, e o
            furo não vira lacuna declarada: **some da contabilidade**.

            É a falta silenciosa, o pior tipo. Buraco declarado é utilizável —
            você sabe que não tem. Buraco marcado como coberto contamina toda
            medição posterior.

            O próprio `coletor.py` avisava disso no comentário "ORDEM IMPORTA"
            (03/12): "`marcar_coberto(agora)` avança a cobertura para o
            presente e o buraco some da conta". A regra estava escrita; a
            implementação a violava para lote vazio.

        A regra agora: cobertura anda até o timestamp do DADO recebido, nunca
        até o relógio. Lote vazio não move nada.
        """
        if not tem_dado:
            return
        if agora_s > self.ultimo_coberto_s:
            self.ultimo_coberto_s = int(agora_s)

    def esquecer(self) -> None:
        """Perdeu a cobertura mas MANTÉM o último ponto — é o que salva."""
        # Deliberadamente NÃO zera `ultimo_coberto_s`: é a memória de onde
        # parou. Zerar aqui era o defeito original.

    # --------------------------------------------------------- persistência
    def semear(self, ultimo_s: int) -> None:
        """Adota a cobertura lida do banco no BOOT (05/12/2026).

        O PROBLEMA
            `ultimo_coberto_s` vivia só em memória. Um SIGKILL (OOM, reboot,
            `docker kill`) levava a memória junto: no boot seguinte valia 0, e
            `planejar()` lê 0 como "começo de sessão, sem referência" — o furo
            entre a última linha gravada e a abertura não era recuperado por
            ninguém. O MT5 tinha o dado; faltava pedir.

        POR QUE SÓ ANDA PARA FRENTE
            Semear com um valor MENOR que o corrente recuaria a cobertura e
            faria pedir de novo um intervalo já coberto (dado duplicado no
            banco). Um valor ABSURDO (relógio do banco adiantado, linha de
            outro dia) seria pior: `planejar()` calcularia um intervalo
            negativo e o coletor acharia que está tudo coberto para sempre.
            A guarda contra absurdo é do chamador — ele compara com
            `agora` antes de semear.
        """
        if ultimo_s > self.ultimo_coberto_s:
            self.ultimo_coberto_s = int(ultimo_s)
        # O que veio do banco já está gravado: não regrava no primeiro lote.
        if self.ultimo_coberto_s > self.ultimo_persistido_s:
            self.ultimo_persistido_s = self.ultimo_coberto_s

    def a_persistir(self) -> int | None:
        """Valor a gravar AGORA, ou `None` se nada mudou desde o último write.

        Chamado a cada lote aceito (20×/s). Sem esta guarda, seria um UPSERT
        por lote — 72 mil writes/dia para escrever o mesmo segundo.
        """
        if self.ultimo_coberto_s > self.ultimo_persistido_s:
            return self.ultimo_coberto_s
        return None

    def marcou_persistido(self, valor_s: int) -> None:
        """Confirma que o banco recebeu `valor_s`. Só então o cursor anda.

        Falha de escrita NÃO anda o cursor: se o banco está fora, a próxima
        chamada de `a_persistir()` devolve o mesmo valor e tenta de novo.
        """
        if valor_s > self.ultimo_persistido_s:
            self.ultimo_persistido_s = int(valor_s)

    # ---------------------------------------------------------- planejar
    def planejar(self, agora_s: int,
                 janela_max_s: int = JANELA_MAX_RECUPERACAO_S,
                 minimo_s: int = MINIMO_PARA_RECUPERAR_S,
                 tamanho_pedaco_s: int = PEDACO_RECUPERACAO_S) -> Recuperacao:
        """O que pedir para cobrir [ultimo_coberto, agora].

        Três desfechos:
          - nada a fazer (queda curta demais)
          - recuperar [ultimo, agora]
          - recuperar o que dá e DECLARAR lacuna no que passou do teto
        """
        agora_s = int(agora_s)
        rec = Recuperacao()

        if self.ultimo_coberto_s <= 0:
            # Nunca cobriu nada: não há referência. Não é lacuna — é o
            # começo da sessão, e o cursor operacional cuida do presente.
            return rec

        inicio = self.ultimo_coberto_s + 1      # o próximo segundo faltante
        if agora_s - inicio < minimo_s:
            return rec

        # Teto: o que passou de `janela_max_s` não é tentado.
        piso = agora_s - janela_max_s
        if inicio < piso:
            perdido = Intervalo(inicio, piso)
            rec.lacunas.append(perdido)
            rec.motivo_lacuna = (
                f"queda maior que {janela_max_s}s: {perdido.duracao_s}s "
                f"anterior(es) a {_hhmm(piso)} ficam FORA — MT5 pode ter "
                f"rotacionado a fita")
            self.segundos_lacuna += perdido.duracao_s
            inicio = piso

        if agora_s > inicio:
            for pedaco in Intervalo(inicio, agora_s).pedacos(tamanho_pedaco_s):
                rec.intervalos.append(pedaco)
        return rec

    def confirmar(self, ate_s: int) -> None:
        """A recuperação de [.., ate_s] deu certo: a cobertura avança."""
        if ate_s > self.ultimo_coberto_s:
            self.segundos_recuperados += int(ate_s) - self.ultimo_coberto_s
            self.ultimo_coberto_s = int(ate_s)

    def como_dict(self) -> dict:
        return {
            "ultimo_coberto_s": self.ultimo_coberto_s,
            "segundos_recuperados": self.segundos_recuperados,
            "segundos_lacuna": self.segundos_lacuna,
        }


def _hhmm(epoch_s: int) -> str:
    """Hora:minuto:segundo SEM importar datetime — domínio é puro.

    `test_dominio_nao_importa_nada_de_fora` proíbe `time`/`datetime` aqui, e
    a regra é boa: esta função só aparece em texto de log, e pode ser
    aritmética simples. Quem precisar de formatação com fuso formata fora.
    """
    seg = int(epoch_s) % 86400
    return f"{seg // 3600:02d}:{(seg % 3600) // 60:02d}:{seg % 60:02d}"
