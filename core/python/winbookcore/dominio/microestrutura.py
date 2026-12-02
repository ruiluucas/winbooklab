"""Microestrutura pura: microprice, book skew, OFI, absorção e exaustão.

SEM I/O, SEM RELÓGIO
    Toda função recebe `Snapshot`/`Tick`/preço e devolve número ou booleano.
    Quem chama é dono do tempo.

ONDE O OFI VEM
    Cont, Kukanov & Stoikov (2014), "The Price Impact of Order Book Events".
    A conta é sobre o TOPO (nível 0) entre dois snapshots consecutivos, e é
    assimétrica de propósito: uma fila de bid que CRESCE no mesmo preço soma
    +Q, mas uma fila que cresce porque o preço SUBIU vale +Q_novo — não a
    diferença. Confundir os dois transforma o OFI num sinal de preço.

LEILÃO FORA
    Snapshot cruzado (`em_leilao`) não entra em nenhuma conta: `LADO_BID` e
    `LADO_ASK` trocam de posição relativa e as fórmulas perdem sentido.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from .lado import LADO_ASK, LADO_BID
from .mercado import Snapshot, Tick

# --- microestrutura: absorção / exaustão ---------------------------------
# CALIBRADO EM DADO REAL (21/11/2026) — ver scripts/calibrar_microestrutura.py
#
# Distribuição medida da janela de 3 s, nos 3 dias (16/17/18-nov, WINZ26):
#   vol_compra 3s: p50=45  p90=83  p99=138 | max=342
#   vol_total  3s: p50=89  p90=140 p99=222 | max=544
#
# O valor anterior (50) estava em p50 — o MEIO da distribuição. Por isso a
# absorção disparava 3.005 vezes no dia 16 (uma a cada 75 ticks) e o
# deslocamento medido era +0,0 pts em 5/15/30 s: sinal nenhum.
# 150 é p99: acontece ~1% das janelas, que é o que dá para chamar de evento.
AGRESSAO_MIN_ABSORCAO = 150

#: Queda de agressão (fração da janela anterior) que caracteriza exaustão.
#: 0.5 = o fluxo caiu para menos da metade. Com n=11 disparos em 3 dias e
#: deslocamento de +50/-55 pts em 30 s, este limiar está conservador — mas
#: 11 eventos não bastam para apertar nem afrouxar. Mantido e documentado.
QUEDA_AGRESSAO_EXAUSTAO = 0.5

#: Distância (pts) para considerar o preço "na zona" estrutural.
TOLERANCIA_ZONA = 15.0

#: Janelas do OFI rolante, em segundos.
JANELAS_OFI = (1.0, 5.0)


# ------------------------------------------------------------- book
def _topo(snap: Snapshot) -> tuple[float, float, float, float]:
    """(P_bid, Q_bid, P_ask, Q_ask) do nível 0. (0,0,0,0) se não houver."""
    p_bid = q_bid = p_ask = q_ask = 0.0
    tem_bid = tem_ask = False
    for lado, preco, vol in snap.ladder:
        if lado == LADO_BID:
            if not tem_bid or preco > p_bid:
                p_bid, q_bid, tem_bid = float(preco), float(vol), True
        elif lado == LADO_ASK:
            if not tem_ask or preco < p_ask:
                p_ask, q_ask, tem_ask = float(preco), float(vol), True
    return p_bid, q_bid, p_ask, q_ask


def utilizavel(snap: Snapshot | None) -> bool:
    """Book que pode entrar em conta de microestrutura."""
    return (snap is not None and not snap.em_leilao
            and snap.bid > 0 and snap.ask > 0)


def microprice(snap: Snapshot | None) -> float | None:
    """Microprice L1: preço justo ponderado pelo desequilíbrio do topo.

        I = Q_bid / (Q_bid + Q_ask)
        microprice = I * ask + (1 - I) * bid

    Interpretação: fila grande no bid significa que quem quer comprar não
    consegue — o "próximo preço" tende para o ask. Com I = 0,5 volta ao mid.

    Q_bid + Q_ask = 0 -> devolve o mid (não há desequilíbrio para medir).
    """
    if not utilizavel(snap):
        return None
    _, q_bid, _, q_ask = _topo(snap)  # type: ignore[arg-type]
    soma = q_bid + q_ask
    if soma <= 0:
        return (snap.bid + snap.ask) / 2.0  # type: ignore[union-attr]
    i = q_bid / soma
    return i * snap.ask + (1.0 - i) * snap.bid  # type: ignore[union-attr]


def book_skew(snap: Snapshot | None) -> float | None:
    """Desequilíbrio de liquidez em todos os níveis: [-1, +1].

        (ΣQ_bid - ΣQ_ask) / (ΣQ_bid + ΣQ_ask)

    +1 = só bid no livro (pressão de compra passiva), -1 = só ask.
    Diferente do microprice, olha os 5 níveis — mede profundidade, não topo.
    """
    if not utilizavel(snap):
        return None
    q_bid = q_ask = 0.0
    for lado, _, vol in snap.ladder:  # type: ignore[union-attr]
        if lado == LADO_BID:
            q_bid += float(vol)
        elif lado == LADO_ASK:
            q_ask += float(vol)
    soma = q_bid + q_ask
    if soma <= 0:
        return 0.0
    return (q_bid - q_ask) / soma


def profundidade_l1(snap: Snapshot | None) -> float:
    """Profundidade média do topo: (Q_bid_0 + Q_ask_0) / 2.

    É o denominador do impacto de preço em Cont/Kukanov/Stoikov: o mesmo
    desequilíbrio move mais o preço quando o livro está raso. Sem normalizar,
    um OFI de +50 vale coisas diferentes num livro de 10 e num de 500.

    Devolve 0.0 quando não há profundidade mensurável (livro vazio, leilão),
    para o chamador decidir — não se inventa profundidade.
    """
    if not utilizavel(snap):
        return 0.0
    _, q_bid, _, q_ask = _topo(snap)  # type: ignore[arg-type]
    return (q_bid + q_ask) / 2.0


def ofi_normalizado(ofi_bruto: float, profundidade_media: float) -> float:
    """OFI dividido pela profundidade média do topo na janela.

    Interpretação: fração do livro consumida por segundo. +0,5 significa que
    o fluxo comeu metade da profundidade disponível; +3,0 que ele consumiu o
    livro três vezes.

    Profundidade <= 0 -> 0.0. Dividir por zero daria infinito e envenenaria
    qualquer média que o app calcule depois.
    """
    if profundidade_media <= 0:
        return 0.0
    return ofi_bruto / profundidade_media


def recomposicao_passiva(anterior: Snapshot | None,
                         atual: Snapshot | None) -> float:
    """Volume REPOSTO no topo sem o preço andar.

    Distingue absorção real de simples consumo de fila:

      - fila diminui e preço não anda  -> consumo (alguém comeu e não repôs);
      - fila diminui E volta           -> recomposição (houve absorção);
      - fila aumenta no mesmo preço    -> alguém repondo sem ser comido.

    Devolve o volume acrescentado no topo do bid e do ask quando o preço
    NÃO mudou. Preço andando significa que o nível antigo morreu — não é
    recomposição, é deslocamento, e nesse caso o retorno é 0.

    Soma os dois lados: para saber o LADO da recomposição, o chamador precisa
    de `recomposicao_por_lado`.
    """
    soma_b, soma_a = recomposicao_por_lado(anterior, atual)
    return soma_b + soma_a


def recomposicao_por_lado(anterior: Snapshot | None,
                          atual: Snapshot | None) -> tuple[float, float]:
    """(recomposição no bid, recomposição no ask). Ver `recomposicao_passiva`.

    Cada lado só conta quando o SEU preço não mudou. Se o bid subiu, a fila
    do topo é outra — repor ali é o preço novo, não recarga do antigo.
    """
    if not utilizavel(anterior) or not utilizavel(atual):
        return 0.0, 0.0
    pb0, qb0, pa0, qa0 = _topo(anterior)  # type: ignore[arg-type]
    pb1, qb1, pa1, qa1 = _topo(atual)     # type: ignore[arg-type]
    rec_b = max(0.0, qb1 - qb0) if pb1 == pb0 else 0.0
    rec_a = max(0.0, qa1 - qa0) if pa1 == pa0 else 0.0
    return rec_b, rec_a


def ofi(anterior: Snapshot | None, atual: Snapshot | None) -> float:
    """Order Flow Imbalance de UM passo (Cont/Kukanov/Stoikov).

        ΔW_b = +Q_b(t)              se P_b(t) > P_b(t-1)   (bid subiu: entrou fila)
               Q_b(t) - Q_b(t-1)    se P_b(t) == P_b(t-1)  (mesma fila)
               -Q_b(t-1)            se P_b(t) < P_b(t-1)   (bid sumiu)

        ΔW_a = -Q_a(t-1)            se P_a(t) > P_a(t-1)   (ask subiu: fila saiu)
               Q_a(t) - Q_a(t-1)    se P_a(t) == P_a(t-1)
               +Q_a(t)              se P_a(t) < P_a(t-1)   (ask desceu: entrou fila)

        OFI = ΔW_b - ΔW_a

    Positivo = pressão compradora. Sem anterior, devolve 0 (não há o que
    comparar; inventar um valor inicial contaminaria o acumulador).
    """
    if not utilizavel(anterior) or not utilizavel(atual):
        return 0.0
    pb0, qb0, pa0, qa0 = _topo(anterior)  # type: ignore[arg-type]
    pb1, qb1, pa1, qa1 = _topo(atual)     # type: ignore[arg-type]

    if pb1 > pb0:
        dw_b = qb1
    elif pb1 == pb0:
        dw_b = qb1 - qb0
    else:
        dw_b = -qb0

    if pa1 > pa0:
        dw_a = -qa0
    elif pa1 == pa0:
        dw_a = qa1 - qa0
    else:
        dw_a = qa1

    return dw_b - dw_a


class OfiRolante:
    """Acumula OFI por janela de tempo (1 s e 5 s por padrão).

    Guarda (ts, ofi_do_passo) numa `deque` e expira o que sai da maior
    janela. Cada consulta soma só a fatia pedida — O(n da janela), que é
    pequeno (dezenas).

    TAMBÉM ACUMULA PROFUNDIDADE E RECOMPOSIÇÃO
        `ofi_norm_1s` precisa da profundidade MÉDIA do topo na janela, não da
        instantânea: a média suaviza um snapshot de livro raso isolado sem
        distorcer o resultado. `taxa_recomposicao_l1` soma o volume reposto
        no topo sem deslocamento de preço no mesmo intervalo.
    """

    def __init__(self, janelas=JANELAS_OFI, guarda_s: float | None = None) -> None:
        self.janelas = tuple(float(j) for j in janelas)
        self._guarda_s = float(guarda_s if guarda_s is not None
                               else max(self.janelas))
        # DEQUES PAREADOS (revisado 02/12/2026): tempo e valor em filas
        # separadas, em vez de tuplas. `float` não é rastreado pelo coletor
        # cíclico, então não há 3 alocações por snapshot para coletar depois.
        # INVARIANTE: `_t_*` e `_v_*` têm sempre o mesmo tamanho e o mesmo
        # índice corresponde ao mesmo snapshot. Todo `popleft` vai em par.
        self._t_fila: deque[float] = deque()
        self._v_fila: deque[float] = deque()
        self._t_prof: deque[float] = deque()
        self._v_prof: deque[float] = deque()
        self._t_rec: deque[float] = deque()
        self._v_rec: deque[float] = deque()
        self._anterior: Snapshot | None = None

    def empurra(self, snap: Snapshot | None, ts: float | None = None) -> float:
        """Processa um snapshot novo e devolve o OFI do passo.

        POR QUE TRÊS FILAS E NÃO UMA (revisado 02/12/2026)
            A versão anterior guardava `(t, valor)` em três deques — uma tupla
            nova por fila por chamada, 3 alocações rastreadas pelo GC por
            snapshot (medido com `gc.get_count()`).

            Isso importa porque a alocação é o que dispara a coleta cíclica:
            o pico de 6 ms da função coincidia com uma coleta de geração 2
            (medido: outlier de 9.114 us a 0,027 ms do início da coleta).

            Agora são SEIS deques: três de tempo, três de valor. Cada
            `append` guarda um float, que o CPython não rastreia — o coletor
            cíclico não vê. Alocação rastreada cai de 3,00 para ~0 por
            chamada; o custo é lembrar de manter os pares alinhados (todo
            `popleft` é feito em par, dentro do mesmo `while`).

            NÃO é esconder o sintoma com `gc.disable()`: o objetivo é não
            gerar o lixo, não desligar a coleta. O GC continua ligado.

            O que NÃO mudou: `_topo`/`ofi`/`recomposicao_passiva` continuam
            devolvendo tuplas — são puras e independentes de estado, e a
            tupla de 4 floats não é rastreada pelo GC (só contêineres de
            objetos rastreáveis são). Otimizá-las seria churn sem ganho
            medido.
        """
        if not utilizavel(snap):
            return 0.0
        passo = ofi(self._anterior, snap)
        # Recomposição ANTES de sobrescrever `_anterior`.
        rec = recomposicao_passiva(self._anterior, snap)
        prof = profundidade_l1(snap)  # type: ignore[arg-type]
        self._anterior = snap
        t = float(ts if ts is not None else snap.ts.timestamp())  # type: ignore[union-attr]
        self._t_fila.append(t)
        self._v_fila.append(passo)
        self._t_prof.append(t)
        self._v_prof.append(prof)
        self._t_rec.append(t)
        self._v_rec.append(rec)
        corte = t - self._guarda_s
        # `popleft` SEMPRE em par: um lado sem o outro desalinha os índices e
        # `_fatia` passa a casar tempo de um snapshot com valor de outro.
        while self._t_fila and self._t_fila[0] < corte:
            self._t_fila.popleft()
            self._v_fila.popleft()
            self._t_prof.popleft()
            self._v_prof.popleft()
            self._t_rec.popleft()
            self._v_rec.popleft()
        return passo

    def soma(self, janela_s: float, agora: float | None = None) -> float:
        """Soma do OFI nos últimos `janela_s` segundos."""
        return self._soma_de(self._t_fila, self._v_fila, janela_s, agora)

    def profundidade_media(self, janela_s: float = 1.0,
                           agora: float | None = None) -> float:
        """Média da profundidade L1 na janela. 0.0 se não houver amostra."""
        vals = self._fatia(self._t_prof, self._v_prof, janela_s, agora)
        if not vals:
            return 0.0
        positivos = [v for v in vals if v > 0]
        if not positivos:
            return 0.0
        return sum(positivos) / len(positivos)

    def recomposicao(self, janela_s: float = 1.0,
                     agora: float | None = None) -> float:
        """Volume reposto no topo sem deslocamento, na janela."""
        return self._soma_de(self._t_rec, self._v_rec, janela_s, agora)

    @staticmethod
    def _fatia(tempos: deque, valores: deque, janela_s: float,
               agora: float | None) -> list[float]:
        """Valores dentro da janela. `tempos` e `valores` são pareados."""
        if not tempos:
            return []
        t = float(agora if agora is not None else tempos[-1])
        corte = t - float(janela_s)
        # `zip` para no menor: se os pares desalinhassem (bug), devolveria
        # menos valores em vez de casar tempo de um com valor de outro.
        return [v for ts, v in zip(tempos, valores) if ts >= corte]

    def _soma_de(self, tempos: deque, valores: deque, janela_s: float,
                 agora: float | None) -> float:
        return sum(self._fatia(tempos, valores, janela_s, agora))

    def zera(self) -> None:
        # Limpa os SEIS deques. Esquecer um lado violaria o pareamento e
        # `_fatia` passaria a ler valor de um snapshot com tempo de outro.
        for d in (self._t_fila, self._v_fila, self._t_prof, self._v_prof,
                  self._t_rec, self._v_rec):
            d.clear()
        self._anterior = None


# ------------------------------------------------- absorção / exaustão
def distancia_zonas(preco: float, zonas: list[float]) -> float:
    """Menor distância absoluta do preço a qualquer nível estrutural."""
    if not zonas:
        return float("inf")
    return min(abs(preco - z) for z in zonas)


def _zonas_ativas(poc, vah, val, poc_d1, vah_d1, val_d1, hvn) -> list[float]:
    z = [p for p in (poc, vah, val, poc_d1, vah_d1, val_d1) if p]
    return z + list(hvn or ())


@dataclass
class LeituraFluxo:
    """O que o detector precisa saber de uma janela curta."""

    vol_compra: float
    vol_venda: float
    preco_ini: float
    preco_fim: float
    q_bid: float          # fila passiva no topo, agora
    q_bid_antes: float
    q_ask: float
    q_ask_antes: float
    ofi_1s: float = 0.0


def absorcao(leitura: LeituraFluxo, dist_zona: float,
             tol: float = TOLERANCIA_ZONA) -> str | None:
    """"compra" / "venda" / None — quem agrediu e não conseguiu andar.

    ABSORÇÃO DE COMPRA (agressão compradora absorvida)
        volume de compra alto na janela curta + preço que NÃO subiu (ΔP <= 0)
        + o lado oposto repõe lotes no topo (ask aumentou).

        Mecanismo: alguém vendeu grande na oferta. Cada compra foi preenchida
        e a oferta voltou. Se o preço não andou, a venda era maior.

    ABSORÇÃO DE VENDA (agressão vendedora absorvida)
        espelho: volume de venda alto, ΔP >= 0, bid aumentou.

    EXIGE ZONA
        Sem `dist_zona <= tol` não há estrutura para absorver. Fluxo alto em
        qualquer lugar é só fluxo alto.
    """
    if dist_zona > tol:
        return None
    dp = leitura.preco_fim - leitura.preco_ini
    if (leitura.vol_compra >= AGRESSAO_MIN_ABSORCAO
            and leitura.vol_compra > leitura.vol_venda
            and dp <= 0
            and leitura.q_ask >= leitura.q_ask_antes):
        return "compra"
    if (leitura.vol_venda >= AGRESSAO_MIN_ABSORCAO
            and leitura.vol_venda > leitura.vol_compra
            and dp >= 0
            and leitura.q_bid >= leitura.q_bid_antes):
        return "venda"
    return None


def exaustao(leitura: LeituraFluxo, dist_zona: float,
             agressao_antes: float, tol: float = TOLERANCIA_ZONA
             ) -> str | None:
    """"alta" / "baixa" / None — fluxo que morreu depois de empurrar.

    EXAUSTÃO DE ALTA
        agressão compradora que caiu forte em relação à janela anterior
        (`agressao_antes`), E o OFI virou negativo, E o preço está em zona
        estrutural. É a subida sem combustível.

    EXAUSTÃO DE BAIXA
        espelho: agressão vendedora caiu, OFI virou positivo, preço em zona.

    POR QUE OFI ENTRA AQUI E NÃO NA ABSORÇÃO
        Absorção é sobre VOLUME que não andou; exaustão é sobre FLUXO que
        parou. São coisas diferentes: absorção tem volume alto, exaustão tem
        volume CAINDO. Olhar só volume confunde as duas.
    """
    if dist_zona > tol:
        return None
    agora = leitura.vol_compra + leitura.vol_venda
    if agressao_antes <= 0:
        return None
    if agora > agressao_antes * QUEDA_AGRESSAO_EXAUSTAO:
        return None
    if (leitura.vol_compra >= leitura.vol_venda
            and leitura.ofi_1s < 0):
        return "alta"
    if (leitura.vol_venda > leitura.vol_compra
            and leitura.ofi_1s > 0):
        return "baixa"
    return None
