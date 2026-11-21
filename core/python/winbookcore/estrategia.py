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

import math
import time
from collections import deque

# --- parametros: FONTE ÚNICA em `dominio/parametros.py` ------------------
# Antes estes números eram REDECLARADOS aqui, em paralelo a
# `dominio/parametros.py` e a `aplicacao/sessao.py`. Três cópias dos mesmos
# valores: mudar o alvo em um lugar não mudava nos outros, e a estratégia
# "medida" deixava de ser a estratégia que rodava.
# Agora só há um lugar — e ele avisa, no próprio docstring, que estes números
# NÃO são configuráveis por ambiente.
from .dominio.parametros import (  # noqa: F401  (reexport p/ compat)
    AGRESSAO_MIN,
    ALVO_PCT,
    CAMPO,
    CONFIRMACAO_REAL,
    CUSTO,
    FATOR_AGRESSAO,
    FILTRO_ZIG,
    JANELA_AGRESSAO,
    JAN_DIA,
    JAN_DIA_MAX,
    JAN_MEMORIA,
    PERNADAS_MIN,
    STOP_PCT,
    TICK,
)


# --- regras puras: FONTE ÚNICA no domínio -------------------------------
# Antes deste bloco existia aqui uma SEGUNDA CÓPIA de pct/zigzag/zonas_de/
# decisao_entrada/amplitude_percentual. As cópias divergiram: esta usava
# `tend = 0` / `tend >= 0` (o defeito portado do estrategia.js, 245 pernadas)
# e `dominio/a9.py` usa `tend = 1` / `tend > 0` (corrigido, 339 pernadas no
# mesmo fixture). Como `test_paridade_js.py` importava DAQUI, a suíte de
# paridade validava o código legado enquanto `SessaoA9` rodava o domínio —
# uma correção no domínio passava sem teste.
#
# DECISÃO ARQUITETURAL (21/11/2026): `dominio/a9.py` é a fonte de verdade
# oficial, inclusive por ser a versão corrigida. Este módulo só REEXPORTA,
# para não quebrar `from winbookcore.estrategia import zigzag`.
#
# O que NÃO foi movido: `MotorA9` continua aqui (ver abaixo).
from .dominio.a9 import (  # noqa: F401  (reexport — API pública preservada)
    amplitude_percentual,
    arredonda_tick,
    decisao_entrada,
    pct,
    zigzag,
    zonas_de,
)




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
