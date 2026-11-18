"""Motor puro do A9 — sem rede, sem banco, sem relogio.

Porte FIEL de win-book-lab/app/lib/estrategia.js (funcoes zigzag, zonasDe, pct)
e da classe Runner, com a diferenca de desenho do winbooklab: a estrategia
consome do estado EM MEMORIA (core/coletor.py), nao de SELECT no Postgres.

O que aqui e logica pura pode ser testado com dado sintetico em core/tests/.
Tudo que toca rede (RPyC, WebSocket) fica nos modulos que chamam este.

Invariavel que nao se dobra:
  - o zigzag e CAUSAL: so olha mids que ja aconteceram;
  - uma posicao por vez;
  - modo padrao e `paper` — ordem so sai em `real`, e `real` exige
    confirmacao validada no servidor (ver servidor_ws.py).
"""
from __future__ import annotations

import time
from collections import deque

# --- parametros fixos (docs/04-HIPOTESES.md A9: "nao tocar por 5 sessoes") ---
TICK = 5                      # tamanho do tick do WIN em pontos
CAMPO = 2 * TICK              # 10 pts: distancia da borda para "no nivel"
ALVO_PCT = 60                 # alvo = percentil 60 das pernadas
STOP_PCT = 30                 # stop = percentil 30 das pernadas
CUSTO = 7.5                   # pts por round trip (spread + corretagem)
FILTRO_ZIG = 50               # amplitude minima para contar pernada
JAN_MEMORIA = 6000            # snaps na janela curta (zonas) ~10 min
JAN_DIA = 120_000             # snaps do dia (pernadas)
JAN_DIA_MAX = 200_000         # teto absoluto (igual estrategia.js)
JANELA_AGRESSAO = 30.0        # segundos da janela de agressao
AGRESSAO_MIN = 50             # contratos minimos para tentar entrada
FATOR_AGRESSAO = 1.5          # agressao dominante precisa ser >= 1.5x o oposto
PERNADAS_MIN = 8              # sem historico de pernada nao se arrisca
CONFIRMACAO_REAL = "CONFIRMO"


