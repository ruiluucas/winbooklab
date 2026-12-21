from __future__ import annotations

"""Loader unico do cache parquet dos 5 pregoes (research/cache/win_YYYYMMDD.parquet).

Uso (consumidor de pesquisa; leitura apenas):

    import cache_loader as C
    d = C.carrega("2026-12-08")
    d.bts, d.mid, d.pb, d.qb, d.pa, d.qa
    d.ts, d.last, d.vol, d.lado, d.sel_t

Schema (ver research/gerar_cache_5dias.py):
  row group 0 = TICKS     : ts_ns, last, vol, flags_tick, lado_valido, bid, ask
  row group 1 = SNAPSHOTS : ts_ns, n_linhas, bid_px_0..9, bid_qty_0..9,
                            ask_px_0..9, ask_qty_0..9, gap_apos, gap_antes,
                            nivel_ausente

Convencoes:
  - ts em segundos (float) = ts_ns / 1e9; bts/ts sao epoch UTC.
  - `pb/pq` = BID (nivel 0 = melhor bid, preco decrescente);
    `pa/qa` = ASK (nivel 0 = melhor ask, preco crescente).
  - `mid = (pa[:,0] + pb[:,0]) / 2`.
  - recorte de janela padrao: SOD_LO..SOD_HI (09:52:38.1 .. 14:41:57.9),
    o mesmo de experimento_fora_da_caixa.Dia.
  - 4 snapshots tem 19 linhas: os niveis ausentes vem 0.0 (nivel_ausente
    bitmask). Nao ha crash: arrays seguem (n,10).
"""
import os

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(RAIZ, "research", "cache")
DIAS = ("2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14")
NS = 1_000_000_000.0
SOD_LO, SOD_HI = 35558.1, 52917.9


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def _grupos(dia):
    import pyarrow.parquet as pq
    p = pq.ParquetFile(os.path.join(CACHE, f"win_{dia.replace('-', '')}.parquet"))
    return p.read_row_group(0), p.read_row_group(1)


def _blocos(dia):
    tk, sn = _grupos(dia)
    ts = tk.column("ts_ns").to_numpy().astype(np.int64) / NS
    last = np.nan_to_num(tk.column("last").to_numpy(), nan=0.0)
    vol = np.nan_to_num(tk.column("vol").to_numpy(), nan=0.0)
    flags = tk.column("flags_tick").to_numpy()
    lv = tk.column("lado_valido").to_numpy().astype(bool)
    bid_t = np.nan_to_num(tk.column("bid").to_numpy(), nan=-1.0)
    ask_t = np.nan_to_num(tk.column("ask").to_numpy(), nan=-1.0)

    bts = sn.column("ts_ns").to_numpy().astype(np.int64) / NS
    nlin = sn.column("n_linhas").to_numpy()

    def col(prefixo):
        return np.column_stack([sn.column(f"{prefixo}_{k}").to_numpy()
                                for k in range(10)]).astype(np.float64)

    pb = col("bid_px")
    qb = col("bid_qty")
    pa = col("ask_px")
    qa = col("ask_qty")
    gap_apos = sn.column("gap_apos").to_numpy().astype(bool)
    gap_antes = sn.column("gap_antes").to_numpy().astype(bool)
    return {"ts": ts, "last": last, "vol": vol, "flags": flags, "lv": lv,
            "bid_t": bid_t, "ask_t": ask_t,
            "bts": bts, "nlin": nlin, "pb": pb, "qb": qb, "pa": pa, "qa": qa,
            "gap_apos": gap_apos, "gap_antes": gap_antes}


class Dia:
    """Um pregao do cache, com recorte padrao da janela comum."""

    def __init__(self, dia, janela=True):
        b = _blocos(dia)
        self.dia = dia
        self.nlin = b["nlin"]
        self.gap_apos = b["gap_apos"]
        self.gap_antes = b["gap_antes"]
        self._ts_all = b["ts"]
        self._last_all = b["last"]
        self._vol_all = b["vol"]
        self._flags_all = b["flags"]
        self._lv_all = b["lv"]
        self._bid_all = b["bid_t"]
        self._ask_all = b["ask_t"]
        self._bts_all = b["bts"]
        self._pb_all = b["pb"]
        self._qb_all = b["qb"]
        self._pa_all = b["pa"]
        self._qa_all = b["qa"]
        if janela:
            self._aplica_janela()

    def _aplica_janela(self):
        sb = np.array([_sod(t) for t in self._bts_all])
        sel = (sb >= SOD_LO) & (sb <= SOD_HI)
        self.bts = self._bts_all[sel]
        self.pb = self._pb_all[sel]
        self.qb = self._qb_all[sel]
        self.pa = self._pa_all[sel]
        self.qa = self._qa_all[sel]
        self.gap_apos = self.gap_apos[sel]
        self.gap_antes = self.gap_antes[sel]
        self.nlin = self.nlin[sel]
        self.mid = (self.pa[:, 0] + self.pb[:, 0]) / 2.0
        self.n = len(self.bts)
        st = np.array([_sod(t) for t in self._ts_all])
        sel_t = (st >= SOD_LO) & (st <= SOD_HI)
        self.ts = self._ts_all[sel_t]
        self.last = self._last_all[sel_t]
        self.vol = self._vol_all[sel_t]
        self.flags = self._flags_all[sel_t]
        self.lado_valido = self._lv_all[sel_t]
        self.bid_t = self._bid_all[sel_t]
        self.ask_t = self._ask_all[sel_t]

    def lado(self):
        """+1 compra, -1 venda, 0 neutro/sem lado (lado_valido do cache)."""
        out = np.zeros(len(self.ts), dtype=np.int8)
        lv = self.lado_valido
        compra = lv & (self.flags & 32 > 0) & (self.flags & 64 == 0)
        venda = lv & (self.flags & 64 > 0) & (self.flags & 32 == 0)
        out[compra] = 1
        out[venda] = -1
        return out


def carrega(dia, janela=True):
    return Dia(dia, janela=janela)
