from __future__ import annotations

import threading
from collections import deque

from ..dominio import a9
from ..dominio.ifr import bloqueia_por_ifr
from ..dominio.a9_incremental import (
    DesvioIncremental, ZigZagIncremental, ZonasIncrementais,
)
from ..dominio.parametros import (
    ALVO_PCT, CONFIRMACAO_REAL, CUSTO_SEM_SPREAD, EMA_INCLINACAO_JANELA_S,
    MARGEM_ALVO_PTS,
    EMA_MEIA_VIDA_S, FILTRO_ZIG, JANELA_AGRESSAO, JANELA_INSTANTANEA_S,
    JAN_DIA, JAN_DIA_MAX, JAN_MEMORIA, PERNADAS_MIN, STOP_PCT,
)

class SessaoA9:

    def __init__(self, simbolo: str = "WING27", modo: str = "paper",
                 relogio=None, latencia_execucao_ms: int = 0,
                 filtro_confluencia: bool = False):
        self.simbolo = simbolo
        self.modo = self._normaliza_modo(modo)
        self.ativo = False
        self._relogio = relogio or _relogio_padrao
        self.latencia_execucao_ms = int(latencia_execucao_ms or 0)
        self._pendente: dict | None = None
        self.filtro_confluencia = bool(filtro_confluencia)
        self.micro: dict | None = None

        self.mids = deque(maxlen=JAN_MEMORIA)
        self.mids_dia = deque(maxlen=JAN_DIA_MAX)
        self._zig = ZigZagIncremental(FILTRO_ZIG)
        self._zonas = ZonasIncrementais()
        self._desvio = DesvioIncremental()
        self._mid_inseridos = 0
        self._ticks = deque()
        self._ticks_vol = deque()

        self._lock_fita = threading.Lock()

        self.zonas: list[list[float]] = []
        self.pernadas: list[float] = []
        self.alvo: float | None = None
        self.stop: float | None = None
        self.sigma: float | None = None

        self._ema: float | None = None
        self._ema_ts: float | None = None
        self._ema_hist: deque = deque(maxlen=256)
        self._mid_hist: deque = deque(maxlen=2048)
        self.niveis_vp: tuple = ()
        self.ifr: object | None = None
        self.posicao: dict | None = None
        self.trades: list[dict] = []
        self.perdas_consecutivas: int = 0
        self.capacidade_execucao: bool | None = None
        self.ultimo_mid: float | None = None
        self.ultimo_erro: str | None = None
        self.estado_indeterminado: dict | None = None
        self._ultimo_mid_calculado: float | None = None
        self.ponte = "desligada"
        self.ponte_erro: str | None = None
        self._ultimo_mid_push: float | None = None
        self._ts = 0.0

    def ligar(self, modo: str = "paper", confirmacao: str | None = None) -> dict:
        modo = self._normaliza_modo(modo)
        if modo == "real" and confirmacao != CONFIRMACAO_REAL:
            return {"ok": False, "msg": "modo real exige confirmacao"}
        if modo == "real" and self.capacidade_execucao is False:
            msg = ("modo real exige MT5_ALLOW_TRADING=1 "
                   "(capacidade desligada: nenhuma ordem sairia)")
            self.ultimo_erro = msg
            return {"ok": False, "msg": msg}
        if self.ativo:
            return {"ok": True, "msg": f"ja rodando em {self.modo}"}
        self.modo = modo
        self.ativo = True
        return {"ok": True, "msg": f"rodando em {self.modo}"}

    def parar(self) -> dict:
        self.ativo = False
        return {"ok": True, "msg": "parado"}

    def zera_dia(self) -> None:
        self.mids.clear()
        self.mids_dia.clear()
        self._zig = ZigZagIncremental(FILTRO_ZIG)
        self._zonas = ZonasIncrementais()
        self._desvio = DesvioIncremental()
        self._mid_inseridos = 0
        with self._lock_fita:
            self._ticks.clear()
            self._ticks_vol.clear()
        self.zonas = []
        self.pernadas = []
        self.alvo = None
        self.stop = None
        self.sigma = None
        self.ultimo_mid = None
        self._ultimo_mid_push = None
        self._ultimo_mid_calculado = None
        self.perdas_consecutivas = 0

    def ja_tem_dia(self) -> bool:
        return bool(self.mids_dia)

    def aquecer(self, mids_hist) -> int:
        if not mids_hist:
            return 0
        mids = list(mids_hist)[-JAN_DIA:]
        janela = mids + list(self.mids_dia)
        self.mids_dia.clear()
        self.mids_dia.extend(janela[-JAN_DIA_MAX:])
        self.mids.clear()
        self.mids.extend(janela[-JAN_MEMORIA:])
        self.ultimo_mid = janela[-1]
        self._zig = ZigZagIncremental(FILTRO_ZIG)
        self._zonas = ZonasIncrementais()
        self._desvio = DesvioIncremental()
        self._mid_inseridos = 0
        for m in self.mids_dia:
            self._alimenta_incremental(m)

        self._ultimo_mid_push = janela[-1]
        self._recalcula()
        self._ultimo_mid_calculado = janela[-1]
        return len(mids)

    def empurra(self, mid: float | None, ts: float | None = None,
                lateral=None) -> None:
        if mid is None:
            return
        ts = self._relogio() if ts is None else ts
        self._ts = ts
        self.ultimo_mid = mid
        if mid != self._ultimo_mid_push:
            self.mids.append(mid)
            self.mids_dia.append(mid)
            self._alimenta_incremental(mid)
            self._ultimo_mid_push = mid
        self._atualiza_ema(mid, ts)
        self._poda_agressao(ts)

    def _atualiza_ema(self, mid: float, ts: float) -> None:
        if self._ema is None or self._ema_ts is None:
            self._ema = mid
        else:
            dt = ts - self._ema_ts
            alpha = a9.alpha_de_meia_vida(EMA_MEIA_VIDA_S, dt)
            self._ema = a9.ema(self._ema, mid, alpha)
        self._ema_ts = ts
        self._ema_hist.append((ts, self._ema))
        self._mid_hist.append((ts, mid))

    def ema_ha(self, segundos: float) -> float | None:
        if not self._ema_hist:
            return None
        alvo = self._ema_hist[-1][0] - segundos
        escolhido = None
        for t, v in reversed(self._ema_hist):
            if t <= alvo:
                escolhido = v
                break
        return escolhido

    def agressao_janela(self, janela_s: float) -> tuple[int, int]:
        corte = (self._ts or 0.0) - janela_s
        comp = vend = 0
        with self._lock_fita:
            for t, lado in reversed(self._ticks):
                if t < corte:
                    break
                if lado > 0:
                    comp += 1
                elif lado < 0:
                    vend += 1
        return comp, vend

    def mid_ha(self, segundos: float) -> float | None:
        if not self._ts or not self._mid_hist:
            return None
        alvo = self._ts - segundos
        for t, v in reversed(self._mid_hist):
            if t <= alvo:
                return v
        return None

    def empurra_snapshot(self, snap, ts: float | None = None) -> dict | None:
        if snap is None:
            return None
        self.empurra(snap.mid, ts if ts is not None else snap.ts.timestamp())
        p = self._pendente
        if p is None:
            return None
        if not self.ativo:
            self._pendente = None
            return None
        agora = self._relogio()
        if agora < p["t_executa"]:
            return None
        if getattr(snap, "em_leilao", False):
            return None
        preco = float(snap.ask) if p["direcao"] > 0 else float(snap.bid)
        if preco <= 0:
            return None
        ev = self._executa_pendente(preco)
        self._pendente = None
        return ev

    def empurra_tick(self, ts: float, lado: int, volume: float = 0.0) -> None:
        if lado:
            with self._lock_fita:
                self._ticks.append((ts, lado))
                self._ticks_vol.append((ts, lado, float(volume or 0.0)))
        self._poda_agressao(ts)

    def repoe_agressao(self, ticks) -> None:
        with self._lock_fita:
            self._ticks.clear()
            self._ticks_vol.clear()
        for item in ticks:
            ts, lado = item[0], item[1]
            vol = item[2] if len(item) > 2 else 0.0
            if lado:
                self._ticks.append((ts, lado))
                self._ticks_vol.append((ts, lado, float(vol or 0.0)))
        if self._ts:
            self._poda_agressao(self._ts)

    def _poda_agressao(self, agora: float) -> None:
        corte = agora - JANELA_AGRESSAO
        with self._lock_fita:
            while self._ticks and self._ticks[0][0] < corte:
                self._ticks.popleft()
            while self._ticks_vol and self._ticks_vol[0][0] < corte:
                self._ticks_vol.popleft()

    def agressao(self) -> tuple[int, int]:
        comp = vend = 0
        with self._lock_fita:
            for _, lado in self._ticks:
                if lado > 0:
                    comp += 1
                elif lado < 0:
                    vend += 1
        return comp, vend

    def volume_agressao(self) -> tuple[float, float]:
        comp = vend = 0.0
        with self._lock_fita:
            for _, lado, vol in self._ticks_vol:
                if lado > 0:
                    comp += vol
                elif lado < 0:
                    vend += vol
        return comp, vend

    def _recalcula(self) -> None:
        if self._incremental_valido():
            self.pernadas = self._zig.pernadas()
            self.zonas = self._zonas.zonas()
            self.sigma = self._desvio.sigma()
        else:
            mids = list(self.mids_dia)
            self.zonas = a9.zonas_de(mids)
            self.pernadas = a9.zigzag(mids, FILTRO_ZIG)
            self.sigma = _desvio(mids)
        if len(self.pernadas) >= PERNADAS_MIN:
            alvo = a9.pct(self.pernadas, ALVO_PCT)
            piso = CUSTO_SEM_SPREAD + MARGEM_ALVO_PTS
            if alvo is not None and alvo < piso:
                alvo = piso
            self.alvo = alvo
            self.stop = a9.pct(self.pernadas, STOP_PCT)
        else:
            self.alvo = self.stop = None

    def _incremental_valido(self) -> bool:
        return self._mid_inseridos < JAN_DIA_MAX

    def _alimenta_incremental(self, mid: float) -> None:
        self._zig.add(mid)
        self._zonas.add(mid)
        self._desvio.add(mid)
        self._mid_inseridos += 1

    def passo(self) -> dict | None:
        mid = self.ultimo_mid
        if mid is None:
            return None
        if mid != self._ultimo_mid_calculado:
            self._recalcula()
            self._ultimo_mid_calculado = mid
        if not self.ativo:
            return None
        if self.posicao is not None:
            return self._gerencia(mid)
        if len(self.pernadas) >= PERNADAS_MIN:
            comp, vend = self.agressao()
            return self._procura_entrada(mid, comp, vend)
        return None

    def _conflui(self) -> bool:
        from ..dominio.microestrutura import TOLERANCIA_ZONA
        m = self.micro
        if not m:
            return False
        d = m.get("dist_zona")
        if d is None or d > TOLERANCIA_ZONA:
            return False
        ofi = m.get("ofi_1s") or 0.0
        absorcao = m.get("absorcao")
        if abs(ofi) >= 1.0:
            return True
        return absorcao in ("compra", "venda")

    def _bloqueado_por_travas(self, mid: float, direcao: int,
                              comp: int, vend: int) -> bool:
        if a9.FILTRO_DIRECIONAL:
            ema_atual = self._ema
            ema_passado = self.ema_ha(EMA_INCLINACAO_JANELA_S)
            if direcao > 0 and a9.bloqueia_direcional_baixa(
                    mid, ema_atual, ema_passado):
                return True
            if direcao < 0 and a9.bloqueia_direcional(
                    mid, ema_atual, ema_passado):
                return True

        if a9.EXIGIR_NIVEL_VP and a9.bloqueia_sem_nivel(mid, self.niveis_vp):
            return True

        if a9.FILTRO_IFR and bloqueia_por_ifr_estado(
                direcao, self.ifr, a9.IFR_SOBRECOMPRA, a9.IFR_SOBREVENDA):
            return True

        if a9.FILTRO_INSTANTANEO:
            comp_2s, vend_2s = self.agressao_janela(JANELA_INSTANTANEA_S)
            if a9.bloqueia_instantaneo(direcao, comp_2s, vend_2s, mid,
                                       self.mid_ha(JANELA_INSTANTANEA_S)):
                return True
        return False

    def _procura_entrada(self, mid: float, comp: int, vend: int) -> dict | None:
        if self.filtro_confluencia and not self._conflui():
            return None
        direcao, borda = a9.decisao_entrada(
            mid, comp, vend, self.zonas, self.alvo, self.stop)
        if not direcao:
            return None

        if self._bloqueado_por_travas(mid, direcao, comp, vend):
            return None

        alvo, stop = self.alvo, self.stop
        if alvo is None or stop is None:
            return None
        agora = self._relogio()
        if self.latencia_execucao_ms > 0:
            self._pendente = {
                "t_sinal": agora,
                "t_executa": agora + self.latencia_execucao_ms / 1000.0,
                "preco_sinal": mid,
                "direcao": direcao,
                "borda": borda,
            }
            return None
        return self._abre(mid, direcao, borda, agora, alvo, stop, comp, vend)

    def _executa_pendente(self, preco_exec: float) -> dict | None:
        p = self._pendente
        if p is None:
            return None
        alvo, stop = self.alvo, self.stop
        if alvo is None or stop is None:
            self._pendente = None
            return None
        return self._abre(preco_exec, p["direcao"], p["borda"], self._relogio(),
                          alvo, stop, 0, 0, sinal_em=p["t_sinal"],
                          preco_sinal=p["preco_sinal"])

    def _abre(self, preco, direcao, borda, agora, alvo, stop, comp, vend,
              sinal_em=None, preco_sinal=None) -> dict:
        self.posicao = {
            "abre": agora,
            "entrada": preco,
            "direcao": direcao,
            "borda": borda,
            "alvo": alvo,
            "stop": stop,
            "alvoPreco": preco + direcao * alvo,
            "stopPreco": preco - direcao * stop,
        }
        ev = {
            "evento": "entrada",
            "ts": agora,
            "direcao": direcao,
            "entrada": preco,
            "borda": borda,
            "alvo": round(alvo, 1),
            "stop": round(stop, 1),
            "comp": comp,
            "vend": vend,
            "modo": self.modo,
        }
        if sinal_em is not None:
            ev["sinal_em"] = sinal_em
            ev["preco_sinal"] = preco_sinal
            ev["slippage"] = round((preco - preco_sinal) * direcao, 1)
        return ev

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
        pnl = bruto - CUSTO_SEM_SPREAD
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
        if pnl < 0:
            self.perdas_consecutivas += 1
        else:
            self.perdas_consecutivas = 0
        return {"evento": "saida", **trade, "modo": self.modo}

    def estado(self) -> dict:
        pnls = [t["pnl"] for t in self.trades]
        acertos = sum(1 for x in pnls if x > 0)
        p = self.posicao
        return {
            "ativo": self.ativo,
            "modo": self.modo,
            "capacidade_execucao": self.capacidade_execucao,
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
            "ponte": self.ponte,
            "ponte_erro": self.ponte_erro,
            "erro": self.ultimo_erro,
        }

    @staticmethod
    def _normaliza_modo(modo: str) -> str:
        return "real" if modo == "real" else "paper"

def bloqueia_por_ifr_estado(direcao: int, agregador, sobrecompra: float,
                             sobrevenda: float) -> bool:
    if not direcao:
        return False
    if agregador is None:
        return True
    ifr = agregador.ifr_atual()
    return bloqueia_por_ifr(direcao, ifr, sobrecompra, sobrevenda)

def _desvio(mids) -> float | None:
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