def pct(arr, p):
    """Percentil com interpolacao linear — identico a pct() do estrategia.js."""
    if not arr:
        return None
    s = sorted(arr)
    k = (len(s) - 1) * (p / 100.0)
    lo = int(k)  # floor para k >= 0
    hi = -(-int(k * 1000) // 1000)  # ceil seguro
    if lo == hi:
        return float(s[lo])
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def zigzag(mid, limiar=FILTRO_ZIG):
    """Amplitudes de pernada: |pivo - pivo anterior|.

    Porte linha a linha de zigzag() do estrategia.js. O `tend` alterna 1/-1
    quando o preco recua/avanca `limiar` a partir do extremo corrente.
    """
    n = len(mid)
    if n < 3:
        return []
    pivos = []
    tend = 0
    ext = mid[0]
    for i in range(1, n):
        v = mid[i]
        if tend >= 0:
            if v > ext:
                ext = v
            elif ext - v >= limiar:
                pivos.append(ext)
                tend = -1
                ext = v
        if tend <= 0:
            if v < ext:
                ext = v
            elif v - ext >= limiar:
                pivos.append(ext)
                tend = 1
                ext = v
    amps = []
    for i in range(1, len(pivos)):
        d = abs(pivos[i] - pivos[i - 1])
        if d > 0:
            amps.append(d)
    return amps


def zonas_de(mids):
    """Zonas por densidade de tempo: precos onde o mid passou > 1.5x a media.

    Porte de zonasDe() do estrategia.js. Contiguidade: precos separados por no
    maximo 2 ticks ficam na mesma zona; zona com largura < 2 ticks e descartada.
    """
    if not mids:
        return []
    cont = {}
    for m in mids:
        p = int(round(m / TICK)) * TICK
        cont[p] = cont.get(p, 0) + 1
    if not cont:
        return []
    vals = list(cont.values())
    media = sum(vals) / len(vals)
    fortes = sorted(p for p, n in cont.items() if n > media * 1.5)
    zonas = []
    atual = []
    for p in fortes:
        if atual and p - atual[-1] > TICK * 2:
            zonas.append([min(atual), max(atual)])
            atual = []
        atual.append(p)
    if atual:
        zonas.append([min(atual), max(atual)])
    return [z for z in zonas if z[1] - z[0] >= TICK * 2]


def amplitude_percentual(mids_dia):
    """Conveniencia: (alvo_p60, stop_p30, n_pernadas) a partir do dia."""
    pern = zigzag(mids_dia, FILTRO_ZIG)
    if len(pern) < PERNADAS_MIN:
        return None, None, len(pern)
    return pct(pern, ALVO_PCT), pct(pern, STOP_PCT), len(pern)


def decisao_entrada(mid, comp, vend, zonas, alvo, stop):
    """Devolve (dir, borda) ou (0, None). Porte de procuraEntrada().

    dir = +1 quando o mid esta na borda de CIMA da zona com compra >= 1.5x
    venda; dir = -1 na borda de BAIXO com venda >= 1.5x compra. Isso e o que
    `estrategia.js` fazia — nao inverter: o A9 foi medido assim.
    """
    if comp + vend < AGRESSAO_MIN:
        return 0, None
    if alvo is None or stop is None:
        return 0, None
    for lo, hi in zonas:
        na_hi = abs(mid - hi) <= CAMPO
        na_lo = abs(mid - lo) <= CAMPO
        if not na_hi and not na_lo:
            continue
        if na_hi and comp >= vend * FATOR_AGRESSAO:
            return 1, hi
        if na_lo and vend >= comp * FATOR_AGRESSAO:
            return -1, lo
    return 0, None


class MotorA9:
    """A9 sobre estado em memoria. Sem rede, sem banco.

    O coletor empurra snapshots (mid + ladder + agressao) por `empurra()`;
    o motor decide e o orquestrador le `estado()`. Nenhuma chamada aqui
    bloqueia: o custo por snapshot e somar/iterar sobre listas curtas.
    """

    def __init__(self, simbolo="WINZ26", modo="paper", envia_ordem=None,
                 relogio=None):
        self.simbolo = simbolo
        self.modo = "real" if modo == "real" else "paper"
        self.ativo = False
        self._envia_ordem = envia_ordem  # callable(etapa, dir, volume, preco)
        self._relogio = relogio or (lambda: time.time())

        self.mids = deque(maxlen=JAN_MEMORIA)     # janela curta (zonas)
        self.mids_dia = deque(maxlen=JAN_DIA_MAX)  # dia (pernadas)
        # ticks da janela de agressao: (t_seg, lado) lado=+1 compra, -1 venda
        self._ticks = deque()

        self.zonas = []
        self.pernadas = []
        self.alvo = None
        self.stop = None
        self.sigma = None
        self.posicao = None
        self.trades = []
        self.ultimo_erro = None
        self.ultimo_mid = None
        self._ultimo_mid_push = None
        self._ts = 0.0
        # acompanha execucoes reais; em paper nunca sai daqui
        self._resultados_ordem = deque(maxlen=200)

    # ---------- ciclo de vida ----------
    def ligar(self, modo="paper", confirmacao=None):
        """Liga o motor. `real` exige confirmacao == CONFIRMACAO_REAL.

        A validacao de `real` tambem acontece no servidor_ws (a fronteira), mas
        repetir aqui e barato e garante que um chamador direto nao fure a regra.
        """
        modo = "real" if modo == "real" else "paper"
        if modo == "real" and confirmacao != CONFIRMACAO_REAL:
            return {"ok": False, "msg": "modo real exige confirmacao"}
        if self.ativo:
            return {"ok": True, "msg": f"ja rodando em {self.modo}"}
        self.modo = modo
        self.ativo = True
        self.ultimo_erro = None
        return {"ok": True, "msg": f"rodando em {self.modo}"}

    def parar(self):
        self.ativo = False
        return {"ok": True, "msg": "parado"}

    def aquece(self, mids_hist):
        """Alimenta o dia com historico (leitura unica no start, fora do loop).

        O Runner antigo lia o dia inteiro do banco aqui. A leitura continua
        permitida, mas e um SELECT unico no start — nunca por snapshot.
        """
        if not mids_hist:
            return 0
        mids = list(mids_hist)[-JAN_DIA:]
        self.mids.mean if False else None  # noqa: B018 - deque nao tem mean
        self.mids.extend(mids[-JAN_MEMORIA:])
        self.mids_dia.extend(mids)
        self.ultimo_mid = mids[-1]
        self._ultimo_mid_push = mids[-1]
        self._recalcula()
        return len(mids)

    # ---------- entrada de dado ----------
    def empurra(self, mid, ts=None, lateral=None):
        """Novo mid. `lateral` ignora; a agressao entra por `empurra_tick`."""
        if mid is None:
            return
        ts = self._relogio() if ts is None else ts
        self._ts = ts
        self.ultimo_mid = mid
        if mid != self._ultimo_mid_push:
            self.mids.append(mid)
            self.mids_dia.append(mid)
            self._ultimo_mid_push = mid
        self._poda_agressao(ts)

    def empurra_tick(self, ts, lado):
        """Tick da fita. lado: +1 compra, -1 venda, 0 indefinido (descartado)."""
        if lado:
            self._ticks.append((ts, lado))
        self._poda_agressao(ts)

    def _poda_agressao(self, agora):
        corte = agora - JANELA_AGRESSAO
        while self._ticks and self._ticks[0][0] < corte:
            self._ticks.popleft()

    def agressao(self):
        comp = vend = 0
        for _, lado in self._ticks:
            if lado > 0:
                comp += 1
            elif lado < 0:
                vend += 1
        return comp, vend

    # ---------- recálculo ----------
    def _recalcula(self):
        self.zonas = zonas_de(list(self.mids))
        self.pernadas = zigzag(list(self.mids_dia), FILTRO_ZIG)
        if len(self.pernadas) >= PERNADAS_MIN:
            self.alvo = pct(self.pernadas, ALVO_PCT)
            self.stop = pct(self.pernadas, STOP_PCT)
        else:
            self.alvo = self.stop = None
        self.sigma = _desvio(self.mids_dia)

    def passo(self):
        """Avalia o snapshot corrente. Devolve evento criado ou None.

        Deve ser chamado no mesmo ritmo do coletor (~10/s). O custo dominante
        e zigzag sobre o dia (<=120k pontos) — ver core/tests/bench.
        """
        mid = self.ultimo_mid
        if mid is None:
            return None
        self._recalcula()
        if not self.ativo:
            return None
        if self.posicao is not None:
            return self._gerencia(mid)
        if len(self.pernadas) >= PERNADAS_MIN:
            comp, vend = self.agressao()
            return self._procura_entrada(mid, comp, vend)
        return None

    def _procura_entrada(self, mid, comp, vend):
        direcao, borda = decisao_entrada(
            mid, comp, vend, self.zonas, self.alvo, self.stop)
        if not direcao:
            return None
        agora = self._relogio()
        self.posicao = {
            "abre": agora,
            "entrada": mid,
            "direcao": direcao,
            "borda": borda,
            "alvo": self.alvo,
            "stop": self.stop,
            "alvoPreco": mid + direcao * self.alvo,
            "stopPreco": mid - direcao * self.stop,
        }
        ev = {
            "evento": "entrada",
            "ts": agora,
            "direcao": direcao,
            "entrada": mid,
            "borda": borda,
            "alvo": round(self.alvo, 1),
            "stop": round(self.stop, 1),
            "comp": comp,
            "vend": vend,
            "modo": self.modo,
        }
        if self.modo == "real":
            self._ordem("entrada", direcao, 1, mid)
        return ev

    def _gerencia(self, mid):
        p = self.posicao
        av = (mid - p["entrada"]) * p["direcao"]
        bruto = motivo = None
        if av >= p["alvo"]:
            bruto, motivo = p["alvo"], "alvo"
        elif av <= -p["stop"]:
            bruto, motivo = -p["stop"], "stop"
        if bruto is None:
            return None
        pnl = bruto - CUSTO
        agora = self._relogio()
        trade = {
            "entrada": p["entrada"],
            "saida": mid,
            "direcao": p["direcao"],
            "bruto": bruto,
            "pnl": round(pnl, 1),
            "motivo": motivo,
            "abre": p["abre"],
            "fecha": agora,
            "dur": int(round(agora - p["abre"])),
        }
        self.trades.append(trade)
        self.posicao = None
        if self.modo == "real":
            self._ordem("saida", p["direcao"], 1, mid)
        return {"evento": "saida", **trade, "modo": self.modo}

    def _ordem(self, etapa, direcao, volume, preco):
        """Nunca levanta: erro de ordem vira log e nao derruba o loop do sinal."""
        if self.modo != "real" or self._envia_ordem is None:
            return
        try:
            r = self._envia_ordem(etapa, direcao, volume, preco)
            self._resultados_ordem.append({"etapa": etapa, "ok": True, "res": r})
        except Exception as e:  # noqa: BLE001
            self.ultimo_erro = f"ordem {etapa}: {str(e)[:120]}"
            self._resultados_ordem.append({"etapa": etapa, "ok": False, "erro": str(e)[:200]})

    # ---------- saida ----------
    def estado(self):
        pnls = [t["pnl"] for t in self.trades]
        acertos = sum(1 for x in pnls if x > 0)
        p = self.posicao
        return {
            "ativo": self.ativo,
            "modo": self.modo,
            "mid": self.ultimo_mid,
            "zonas": [list(z) for z in self.zonas],
            "pernadas": len(self.pernadas),
            "pernada_mediana": round(pct(self.pernadas, 50)) if self.pernadas else None,
            "alvo": round(self.alvo) if self.alvo is not None else None,
            "stop": round(self.stop) if self.stop is not None else None,
            "posicao": None if p is None else {
                "entrada": p["entrada"],
                "direcao": p["direcao"],
                "alvoPreco": p["alvoPreco"],
                "stopPreco": p["stopPreco"],
            },
            "trades": self.trades[-30:],
            "stats": {
                "n": len(pnls),
                "total": round(sum(pnls), 1),
                "mediana": round(pct(pnls, 50), 1) if pnls else None,
                "acerto": round(acertos / len(pnls) * 100, 1) if pnls else None,
            },
            "sigma": self.sigma,
            "erro": self.ultimo_erro,
        }


def _desvio(mids):
    """Desvio-padrao do mid na janela — descritor de volatilidade, nao sinal."""
    n = len(mids)
    if n < 2:
        return None
    s = 0.0
    for m in mids:
        s += m
    media = s / n
    var = 0.0
    for m in mids:
        d = m - media
        var += d * d
    return round((var / (n - 1)) ** 0.5, 1)
