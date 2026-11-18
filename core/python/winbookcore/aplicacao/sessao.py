"""SessaoA9 — a máquina de estados da estratégia, sem I/O.

Este é o objeto que antes era `MotorA9` (239 linhas misturando cálculo,
posição e envio de ordem). Aqui ele:
  - tem DONO ÚNICO do estado da sessão (janelas, posição, trades, modo);
  - NÃO envia ordem: quando decide entrar/sair, devolve o evento e quem
    chama (o caso de uso) aplica o efeito pela porta `ExecutorDeOrdem`;
  - não sabe o que é WebSocket, banco, RPyC ou asyncio.

JANELAS DE MEMÓRIA (responsabilidade desta classe, não do domínio)
    mids     -> janela curta, base das zonas            (JAN_MEMORIA)
    mids_dia -> janela do dia, base do zigzag/pernadas  (JAN_DIA_MAX)
    _ticks   -> fita da janela de agressão              (JANELA_AGRESSAO)

REGRAS QUE NÃO SE DOBRAM (A9 medido — não são "boas práticas", são o modelo)
    - uma posição por vez;
    - alvo/stop vêm dos percentis das pernadas do dia;
    - modo padrão `paper`, e `real` exige confirmação;
    - `paper` NUNCA produz ordem, em nenhum caminho.
"""
from __future__ import annotations

from collections import deque

from ..dominio import a9
from ..dominio.parametros import (
    ALVO_PCT, CONFIRMACAO_REAL, CUSTO, FILTRO_ZIG, JANELA_AGRESSAO,
    JAN_DIA, JAN_DIA_MAX, JAN_MEMORIA, PERNADAS_MIN, STOP_PCT,
)


