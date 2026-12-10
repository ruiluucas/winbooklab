from __future__ import annotations

from ..dominio_compat import SessaoA9, a9 as a9_core, exigir_core, parametros
from ..desvio_incremental import DesvioIncremental
from ..zigzag_incremental import ZigzagIncremental
from ..zonas_incremental import ZonasIncrementais
from ..runner import Intencao

class EstrategiaA9:

    nome = "a9"

    def __init__(self, simbolo: str = "WINZ26", rapido: bool = True):
        exigir_core()
        self.simbolo = simbolo
        self.rapido = rapido
        self._mid_pendente: float | None = None
        self.stop_em_pontos: float | None = None
        self._t_dado: float = 0.0
        self._zig = ZigzagIncremental() if rapido else None
        self._zon = ZonasIncrementais() if rapido else None
        self._sd = DesvioIncremental() if rapido else None
        self._sessao = self._nova_sessao()

    def _relogio_do_dado(self) -> float:
        return self._t_dado

    def _nova_sessao(self):
        s = SessaoA9(self.simbolo, modo="paper", latencia_execucao_ms=100,
                     relogio=self._relogio_do_dado)
        s.ligar("paper")
        if self.rapido:
            s._recalcula = self._recalcula_incremental
        return s

    def ao_abrir(self, sessao_id: str) -> None:
        self._mid_pendente = None
        self.stop_em_pontos = None
        if self._zig is not None:
            self._zig.reinicia()
            self._zon.reinicia()
            self._sd.reinicia()
        self._sessao = self._nova_sessao()

    def ao_fechar(self, sessao_id: str) -> None:
        self._sessao.parar()

    def ao_livro(self, ev):
        self._t_dado = ev.ts.timestamp()
        from winbookcore.dominio.lado import Lado
        from winbookcore.dominio.mercado import Snapshot

        snap = Snapshot(
            ts=ev.ts, t_recv_ns=int(ev.ts.timestamp() * 1e9),
            bid=float(ev.bid), ask=float(ev.ask),
            ladder=tuple((Lado(int(l)), int(p), int(v)) for l, p, v in ev.ladder))
        self._sessao.empurra_snapshot(snap, ts=ev.ts.timestamp())
        evento = self._sessao.passo()
        self.stop_em_pontos = self._sessao.stop
        return self._traduz(evento)

    def _recalcula_incremental(self) -> None:
        s = self._sessao
        janela = s.mids_dia
        s.zonas = self._zon.amostra(janela)
        s.pernadas = self._zig.amostra(janela)
        if len(s.pernadas) >= parametros.PERNADAS_MIN:
            s.alvo = a9_core.pct(s.pernadas, parametros.ALVO_PCT)
            s.stop = a9_core.pct(s.pernadas, parametros.STOP_PCT)
        else:
            s.alvo = s.stop = None
        s.sigma = self._sd.amostra(janela)

    def ao_tick(self, ev):
        self._t_dado = ev.ts.timestamp()
        self._sessao.empurra_tick(ev.ts.timestamp(), ev.lado)
        return None

    def _traduz(self, evento) -> Intencao | None:
        if not evento:
            return None
        etapa = evento.get("evento")
        if etapa == "entrada":
            d = int(evento.get("direcao") or 0)
            return Intencao(direcao=d, qtd=1, motivo="a9:entrada") if d else None
        if etapa == "saida":
            d = int(evento.get("direcao") or 0)
            motivo = str(evento.get("motivo") or "")
            return Intencao(direcao=-d, qtd=1,
                            motivo=f"a9:saida:{motivo}" if motivo else "a9:saida") if d else None
        return None

def _desvio(mids) -> float | None:
    n = len(mids)
    if n < 2:
        return None
    s = 0.0
    for m in mids:
        s += m
    media = s / n
    acc = 0.0
    for m in mids:
        d = m - media
        acc += d * d
    return (acc / n) ** 0.5

__all__ = ["EstrategiaA9"]
