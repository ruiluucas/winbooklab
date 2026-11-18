"""Adaptador MT5: transporte RPyC por trás de `FonteDeMercado`/`ExecutorDeOrdem`.

O QUE MUDOU NA REFATORAÇÃO (e o que NÃO mudou)
    O `mt5_cliente.py` original continua sendo o transporte — reconexão com
    backoff, `market_book_add`, normalização do book e trava de
    `MT5_ALLOW_TRADING` são comportamento provado em produção e não foram
    reescritos. O que muda é a FORMA de expor:

      FonteMT5(fonte=ClienteMT5(...))  implementa `FonteDeMercado`
      ExecutorMT5(cliente=...)         implementa `ExecutorDeOrdem`

    A regra de domínio "book válido tem bid < ask" subiu para
    `dominio/mercado.Snapshot.valido`; este adaptador só converte o formato
    cru do MT5 (que vem com o PIOR preço primeiro) para a entidade.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..dominio.lado import LADO_ASK, LADO_BID, lado_inferido
from ..dominio.mercado import ResultadoOrdem, Snapshot, Tick
from ..portas.fonte_mercado import ErroDeFonte

BRT = timezone(timedelta(hours=-3))


def _cliente_base():
    """Importado tarde: `rpyc` só é exigido por quem usa o adaptador."""
    from ..mt5_cliente import ClienteMT5
    return ClienteMT5


class FonteMT5:
    """`FonteDeMercado` sobre a ponte RPyC do MT5.

    NÃO é thread-safe de propósito: o coletor usa uma instância por thread
    (book e tick), como o v5 fazia. RPyC clássico serializa request/response
    por conexão; compartilhar entre threads transforma polling de 100 ms em fila.
    """

    def __init__(self, host: str | None = None, port: int | None = None,
                 simbolo: str = "WINZ26", com_book: bool = False,
                 cliente=None):
        base = _cliente_base()
        self._c = cliente or base(host, port, simbolo, com_book=com_book,
                                  tentativas_conexao=0)
        self.simbolo = simbolo
        self.com_book = com_book

    # ------------------------------------------------------------ vida
    def abrir(self) -> None:
        try:
            self._c.conectar()
        except Exception as e:  # noqa: BLE001
            raise ErroDeFonte(str(e)) from e

    def fechar(self) -> None:
        try:
            self._c.fechar()
        except Exception:  # noqa: BLE001
            pass

    def reconectar(self, parar=None) -> bool:
        try:
            return self._c.reconectar(parar=parar)
        except Exception:  # noqa: BLE001
            return False

    def vivo(self) -> bool:
        return bool(self._c.vivo())

    # ----------------------------------------------------------- leitura
    def ler_book(self) -> Snapshot | None:
        try:
            r = self._c.book()
        except Exception as e:  # noqa: BLE001
            raise ErroDeFonte(str(e)) from e
        if not r:
            return None
        bid, ask, ladder = r
        if bid >= ask or not ladder:
            return None
        norm = tuple((LADO_BID if int(l) == 2 else LADO_ASK, int(p), int(v))
                     for l, p, v in ladder)
        return Snapshot(ts=datetime.now(BRT), t_recv_ns=_agora_ns(),
                        bid=float(bid), ask=float(ask), ladder=norm)

    def ler_tick(self) -> Tick | None:
        try:
            t = self._c.tick()
        except Exception as e:  # noqa: BLE001
            raise ErroDeFonte(str(e)) from e
        if t is None:
            return None
        bid, ask, last = float(t.bid), float(t.ask), float(t.last)
        return Tick(ts=datetime.now(BRT), symbol=self.simbolo,
                    time_msc=int(t.time_msc), bid=bid, ask=ask, last=last,
                    volume=float(getattr(t, "volume_real", 0.0)),
                    lado=lado_inferido(last, bid, ask), t_recv_ns=_agora_ns())


class ExecutorMT5:
    """`ExecutorDeOrdem` sobre `order_send`. Capacidade decidida no adaptador.

    `MT5_ALLOW_TRADING != 1` recusa aqui — este é o SEGUNDO cadeado. O
    primeiro (modo real + CONFIRMO) é autorização e fica na aplicação.
    """

    def __init__(self, cliente_fonte: FonteMT5):
        self._fonte = cliente_fonte

    def enviar(self, etapa: str, direcao: int, volume: float, preco: float,
               symbol: str) -> ResultadoOrdem:
        if not self._fonte._c.ordem_habilitada():
            return ResultadoOrdem(etapa, False, "MT5_ALLOW_TRADING != 1")
        try:
            r = self._fonte._c.envia_ordem(etapa, direcao, volume, preco,
                                           simbolo=symbol)
            retcode = getattr(r, "retcode", None)
            ok = retcode is None or retcode == 10009   # DONE
            return ResultadoOrdem(etapa, ok, None if ok else f"retcode={retcode}")
        except Exception as e:  # noqa: BLE001
            return ResultadoOrdem(etapa, False, str(e)[:200])


def _agora_ns() -> int:
    import time
    return time.time_ns()


__all__ = ["FonteMT5", "ExecutorMT5", "BRT"]
