from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from .lado import LADO_ASK, LADO_BID
from .mercado import Snapshot, Tick

AGRESSAO_MIN_ABSORCAO = 150

QUEDA_AGRESSAO_EXAUSTAO = 0.5

TOLERANCIA_ZONA = 15.0

PISO_PREVIO_EXAUSTAO = 250

DESEQUILIBRIO_MIN_ABSORCAO = 0.25

LIMITE_RUPTURA_PTS = 10.0

TOLERANCIA_TOPO_PTS = 5.0

IMPULSO_MIN_PTS = 5.0

JANELAS_OFI = (1.0, 5.0)

def _topo(snap: Snapshot) -> tuple[float, float, float, float]:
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
    return (snap is not None and not snap.em_leilao
            and snap.bid > 0 and snap.ask > 0)

def microprice(snap: Snapshot | None) -> float | None:
    if not utilizavel(snap):
        return None
    _, q_bid, _, q_ask = _topo(snap)  # type: ignore[arg-type]
    soma = q_bid + q_ask
    if soma <= 0:
        return (snap.bid + snap.ask) / 2.0  # type: ignore[union-attr]
    i = q_bid / soma
    return i * snap.ask + (1.0 - i) * snap.bid  # type: ignore[union-attr]

def book_skew(snap: Snapshot | None) -> float | None:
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
    if not utilizavel(snap):
        return 0.0
    _, q_bid, _, q_ask = _topo(snap)  # type: ignore[arg-type]
    return (q_bid + q_ask) / 2.0

def ofi_normalizado(ofi_bruto: float, profundidade_media: float) -> float:
    if profundidade_media <= 0:
        return 0.0
    return ofi_bruto / profundidade_media

def recomposicao_passiva(anterior: Snapshot | None,
                         atual: Snapshot | None) -> float:
    soma_b, soma_a = recomposicao_por_lado(anterior, atual)
    return soma_b + soma_a

def recomposicao_por_lado(anterior: Snapshot | None,
                          atual: Snapshot | None) -> tuple[float, float]:
    if not utilizavel(anterior) or not utilizavel(atual):
        return 0.0, 0.0
    pb0, qb0, pa0, qa0 = _topo(anterior)  # type: ignore[arg-type]
    pb1, qb1, pa1, qa1 = _topo(atual)     # type: ignore[arg-type]
    rec_b = max(0.0, qb1 - qb0) if pb1 == pb0 else 0.0
    rec_a = max(0.0, qa1 - qa0) if pa1 == pa0 else 0.0
    return rec_b, rec_a

def ofi(anterior: Snapshot | None, atual: Snapshot | None) -> float:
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

    def __init__(self, janelas=JANELAS_OFI, guarda_s: float | None = None) -> None:
        self.janelas = tuple(float(j) for j in janelas)
        self._guarda_s = float(guarda_s if guarda_s is not None
                               else max(self.janelas))
        self._t_fila: deque[float] = deque()
        self._v_fila: deque[float] = deque()
        self._t_prof: deque[float] = deque()
        self._v_prof: deque[float] = deque()
        self._t_rec: deque[float] = deque()
        self._v_rec: deque[float] = deque()
        self._anterior: Snapshot | None = None

    def empurra(self, snap: Snapshot | None, ts: float | None = None) -> float:
        if not utilizavel(snap):
            return 0.0
        passo = ofi(self._anterior, snap)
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
        while self._t_fila and self._t_fila[0] < corte:
            self._t_fila.popleft()
            self._v_fila.popleft()
            self._t_prof.popleft()
            self._v_prof.popleft()
            self._t_rec.popleft()
            self._v_rec.popleft()
        return passo

    def soma(self, janela_s: float, agora: float | None = None) -> float:
        return self._soma_de(self._t_fila, self._v_fila, janela_s, agora)

    def profundidade_media(self, janela_s: float = 1.0,
                           agora: float | None = None) -> float:
        vals = self._fatia(self._t_prof, self._v_prof, janela_s, agora)
        if not vals:
            return 0.0
        positivos = [v for v in vals if v > 0]
        if not positivos:
            return 0.0
        return sum(positivos) / len(positivos)

    def recomposicao(self, janela_s: float = 1.0,
                     agora: float | None = None) -> float:
        return self._soma_de(self._t_rec, self._v_rec, janela_s, agora)

    @staticmethod
    def _fatia(tempos: deque, valores: deque, janela_s: float,
               agora: float | None) -> list[float]:
        if not tempos:
            return []
        t = float(agora if agora is not None else tempos[-1])
        corte = t - float(janela_s)
        return [v for ts, v in zip(tempos, valores) if ts >= corte]

    def _soma_de(self, tempos: deque, valores: deque, janela_s: float,
                 agora: float | None) -> float:
        return sum(self._fatia(tempos, valores, janela_s, agora))

    def zera(self) -> None:
        for d in (self._t_fila, self._v_fila, self._t_prof, self._v_prof,
                  self._t_rec, self._v_rec):
            d.clear()
        self._anterior = None

