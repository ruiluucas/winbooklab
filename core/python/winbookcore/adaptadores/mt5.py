from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from ..dominio.lado import LADO_ASK, LADO_BID, lado_das_flags, lado_inferido
from ..dominio.mercado import ResultadoOrdem, Snapshot, Tick
from ..portas.fonte_mercado import ErroDeFonte

BRT = timezone(timedelta(hours=-3))

COPY_TICKS_ALL = -1
COPY_TICKS_TRADE = 2

COUNT_TICKS = 600

SATURACAO_LOTE = COUNT_TICKS

PAGINAS_MAX = 10

PAGINA_COUNT = 5_000

TICKS_BATIDA = 2_000

def segundo_do(time_msc: int) -> int:
    return int(time_msc) // 1000

def _normaliza_linha(x) -> tuple:
    if len(x) == 8:
        t_time, bid, ask, last, vol, msc, flags, vol_real = x
        return (int(t_time), float(bid), float(ask), float(last), float(vol),
                int(msc), int(flags), float(vol_real))
    raise ValueError(f"linha de tick com {len(x)} campos; esperado 8")

def _cliente_base():
    from ..mt5_cliente import ClienteMT5
    return ClienteMT5

def _aceita_timeout(cliente) -> bool:
    import inspect  # noqa: PLC0415

    try:
        params = inspect.signature(cliente.copy_ticks_from).parameters
    except (TypeError, ValueError):
        return False
    return "timeout" in params

class FonteMT5:

    def __init__(self, host: str | None = None, port: int | None = None,
                 simbolo: str = "WINZ26", com_book: bool = False,
                 cliente=None):
        base = _cliente_base()
        self._c = cliente or base(host, port, simbolo, com_book=com_book,
                                  tentativas_conexao=0)
        self.simbolo = simbolo
        self.com_book = com_book
        self.lotes_saturados = 0
        self.ultimo_lote = 0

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
            return self._c.reconectar(parar=parar, teto=30.0, base=2.0)
        except Exception:  # noqa: BLE001
            return False

    def vivo(self) -> bool:
        return bool(self._c.vivo())

    def ler_book(self) -> Snapshot | None:
        t0 = time.perf_counter_ns()
        try:
            r = self._c.book()
        except Exception as e:  # noqa: BLE001
            raise ErroDeFonte(str(e)) from e
        t1 = time.perf_counter_ns()
        if not r:
            return None
        bid, ask, ladder = r
        if not ladder:
            return None
        if not (bid > 0 or ask > 0):
            return None
        norm = tuple((LADO_BID if int(l) == 2 else LADO_ASK, int(p), int(v))
                     for l, p, v in ladder)
        return Snapshot(ts=datetime.now(BRT), t_recv_ns=t1,
                        bid=float(bid), ask=float(ask), ladder=norm,
                        t_ponte_ns=t1, t_commit_ns=t1, rtt_ponte_ns=t1 - t0)

    def ler_ticks_janela(self, desde_s: int, ultimo_msc: int = 0, *,
                         count: int | None = None) -> list:
        t0 = time.perf_counter_ns()
        saturou = False
        try:
            kwargs = {"count": count if count else COUNT_TICKS,
                      "flags": COPY_TICKS_TRADE}
            if _aceita_timeout(self._c):
                kwargs["timeout"] = 8 if count else 5
            linhas = self._c.copy_ticks_from(desde_s, **kwargs)
            n_bruto = len(linhas or [])

            if len(linhas or []) >= SATURACAO_LOTE:
                linhas, paginas, sobrou = self._pagina_o_resto(
                    linhas, desde_s, kwargs)
                if sobrou:
                    saturou = True
        except Exception as e:  # noqa: BLE001
            raise ErroDeFonte(str(e)) from e
        finally:
            self.ultimo_rtt_ns = time.perf_counter_ns() - t0

        if saturou:
            self.lotes_saturados += 1
        self.ultimo_lote = len(linhas) if linhas else 0

        if not linhas:
            return []
        return [_normaliza_linha(x) for x in linhas]

    def _pagina_o_resto(self, primeira: list, desde_s: int,
                        kwargs: dict) -> tuple[list, int, bool]:
        total = list(primeira)
        paginas = 0
        ultimo_msc = max(int(x[5]) for x in total)
        vistos: set[tuple] = {
            (int(x[5]), float(x[3]), float(x[7]), int(x[6])) for x in total
        }
        segundo = desde_s

        while paginas < PAGINAS_MAX:
            pedido = dict(kwargs)
            pedido["count"] = PAGINA_COUNT
            linhas = self._c.copy_ticks_from(segundo, **pedido)
            paginas += 1
            if linhas is None:
                return total, paginas, True
            if not linhas:
                return total, paginas, False

            novas, gatilho = [], None
            for idx, x in enumerate(linhas):
                assinatura = (int(x[5]), float(x[3]), float(x[7]), int(x[6]))
                if assinatura in vistos:
                    continue
                vistos.add(assinatura)
                novas.append(x)
                if len(novas) == TICKS_BATIDA and gatilho is None:
                    gatilho = int(x[5])

            novo_ultimo = max(int(x[5]) for x in linhas)
            progresso = novo_ultimo > ultimo_msc
            total.extend(novas)
            if progresso:
                ultimo_msc = novo_ultimo

            if gatilho is not None:
                if not kwargs.get("count"):
                    return total, paginas, False

            if not progresso:
                if segundo > segundo_do(ultimo_msc):
                    return total, paginas, True
                segundo = segundo_do(ultimo_msc) + 1
                continue

            segundo = segundo_do(ultimo_msc)

        return total, paginas, True

    def ler_ticks_range(self, de_s: int, ate_s: int) -> list:
        f = getattr(self._c, "copy_ticks_range", None)
        if not callable(f):
            return []
        try:
            linhas = f(int(de_s), int(ate_s), flags=COPY_TICKS_TRADE)
        except Exception as e:  # noqa: BLE001
            raise ErroDeFonte(str(e)) from e
        if isinstance(linhas, dict):
            motivo = str(linhas.get("erro") or linhas)[:160]
            raise ErroDeFonte(f"MT5 ocupado na recuperacao: {motivo}")
        if not linhas:
            return []
        return [_normaliza_linha(x) for x in linhas]

    def tick_de_linha(self, linha, seq: int = 0) -> Tick:
        (t_time, bid, ask, last, vol, msc, flags, vol_real) = linha
        agora_ns = time.perf_counter_ns()
        recv = agora_ns + (int(seq) if seq else 0)
        return Tick(ts=datetime.now(BRT),
                    symbol=self.simbolo, time_msc=msc,
                    bid=bid, ask=ask, last=last,
                    volume=vol_real or vol,
                    lado=lado_das_flags(flags, last, bid, ask),
                    t_recv_ns=recv, t_ponte_ns=agora_ns,
                    t_commit_ns=recv, rtt_ponte_ns=self.ultimo_rtt_ns,
                    flags_tick=flags)

    def agora_servidor(self) -> int:
        try:
            agora = self._c.agora_servidor()
        except Exception:  # noqa: BLE001
            return 0
        try:
            return int(agora or 0)
        except (TypeError, ValueError):
            return 0

    def posicoes(self, symbol: str | None = None) -> list[dict] | None:
        try:
            r = self._c.posicoes(symbol)
        except Exception:  # noqa: BLE001
            return None
        if isinstance(r, dict):
            return None
        if not isinstance(r, list):
            return None
        return [p for p in r if isinstance(p, dict)]

    def negocios(self, de_epoch_s: int, ate_epoch_s: int,
                 symbol: str | None = None) -> list[dict] | None:
        try:
            r = self._c.negocios(de_epoch_s, ate_epoch_s, symbol)
        except Exception:  # noqa: BLE001
            return None
        if isinstance(r, dict):
            return None
        if not isinstance(r, list):
            return None
        return [d for d in r if isinstance(d, dict)]

