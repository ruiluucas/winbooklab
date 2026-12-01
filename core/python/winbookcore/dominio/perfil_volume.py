"""Volume Profile incremental: Session, Rolling, Delta e níveis estruturais.

POR QUE ESTE ARQUIVO EXISTE
    O perfil de volume existia SÓ em `research/`, recalculado do zero a cada
    consulta sobre uma lista de ticks. Isso serve para pesquisa (roda uma vez,
    responde) e não serve para o motor ao vivo: recalcular 20 mil ticks a 20 Hz
    custa mais que o polling do book.

    Aqui a acumulação é INCREMENTAL: cada tick entra em O(1) no bin do preço e
    é isso. `resumo()` percorre só os bins existentes (centenas, não milhares)
    e só quando alguém pede.

SEM I/O
    Nenhum método abre socket, lê relógio ou fala com banco. `ts` vem de fora.

SEM LOOK-AHEAD
    `SessionProfile` só acumula o que já chegou. O `perfil_d1` é o da sessão
    ENCERRADA — nunca do futuro.

CONVENÇÃO DE BIN
    `bin_pontos` padrão 5 (1 tick do WIN). Preço é arredondado ao múltiplo de
    `bin_pontos` MAIS PRÓXIMO. Com 15 ou 25 os bins agrupam vários ticks, o
    que reduz ruído de POC mas alarga VAH/VAL.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

#: Fração do volume que a Value Area precisa cobrir.
VAL_PCT = 0.70
#: HVN: volume do bin >= isto × média dos bins.
HVN_FATOR = 2.0
#: LVN: volume do bin <= isto × média dos bins.
LVN_FATOR = 0.4


def arredonda_bin(preco: float, bin_pontos: int = 5) -> float:
    """Preço -> centro do bin mais próximo.

    `round()` do Python é banker's (round(2.5)=2). Para bin de preço isso
    desloca alternadamente para cima e para baixo, o que quebra a
    contiguidade dos bins. Aqui é half-up, igual ao `Math.round` do JS.
    """
    if bin_pontos <= 0:
        raise ValueError("bin_pontos tem de ser > 0")
    return math.floor(preco / bin_pontos + 0.5) * bin_pontos


@dataclass
class NivelVolume:
    """Acumulador de UM bin de preço."""

    preco: float
    vol_total: float = 0.0
    vol_compra: float = 0.0
    vol_venda: float = 0.0
    n_ticks: int = 0

    @property
    def delta(self) -> float:
        """Compra agressiva menos venda agressiva. Lado 0 não entra."""
        return self.vol_compra - self.vol_venda

    def soma(self, volume: float, lado: int) -> None:
        """Acumula um negócio. `lado` 0 soma no total, mas não no Delta.

        O volume existe mesmo quando o lado é desconhecido — jogá-lo fora
        subestimaria o perfil inteiro. Ele entra em `vol_total` (POC, VAH,
        VAL, HVN, LVN) e fica de fora do Delta, que é a única conta que
        depende de saber quem agrediu.
        """
        v = float(volume or 0.0)
        if v <= 0:
            return
        self.vol_total += v
        self.n_ticks += 1
        if lado > 0:
            self.vol_compra += v
        elif lado < 0:
            self.vol_venda += v


@dataclass
class Resumo:
    """Níveis estruturais calculados a partir dos bins."""

    poc: float | None = None
    vah: float | None = None
    val: float | None = None
    hvn: list[float] = field(default_factory=list)
    lvn: list[float] = field(default_factory=list)
    vol_total: float = 0.0
    delta: float = 0.0
    n_bins: int = 0

    def vazio(self) -> bool:
        return self.poc is None


class _Acumulador:
    """Base comum: bins por preço + cálculo de níveis."""

    def __init__(self, bin_pontos: int = 5) -> None:
        self.bin_pontos = int(bin_pontos)
        self.bins: dict[float, NivelVolume] = {}
        self.vol_total = 0.0
        self.delta = 0.0
        self._sujo = True
        self._cache: Resumo | None = None

    # ---------------------------------------------------------- entrada
    def soma(self, preco: float, volume: float, lado: int = 0) -> None:
        # Preço <= 0 não é negócio: é leilão sem `last`, tick corrompido ou
        # sentinela do MT5. Deixar entrar zera/degenera POC, VAH e VAL — o
        # perfil passa a apontar para um preço que nunca existiu, e toda a
        # distância a zona (que arma absorção/exaustão) fica errada.
        # (auditoria 01/12/2026)
        if preco is None or preco <= 0:
            return
        b = arredonda_bin(preco, self.bin_pontos)
        nv = self.bins.get(b)
        if nv is None:
            nv = NivelVolume(preco=b)
            self.bins[b] = nv
        antes_total = nv.vol_total
        antes_delta = nv.delta
        nv.soma(volume, lado)
        self.vol_total += nv.vol_total - antes_total
        self.delta += nv.delta - antes_delta
        if nv.vol_total != antes_total:
            self._sujo = True

    def _subtrai(self, preco: float, volume: float, lado: int) -> None:
        """Remove um negócio que saiu da janela (usado pelo Rolling)."""
        b = arredonda_bin(preco, self.bin_pontos)
        nv = self.bins.get(b)
        if nv is None:
            return
        v = float(volume or 0.0)
        if v <= 0:
            return
        antes_total, antes_delta = nv.vol_total, nv.delta
        nv.vol_total = max(0.0, nv.vol_total - v)
        nv.n_ticks = max(0, nv.n_ticks - 1)
        if lado > 0:
            nv.vol_compra = max(0.0, nv.vol_compra - v)
        elif lado < 0:
            nv.vol_venda = max(0.0, nv.vol_venda - v)
        self.vol_total = max(0.0, self.vol_total - (antes_total - nv.vol_total))
        self.delta -= (antes_delta - nv.delta)
        if nv.vol_total <= 0:
            self.bins.pop(b, None)
        self._sujo = True

    # ----------------------------------------------------------- saída
    def resumo(self) -> Resumo:
        """POC, VAH, VAL, HVN, LVN. Cacheado até o próximo tick."""
        if self._cache is not None and not self._sujo:
            return self._cache

        if not self.bins:
            self._cache = Resumo()
            self._sujo = False
            return self._cache

        precos = sorted(self.bins)
        vol = {p: self.bins[p].vol_total for p in precos}
        total = sum(vol.values())
        if total <= 0:
            self._cache = Resumo()
            self._sujo = False
            return self._cache

        # --- POC: bin de maior volume. Empate -> o mais próximo do centro
        # da faixa (arbitrário, mas DETERMINÍSTICO: não depende da ordem de
        # inserção, que mudaria entre replay e ao vivo).
        maior = max(vol.values())
        candidatos = [p for p in precos if vol[p] == maior]
        meio = (precos[0] + precos[-1]) / 2.0
        poc = min(candidatos, key=lambda p: abs(p - meio))

        # --- Value Area: expande a partir do POC, 70% do volume.
        i_poc = precos.index(poc)
        lo = hi = i_poc
        acumulado = vol[poc]
        alvo = total * VAL_PCT
        while acumulado < alvo and (lo > 0 or hi < len(precos) - 1):
            acima = vol[precos[hi + 1]] if hi + 1 < len(precos) else -1.0
            abaixo = vol[precos[lo - 1]] if lo - 1 >= 0 else -1.0
            # Empate ou um lado esgotado: o de maior volume primeiro.
            if acima >= abaixo:
                hi += 1
                acumulado += acima if acima > 0 else 0.0
            else:
                lo -= 1
                acumulado += abaixo if abaixo > 0 else 0.0
        val = precos[lo]
        vah = precos[hi]

        # --- HVN / LVN pela média dos bins OCUPADOS (não do range).
        media = total / len(precos)
        hvn = [p for p in precos if vol[p] >= HVN_FATOR * media]
        lvn = [p for p in precos if vol[p] <= LVN_FATOR * media]

        self._cache = Resumo(poc=poc, vah=vah, val=val, hvn=hvn, lvn=lvn,
                             vol_total=total, delta=self.delta,
                             n_bins=len(precos))
        self._sujo = False
        return self._cache

    def zera(self) -> None:
        self.bins.clear()
        self.vol_total = 0.0
        self.delta = 0.0
        self._sujo = True
        self._cache = None


class SessionProfile(_Acumulador):
    """Perfil do pregão. Reinicia na virada de dia e guarda o de ontem.

    `perfil_d1` é o resumo da sessão ENCERRADA — a referência de D-1 que o
    operador usa sem look-ahead. `poc_d1_virgem` diz se o preço ainda não
    tocou aquele POC hoje, que é a informação de "referência intocada".
    """

    def __init__(self, bin_pontos: int = 5) -> None:
        super().__init__(bin_pontos)
        self.perfil_d1: Resumo | None = None
        self.poc_d1_virgem = False
        self._tocou_poc_d1 = False

    def zera_dia(self) -> Resumo | None:
        """Arquiva a sessão que encerrou e começa a nova.

        Devolve o resumo arquivado (o novo `perfil_d1`) para quem quiser
        gravar em log. Sessão vazia (sem tick) não vira D-1: virar
        `perfil_d1` para um resumo vazio apagaria a referência de ontem.
        """
        atual = self.resumo() if self.bins else None
        if atual is not None and not atual.vazio():
            self.perfil_d1 = atual
            self.poc_d1_virgem = False
            self._tocou_poc_d1 = False
        arquivado = self.perfil_d1
        self.zera()
        return arquivado

    def toca(self, preco: float, tolerancia: float = 5.0) -> bool:
        """Marca se o preço tocou o POC de D-1. Chamar a cada tick.

        `poc_d1_virgem` deixa de ser True na PRIMEIRA vez. Não volta: o que
        interessa é "a referência ainda está intocada hoje?", não "tocou
        agora".
        """
        if self.perfil_d1 is None or self.perfil_d1.poc is None:
            return False
        if self._tocou_poc_d1:
            return False
        if abs(preco - self.perfil_d1.poc) <= tolerancia:
            self._tocou_poc_d1 = True
            self.poc_d1_virgem = False
            return True
        return False

    def resumo(self) -> Resumo:  # type: ignore[override]
        r = super().resumo()
        if self.perfil_d1 is not None:
            # `poc_d1_virgem` só faz sentido quando existe D-1.
            pass
        return r


class RollingProfile(_Acumulador):
    """Perfil de janela móvel: subtrai o que sai em O(1) amortizado.

    Cada tick entra no acumulador E numa `deque` com o preço/lado/volume. A
    cada `soma()`, tira do acumulador tudo que ficou mais velho que
    `janela_s`. Assim não se recalcula a janela inteira a cada tick.
    """

    def __init__(self, janela_s: float = 1800.0, bin_pontos: int = 5) -> None:
        super().__init__(bin_pontos)
        self.janela_s = float(janela_s)
        self._fila: deque[tuple[float, float, float, int]] = deque()
        self._ultimo_ts = 0.0

    def soma_em(self, ts: float, preco: float, volume: float,
                lado: int = 0) -> None:
        """Acumula um negócio com timestamp e expira o que saiu da janela."""
        ts = float(ts)
        self._ultimo_ts = max(self._ultimo_ts, ts)
        self.soma(preco, volume, lado)
        self._fila.append((ts, preco, float(volume or 0.0), lado))
        self._expira()

    def _expira(self) -> None:
        corte = self._ultimo_ts - self.janela_s
        while self._fila and self._fila[0][0] < corte:
            _, preco, vol, lado = self._fila.popleft()
            self._subtrai(preco, vol, lado)

    def zera(self) -> None:
        super().zera()
        self._fila.clear()
        self._ultimo_ts = 0.0
