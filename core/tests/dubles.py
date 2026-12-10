from __future__ import annotations

from datetime import datetime, timezone

from winbookcore.dominio.lado import LADO_ASK, LADO_BID, lado_inferido
from winbookcore.dominio.mercado import AgregadoSegundo, ResultadoOrdem, Snapshot, Tick

BRT = timezone.utc

def snapshot(mid: float, ts: float = 1_700_000_000.0, spread: int = 5,
             niveis: int = 5, t_recv_ns: int = 0) -> Snapshot:
    meio = int(mid)
    ladder = []
    for i in range(niveis):
        ladder.append((LADO_BID, meio - spread // 2 - i * 5, 100 + i))
    for i in range(niveis):
        ladder.append((LADO_ASK, meio + spread // 2 + i * 5, 90 + i))
    bid = meio - spread // 2
    ask = meio + spread // 2
    return Snapshot(ts=datetime.fromtimestamp(ts, BRT), t_recv_ns=t_recv_ns,
                    bid=float(bid), ask=float(ask), ladder=tuple(ladder))

def tick(ts: float, bid: float, ask: float, last: float, volume: float = 1.0,
         time_msc: int | None = None) -> Tick:
    return Tick(ts=datetime.fromtimestamp(ts, BRT), symbol="WINZ26",
                time_msc=time_msc if time_msc is not None else int(ts * 1000),
                bid=bid, ask=ask, last=last, volume=volume,
                lado=lado_inferido(last, bid, ask))

class FonteFalsa:

    def __init__(self, books=None, ticks=None):
        self._books = list(books or [])
        self._ticks = list(ticks or [])
        self.aberto = False
        self.fechado = False
        self.reconexoes = 0

    def abrir(self):
        self.aberto = True

    def fechar(self):
        self.fechado = True

    def ler_book(self):
        return self._books.pop(0) if self._books else None

    def ler_ticks_janela(self, desde_s, ultimo_msc=0, *, count=None):
        return [self._ticks.pop(0)] if self._ticks else []

    def reconectar(self, parar=None):
        self.reconexoes += 1
        return True

class ExecutorFalso:

    def __init__(self, falhar=False, posicoes=None, negocios=None):
        self.chamadas: list[tuple] = []
        self.falhar = falhar
        self._posicoes = posicoes
        self._negocios = negocios

    def enviar(self, etapa, direcao, volume, preco, symbol):
        self.chamadas.append((etapa, direcao, volume, preco, symbol))
        if self.falhar:
            raise RuntimeError("ponte caiu")
        return ResultadoOrdem(etapa, True, None,
                              preco_exec=float(preco), volume_exec=volume)

    def posicoes(self, symbol=None):
        if self._posicoes is None:
            raise AttributeError("duble sem consulta de posicoes")
        return self._posicoes

    def negocios(self, de_epoch_s, ate_epoch_s, symbol=None):
        if self._negocios is None:
            raise AttributeError("duble sem consulta de negocios")
        return self._negocios

class GravadorFalso:

    def __init__(self):
        self.books: list[Snapshot] = []
        self.ticks: list[Tick] = []
        self.agregados: list[AgregadoSegundo] = []
        self.eventos: list[dict] = []
        self.iniciado = False
        self.parado = False

    def gravar_book(self, snap, symbol=None):
        self.books.append(snap)

    def gravar_tick(self, t):
        self.ticks.append(t)

    def gravar_agregado(self, a):
        self.agregados.append(a)

    def gravar_evento(self, ev):
        self.eventos.append(ev)

    def iniciar(self):
        self.iniciado = True

    def parar(self):
        self.parado = True

    def estatisticas(self):
        return {"buffer": 0, "decisoes": len(self.eventos), "descartados": 0,
                "gravados": {}, "erro": None, "conectado": True}

class LeitorFalso:

    def __init__(self, mids=None):
        self._mids = list(mids or [])

    def mids_do_dia(self, symbol, limite=200_000):
        return list(self._mids[-limite:])

class PublicadorFalso:

    def __init__(self):
        self.publicados: list[dict] = []
        self.iniciado = False

    def iniciar(self):
        self.iniciado = True

    def parar(self):
        pass

    def publicar(self, dados):
        self.publicados.append(dados)

class PontaFalsa:

    def __init__(self, falhar=0):
        self.chamadas: list[str] = []
        self.falhar = falhar

    def prepara(self):
        self.chamadas.append("prepara")
        if self.falhar > 0:
            self.falhar -= 1
            from winbookcore.portas.fonte_mercado import ErroDeFonte
            raise ErroDeFonte("conexao 127.0.0.1:1: [Errno 111] refused")
        return self

    def iniciar(self):
        self.chamadas.append("iniciar")
        return self

    def parar(self):
        self.chamadas.append("parar")
        return self

    def reassinar(self, qual: str) -> dict:
        self.chamadas.append(f"reassinar:{qual}")
        return {"ok": True, "qual": qual, "msg": "reassinado (falsa)"}
