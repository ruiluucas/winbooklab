"""Mede o A9 pelo HARNESS e captura a HORA de cada entrada/saida.

POR QUE UM SUBCLASS (e nao editar o runner)
    `TradeDeSimulacao` guarda preco, direcao e motivo — mas NAO guarda o
    timestamp. Sem ele nao da para marcar o trade no eixo do tempo do bookmap,
    que e o que o operador pediu para ver.
    Adicionar o campo ao dataclass do runner mudaria o harness que produziu o
    baseline e invalidaria a comparacao. Entao a captura vive aqui: envolvo
    `ao_livro`/`ao_tick` (que devolvem a `Intencao`) e anoto o `ts` do evento
    que gerou cada uma. A ordem das intencoes casa com a ordem dos trades em
    `res.trades`, porque o runner fecha a posicao antes de abrir a proxima.

METODO (identico ao baseline)
    PerfilDeExecucao() com latencia_ms=50, custo_lado_pts=0.15,
    slippage_pts=0.5 — o mesmo do `a9-baseline-20261118-201918.json`.
"""
import json
import sys
from dataclasses import asdict

sys.path.insert(0, "/home/rui/Projetos/winbooklab/research")

from wbl_research.estrategias.a9 import EstrategiaA9
from wbl_research.mercado.banco import carrega_todas
from wbl_research.runner import PerfilDeExecucao, RunnerDeExecucao


class A9ComRelogio(EstrategiaA9):
    """A9 original + registro do instante de cada intencao.

    Nao decide nada: so anota. Toda a regra continua em `EstrategiaA9`.
    """

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.marcas = []   # (ts_iso, tem_intencao, preco_ref)

    def _anota(self, ev, intencao):
        if intencao is not None:
            ts = getattr(ev, "ts", None)
            self.marcas.append((str(ts) if ts else None, str(getattr(intencao, "tipo", ""))))
        return intencao

    def ao_livro(self, ev):
        return self._anota(ev, super().ao_livro(ev))

    def ao_tick(self, ev):
        return self._anota(ev, super().ao_tick(ev))


def main() -> None:
    saida = sys.argv[1] if len(sys.argv) > 1 else "/tmp/a9_harness.json"

    sessoes = carrega_todas()
    perfil = PerfilDeExecucao()
    runner = RunnerDeExecucao(perfil, latencia_livro_idx=1, so_mid_distinto=True)

    est = A9ComRelogio()
    res = runner.roda(est, sessoes)

    trades = [asdict(t) for t in res.trades]
    total = sum(t["pontos_liquidos"] for t in trades)

    print(f"sessoes: {sorted(sessoes)}", flush=True)
    print(f"trades: {len(trades)} | total {total:.1f} pts", flush=True)
    print(f"marcas: {len(est.marcas)}", flush=True)

    json.dump(
        {"trades": trades, "total_pts": round(total, 1), "marcas": est.marcas},
        open(saida, "w"),
    )
    print(f"escrito {saida}", flush=True)


if __name__ == "__main__":
    main()
