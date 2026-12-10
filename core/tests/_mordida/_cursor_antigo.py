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
        limite_ns = fim_poll_anterior_ns + MARGEM_FECHAMENTO_NS
        return msc * 1_000_000 <= limite_ns

    def novos(self, lote, agora_ns=None) -> list:
        if not lote:
            return []
        ordenado = sorted(lote, key=lambda t: int(t[I_MS]))
        consumido = self._vistos.get(self.ultimo_msc, {}) if self.ultimo_msc else {}
        contador: dict[tuple, int] = defaultdict(int)
        saida = []
        for t in ordenado:
            msc = int(t[I_MS])
            if msc < self.ultimo_msc:
                continue
            if msc == self.ultimo_msc:
                assinatura = (msc, float(t[I_LAST]), float(t[I_VOL_REAL]), int(t[I_FLAGS]))
                vistos = consumido.get(assinatura, 0)
                contador[assinatura] += 1
                if contador[assinatura] <= vistos:
                    continue
                saida.append(t)
                continue
            saida.append(t)
        if not saida:
            return []
        novo_msc = max(int(t[I_MS]) for t in saida)
        novo_time = max(int(t[I_TIME]) for t in saida)
        ocor: dict[int, dict[tuple, int]] = {}
        for t in ordenado:
            msc = int(t[I_MS])
            if msc != novo_msc:
                continue
            assinatura = (msc, float(t[I_LAST]), float(t[I_VOL_REAL]), int(t[I_FLAGS]))
            ocor.setdefault(msc, {})
            ocor[msc][assinatura] = ocor[msc].get(assinatura, 0) + 1
        self._vistos = ocor
        self.ultimo_msc = novo_msc
        self.ultimo_time_s = max(self.ultimo_time_s, novo_time)
        self.total += len(saida)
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