class SessaoA9:
    """Estado + decisão do A9. Sem rede, sem banco, sem relógio real."""

    def __init__(self, simbolo: str = "WINZ26", modo: str = "paper",
                 relogio=None):
        self.simbolo = simbolo
        self.modo = self._normaliza_modo(modo)
        self.ativo = False
        self._relogio = relogio or _relogio_padrao

        self.mids = deque(maxlen=JAN_MEMORIA)      # janela curta (zonas)
        self.mids_dia = deque(maxlen=JAN_DIA_MAX)  # dia (pernadas)
        self._ticks = deque()                      # (t_seg, lado) p/ agressão

        self.zonas: list[list[float]] = []
        self.pernadas: list[float] = []
        self.alvo: float | None = None
        self.stop: float | None = None
        self.sigma: float | None = None
        self.posicao: dict | None = None
        self.trades: list[dict] = []
        self.ultimo_mid: float | None = None
        self.ultimo_erro: str | None = None
        self._ultimo_mid_push: float | None = None
        self._ts = 0.0

    # ------------------------------------------------------------ ciclo
    def ligar(self, modo: str = "paper", confirmacao: str | None = None) -> dict:
        """Liga a sessão. `real` exige `confirmacao == CONFIRMO`.

        A validação de modo também acontece na fronteira (servidor WS). Repetir
        aqui é barato e garante que um chamador direto não fure a regra.
        """
        modo = self._normaliza_modo(modo)
        if modo == "real" and confirmacao != CONFIRMACAO_REAL:
            return {"ok": False, "msg": "modo real exige confirmacao"}
        if self.ativo:
            return {"ok": True, "msg": f"ja rodando em {self.modo}"}
        self.modo = modo
        self.ativo = True
        return {"ok": True, "msg": f"rodando em {self.modo}"}

    def parar(self) -> dict:
        self.ativo = False
        return {"ok": True, "msg": "parado"}

    # ------------------------------------------------------- entrada de dado
    def aquecer(self, mids_hist) -> int:
        """Alimenta o dia com histórico (leitura única no start)."""
        if not mids_hist:
            return 0
        mids = list(mids_hist)[-JAN_DIA:]
        self.mids.extend(mids[-JAN_MEMORIA:])
        self.mids_dia.extend(mids)
        self.ultimo_mid = mids[-1]
        self._ultimo_mid_push = mids[-1]
        self._recalcula()
        return len(mids)

    def empurra(self, mid: float | None, ts: float | None = None,
                lateral=None) -> None:
        """Novo mid. `lateral` é ignorado: a agressão entra por `empurra_tick`."""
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

    def empurra_tick(self, ts: float, lado: int) -> None:
        """Tick da fita. lado: +1 compra, -1 venda, 0 indefinido (descartado)."""
        if lado:
            self._ticks.append((ts, lado))
        self._poda_agressao(ts)

    def repoe_agressao(self, ticks) -> None:
        """Repõe a janela de agressão a partir de `(ts, lado)` recentes.

        Existe porque o coletor mantém a fita e a sessão precisa enxergá-la.
        Antes isso era feito escrevendo em `motor._ticks` de fora — o
        orquestrador furava o encapsulamento. Esta é a porta de entrada.
        """
        self._ticks.clear()
        for ts, lado in ticks:
            if lado:
                self._ticks.append((ts, lado))
        if self._ts:
            self._poda_agressao(self._ts)

    def _poda_agressao(self, agora: float) -> None:
        corte = agora - JANELA_AGRESSAO
        while self._ticks and self._ticks[0][0] < corte:
            self._ticks.popleft()

    def agressao(self) -> tuple[int, int]:
        comp = vend = 0
        for _, lado in self._ticks:
            if lado > 0:
                comp += 1
            elif lado < 0:
                vend += 1
        return comp, vend

    # ------------------------------------------------------------ recálculo
    def _recalcula(self) -> None:
        # Zonas no DIA, nao na janela curta. Medido (custo_filtro_core.py):
        # com janela curta de 6000 snaps a mediana dos trades vira -70 pts e o
        # total cai pela metade; com o dia inteiro a mediana e +74,5. A janela
        # curta reflete so a ultima meia hora, entao no fim do pregao as zonas
        # ficam para tras enquanto o preco ja saiu delas.
        # O zigzag ja usava mids_dia (linha abaixo) — as zonas eram a excecao.
        self.zonas = a9.zonas_de(list(self.mids_dia))
        self.pernadas = a9.zigzag(list(self.mids_dia), FILTRO_ZIG)
        if len(self.pernadas) >= PERNADAS_MIN:
            self.alvo = a9.pct(self.pernadas, ALVO_PCT)
            self.stop = a9.pct(self.pernadas, STOP_PCT)
        else:
            self.alvo = self.stop = None
        self.sigma = _desvio(self.mids_dia)

    def passo(self) -> dict | None:
        """Avalia o snapshot corrente. Devolve evento criado ou None.

        Deve ser chamado no mesmo ritmo do coletor (~10/s).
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

    def _procura_entrada(self, mid: float, comp: int, vend: int) -> dict | None:
        direcao, borda = a9.decisao_entrada(
            mid, comp, vend, self.zonas, self.alvo, self.stop)
        if not direcao:
            return None
        alvo, stop = self.alvo, self.stop
        if alvo is None or stop is None:      # decisao_entrada ja recusa, guarda p/ tipo
            return None
        agora = self._relogio()
        self.posicao = {
            "abre": agora,
            "entrada": mid,
            "direcao": direcao,
            "borda": borda,
            "alvo": alvo,
            "stop": stop,
            "alvoPreco": mid + direcao * alvo,
            "stopPreco": mid - direcao * stop,
        }
        return {
            "evento": "entrada",
            "ts": agora,
            "direcao": direcao,
            "entrada": mid,
            "borda": borda,
            "alvo": round(alvo, 1),
            "stop": round(stop, 1),
            "comp": comp,
            "vend": vend,
            "modo": self.modo,
        }

    def _gerencia(self, mid: float) -> dict | None:
        p = self.posicao
        if p is None:
            return None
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
        return {"evento": "saida", **trade, "modo": self.modo}

    # -------------------------------------------------------------- saída
    def estado(self) -> dict:
        """Retrato para o contrato do WS. Campos estáveis — o app depende deles."""
        pnls = [t["pnl"] for t in self.trades]
        acertos = sum(1 for x in pnls if x > 0)
        p = self.posicao
        return {
            "ativo": self.ativo,
            "modo": self.modo,
            "mid": self.ultimo_mid,
            "zonas": [list(z) for z in self.zonas],
            "pernadas": len(self.pernadas),
            "pernada_mediana": round(a9.pct(self.pernadas, 50)) if self.pernadas else None,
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
                "mediana": round(a9.pct(pnls, 50), 1) if pnls else None,
                "acerto": round(acertos / len(pnls) * 100, 1) if pnls else None,
            },
            "sigma": self.sigma,
            "erro": self.ultimo_erro,
        }

    @staticmethod
    def _normaliza_modo(modo: str) -> str:
        return "real" if modo == "real" else "paper"


def _desvio(mids) -> float | None:
    """Desvio-padrão do mid na janela — descritor de volatilidade, não sinal."""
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


def _relogio_padrao() -> float:
    import time
    return time.time()