def distancia_zonas(preco: float, zonas: list[float]) -> float:
    if not zonas:
        return float("inf")
    return min(abs(preco - z) for z in zonas)

@dataclass
class LeituraFluxo:

    vol_compra: float
    vol_venda: float
    preco_ini: float
    preco_fim: float
    q_bid: float
    q_bid_antes: float
    q_ask: float
    q_ask_antes: float
    ofi_1s: float = 0.0
    p_bid: float = 0.0
    p_bid_antes: float = 0.0
    p_ask: float = 0.0
    p_ask_antes: float = 0.0
    recomposicao_bid: float = 0.0
    recomposicao_ask: float = 0.0
    delta_mid_ant: float = 0.0

def absorcao(leitura: LeituraFluxo, dist_zona: float,
             tol: float = TOLERANCIA_ZONA) -> str | None:
    """Absorção ancorada ao nível de preço da janela.

    Sem âncora de preço, `q_ask >= q_ask_antes` compara filas de preços
    diferentes depois de um tick e dispara em rompimento. Exigir o preço
    fixo no topo e o mid parado (ou contra) evita ler ruptura como defesa.
    """
    if dist_zona > tol:
        return None
    delta_mid = leitura.preco_fim - leitura.preco_ini
    soma = leitura.vol_compra + leitura.vol_venda
    desequilibrio = ((leitura.vol_compra - leitura.vol_venda) / soma
                     if soma > 0 else 0.0)
    if (leitura.vol_compra >= AGRESSAO_MIN_ABSORCAO
            and desequilibrio >= DESEQUILIBRIO_MIN_ABSORCAO
            and -LIMITE_RUPTURA_PTS <= delta_mid <= TOLERANCIA_TOPO_PTS
            and leitura.p_ask == leitura.p_ask_antes
            and (leitura.q_ask >= leitura.q_ask_antes
                 or leitura.recomposicao_ask > 0)):
        return "compra"
    if (leitura.vol_venda >= AGRESSAO_MIN_ABSORCAO
            and -desequilibrio >= DESEQUILIBRIO_MIN_ABSORCAO
            and -TOLERANCIA_TOPO_PTS <= delta_mid <= LIMITE_RUPTURA_PTS
            and leitura.p_bid == leitura.p_bid_antes
            and (leitura.q_bid >= leitura.q_bid_antes
                 or leitura.recomposicao_bid > 0)):
        return "venda"
    return None

def exaustao(leitura: LeituraFluxo, dist_zona: float,
             agressao_antes: float, tol: float = TOLERANCIA_ZONA
             ) -> str | None:
    """`agressao_antes` tem de ser a base do MESMO lado que agora domina."""
    if dist_zona > tol:
        return None
    agora = leitura.vol_compra + leitura.vol_venda
    if agressao_antes < PISO_PREVIO_EXAUSTAO:
        return None
    if agora <= 0 or agora > agressao_antes * QUEDA_AGRESSAO_EXAUSTAO:
        return None
    if (leitura.vol_compra > leitura.vol_venda
            and leitura.ofi_1s < 0
            and leitura.delta_mid_ant >= IMPULSO_MIN_PTS):
        return "alta"
    if (leitura.vol_venda > leitura.vol_compra
            and leitura.ofi_1s > 0
            and leitura.delta_mid_ant <= -IMPULSO_MIN_PTS):
        return "baixa"
    return None
