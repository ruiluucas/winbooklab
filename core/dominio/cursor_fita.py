from __future__ import annotations

from collections import defaultdict

FOLGA_S = 1

JANELA_PEDIDO_S = 1

I_TIME, I_BID, I_ASK, I_LAST, I_VOL, I_MS, I_FLAGS, I_VOL_REAL = range(8)

MARGEM_FECHAMENTO_MS = 120.0
MARGEM_FECHAMENTO_NS = 120_000_000

ABERTOS_MAX = 4

JANELA_FECHAMENTO_MS = 2000

class CursorFita:

    def __init__(self, fallback_s: int = 0) -> None:
        self.ultimo_msc = 0
        self.ultimo_time_s = 0
        self.agora_s = 0
        self.fallback_s = int(fallback_s or 0)
        self._vistos: dict[int, dict[tuple, int]] = {}
        self._agora_ultimo_poll_ns: int | None = None
        self._abertos: frozenset[int] = frozenset()
        self.coberto_s = 0
        self.total = 0

    def desde(self) -> int:
        base = int(self.agora_s) if self.agora_s else (
            self.ultimo_time_s or int(self.fallback_s))
        if not base:
            return 0
        return max(0, base - JANELA_PEDIDO_S)

    def _agora_poll_anterior(self) -> int | None:
        if self._agora_ultimo_poll_ns is None:
            return None
        return self._agora_ultimo_poll_ns

    def _fechado(self, msc: int, fim_poll_anterior_ns: int | None) -> bool:
        if fim_poll_anterior_ns is None:
            return False
        if msc in self._abertos:
            return False
        if msc < self.ultimo_msc:
            return True
        return msc * 1_000_000 <= fim_poll_anterior_ns + MARGEM_FECHAMENTO_NS

    def novos(self, lote, *, agora_ns: int | None = None) -> list:
        if not lote:
            return []
        ordenado = sorted(lote, key=lambda t: int(t[I_MS]))

        fim_anterior = self._agora_poll_anterior() if agora_ns is not None else None
        fechado = self._fechado if agora_ns is not None else (lambda m, f: False)

        consumido = dict(self._vistos)
        contador: dict[int, dict[tuple, int]] = {}
        saida = []
        ultimo_lote = int(ordenado[-1][I_MS])

        for t in ordenado:
            msc = int(t[I_MS])
            if msc < self.ultimo_msc and not fechado(msc, fim_anterior):
                pass
            elif msc < self.ultimo_msc and msc != ultimo_lote:
                continue
            contagem = contador.setdefault(msc, defaultdict(int))
            assinatura = (msc, float(t[I_LAST]), float(t[I_VOL_REAL]),
                          int(t[I_FLAGS]))
            contagem[assinatura] += 1
            if contagem[assinatura] <= consumido.get(msc, {}).get(assinatura, 0):
                continue
            saida.append(t)

        if not saida:
            return []

        novo_msc = max(int(t[I_MS]) for t in saida)
        novo_time = max(int(t[I_TIME]) for t in saida)
        vistos: dict[int, dict[tuple, int]] = {}
        for t in ordenado:
            msc = int(t[I_MS])
            assinatura = (msc, float(t[I_LAST]), float(t[I_VOL_REAL]),
                          int(t[I_FLAGS]))
            vistos.setdefault(msc, {})
            vistos[msc][assinatura] = vistos[msc].get(assinatura, 0) + 1
        for msc in self._abertos:
            if msc not in vistos and msc in self._vistos:
                vistos[msc] = self._vistos[msc]
        self._vistos = vistos
        self.ultimo_msc = novo_msc
        self.ultimo_time_s = max(self.ultimo_time_s, novo_time)
        self.total += len(saida)

        if agora_ns is not None:
            ultimo = max(vistos) if vistos else 0
            self._abertos = frozenset(
                {ultimo} if ultimo and not fechado(ultimo, agora_ns) else set())
            self._agora_ultimo_poll_ns = agora_ns
            self._vistos = {m: c for m, c in vistos.items()
                            if m in self._abertos or m == self.ultimo_msc}
        return saida

    def atualizar_cobertura(self) -> None:
        if self.ultimo_msc <= 0:
            return
        self.coberto_s = max(self.coberto_s, self.ultimo_msc // 1000)

    def coberto_ate_s(self) -> int:
        base = self.coberto_s or self.ultimo_time_s
        return max(base, int(self.agora_s or 0))

    def esquecer(self) -> None:
        self.ultimo_msc = 0
        self.ultimo_time_s = 0
        self._vistos.clear()
        self._agora_ultimo_poll_ns = None
        self._abertos = frozenset()
        self.coberto_s = 0