class ExecutorMT5:

    def __init__(self, cliente_fonte: FonteMT5):
        self._fonte = cliente_fonte

    def capacidade(self) -> bool:
        return bool(self._fonte._c.ordem_habilitada())

    def posicoes(self, symbol: str | None = None):
        return self._fonte.posicoes(symbol)

    def negocios(self, de_epoch_s: int, ate_epoch_s: int,
                 symbol: str | None = None):
        return self._fonte.negocios(de_epoch_s, ate_epoch_s, symbol)

    def enviar_dict(self, request: dict) -> dict:
        if not self._fonte._c.ordem_habilitada():
            return {"retcode": None,
                    "comment": "MT5_ALLOW_TRADING != 1"}
        try:
            r = self._fonte._c.envia_ordem_crua(request)
        except Exception as e:  # noqa: BLE001 — emergência não levanta
            return {"retcode": None, "comment": str(e)[:200]}
        if isinstance(r, dict):
            return r
        return {"retcode": getattr(r, "retcode", None),
                "comment": getattr(r, "comment", "") or "",
                "price": getattr(r, "price", None),
                "volume": getattr(r, "volume", None)}

    def enviar(self, etapa: str, direcao: int, volume: float, preco: float,
               symbol: str, ident: str | None = None) -> ResultadoOrdem:
        if not self._fonte._c.ordem_habilitada():
            return ResultadoOrdem(etapa, False, "MT5_ALLOW_TRADING != 1")
        try:
            r = self._fonte._c.envia_ordem(etapa, direcao, volume, preco,
                                           simbolo=symbol, ident=ident)
            if isinstance(r, dict):
                retcode = r.get("retcode")
                comentario = r.get("comment") or ""
                preco_exec = r.get("price")
                volume_exec = r.get("volume")
            else:
                retcode = getattr(r, "retcode", None)
                comentario = getattr(r, "comment", "") or ""
                preco_exec = getattr(r, "price", None)
                volume_exec = getattr(r, "volume", None)
            ok = retcode == 10009
            if ok:
                preco_exec = _numero_positivo(preco_exec)
                volume_exec = _numero_positivo(volume_exec)
                return ResultadoOrdem(etapa, True, None,
                                      preco_exec=preco_exec,
                                      volume_exec=volume_exec)
            motivo = f"retcode={retcode} {comentario}".strip()
            return ResultadoOrdem(etapa, False, motivo[:200])
        except Exception as e:  # noqa: BLE001
            return ResultadoOrdem(etapa, False, str(e)[:200])

def _numero_positivo(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f > 0 else None

__all__ = ["FonteMT5", "ExecutorMT5", "BRT"]

