"""Harness v2: grava MAE/MFE + agressão na entrada + estado do A9 + caminho.

O QUE MUDA EM RELAÇÃO AO BASELINE
    Nada na decisão. Este arquivo NÃO altera `RunnerDeExecucao`,
    `EstrategiaA9` nem `TradeDeSimulacao`: ele SUBCLASSA o runner e observa os
    mesmos eventos que o runner já consome. `res.trades` sai idêntico ao de
    `mede_a9_relogio.py` — é isso que permite juntar a amostra à base
    existente sem dizer que "mudou o mercado".

    Segue o padrão já usado em `mede_a9_relogio.py` (subclasse em vez de
    editar o runner). O motivo continua o mesmo: um campo novo no dataclass
    do runner mudaria o harness que produziu o baseline.

COMO O CUSTO É CONTROLADO
    1. Por trade: O(1) de espaço. MAE/MFE são dois floats e dois índices; a
       fita alimenta apenas um agregado (contadores e somas).
    2. Por sessão: lista de dicts com uma entrada por trade. 51 trades = 51
       linhas. Não há acúmulo proporcional ao tempo de trade.
    3. CAMINHO é opt-in, amostrado por `passo_ms` e vive em estrutura
       PRÓPRIA (`runner.caminhos`), para quem não quer caminho simplesmente
       não pagar por ele. Ver o custo medido no docstring de `amostra.py`.

LIMITE HONESTO
    `_roda_sessao` é uma cópia do original com os pontos `[CAPTURA]`. Se
    `runner.py` mudar, este método tem de mudar junto; o teste
    `testes/test_experiencia_equivalencia.py` existe para flagrar a
    divergência (mesmos trades, ponto a ponto).
"""
from __future__ import annotations

import json
import sys

sys.path.insert(0, "/home/rui/Projetos/winbooklab/research")

from wbl_research.estrategias.a9 import EstrategiaA9
from wbl_research.experiencia.agressao import (JanelaDeAgressao,
                                               agressao_na_entrada)
from wbl_research.experiencia.amostra import CapturaDeTrade
from wbl_research.experiencia.estado_a9 import tirar_foto
from wbl_research.execucao.simulador import (LivroParaExecucao,
                                             custo_por_contrato, executa_mercado)
from wbl_research.mercado.banco import carrega_todas
from wbl_research.mercado.replay import (AberturaSessao, EventoBook,
                                         EventoTick, FechaSessao)
from wbl_research.runner import Intencao, PerfilDeExecucao, Posicao, RunnerDeExecucao


def _ms(ts) -> int:
    return int(ts.timestamp() * 1000)


class RunnerComExperiencia(RunnerDeExecucao):
    """Runner de sempre + captura da amostra. Só acrescenta observação."""

    def __init__(self, perfil, *, passo_ms: int = 0, **kw):
        super().__init__(perfil, **kw)
        self.passo_ms = int(passo_ms)
        self.estrategia = None
        self.fita = JanelaDeAgressao()
        self.amostras: list[dict] = []
        self.caminhos: list[dict] = []

    def roda(self, estrategia, sessoes):
        self.estrategia = estrategia
        return super().roda(estrategia, sessoes)

    # --------------------------------------------------------- captura
    def _foto_a9(self, ev):
        sessao = getattr(self.estrategia, "_sessao", None)
        if sessao is None:
            return None
        return tirar_foto(sessao, mid=ev.mid, spread=ev.spread)

    def _roda_sessao(self, estrategia, cursor, sid, res) -> None:
        self.estrategia = estrategia
        self.fita = JanelaDeAgressao()      # janela de fita não atravessa sessão

        posicao: Posicao | None = None
        captura: CapturaDeTrade | None = None
        foto: dict | None = None            # estado do A9 na abertura
        agr: dict | None = None             # agressão na abertura
        ordem = 0
        ultimo_livro: EventoBook | None = None
        ultimo_mid_chamado: float | None = None
        fluxo_no_intervalo = 0.0

        estrategia.ao_abrir(sid)
        while True:
            ev = cursor.proximo()
            if ev is None:
                break
            if isinstance(ev, AberturaSessao):
                continue
            if isinstance(ev, FechaSessao):
                if posicao is not None and ultimo_livro is not None:
                    # Fim de sessão com posição aberta: o MAE/MFE viu até o
                    # último snap, mas não há evento de saída. `truncado=True`
                    # avisa a simulação de que o extremo é PISO, não verdade.
                    self._consolida(
                        captura, sid, posicao,
                        pontos_liquidos=self._liquido(posicao, ultimo_livro),
                        estado=foto, agressao=agr, truncado=True)
                    self._fecha(estrategia, posicao, ultimo_livro, sid, res)
                break

            if isinstance(ev, EventoTick):
                fluxo_no_intervalo += ev.volume
                # [CAPTURA] fita INDEPENDENTE da estratégia: mudar a janela do
                # A9 não muda a captura, e vice-versa.
                self.fita.empurra(ev.ts.timestamp(), ev.lado, ev.volume)
                if captura is not None:
                    captura.observa_tick(ev.lado, ev.volume)
                intencao = estrategia.ao_tick(ev)
            else:
                ultimo_livro = ev
                if self.so_mid_distinto and ev.mid == ultimo_mid_chamado:
                    intencao = None
                else:
                    ultimo_mid_chamado = ev.mid
                    intencao = estrategia.ao_livro(ev)
                # [CAPTURA] todo snapshot alimenta a excursão da posição aberta.
                if captura is not None:
                    captura.observa(ev.mid, _ms(ev.ts))

            if (intencao is None and posicao is not None
                    and ultimo_livro is not None
                    and getattr(estrategia, "saida_por_inercia", None) is not None
                    and estrategia.saida_por_inercia(posicao.direcao)):
                intencao = Intencao(direcao=-posicao.direcao, qtd=posicao.qtd,
                                    motivo="inercia:saida")
                posicao.motivo_saida = "inercia:saida"

            if intencao is not None and ultimo_livro is not None:
                # [CAPTURA] foto tirada ANTES da ordem virar preço, só na
                # abertura: é o estado que decidiu a entrada.
                abrindo = posicao is None
                if abrindo and self.fita is not None:
                    foto = self._foto_a9(ultimo_livro)
                    agr = agressao_na_entrada(self.fita)

                ordem += 1
                res.ordens_enviadas += 1
                execucao = executa_mercado(
                    self.perfil,
                    LivroParaExecucao(ultimo_livro.ladder, ultimo_livro.bid,
                                      ultimo_livro.ask),
                    intencao.direcao, intencao.qtd,
                    volume_negociado=fluxo_no_intervalo)
                fluxo_no_intervalo = 0.0

                if execucao.qtd_executada == 0:
                    res.ordens_nao_executadas += 1
                    if abrindo:                 # foto era da tentativa
                        foto = agr = None
                    continue
                if not execucao.cheia:
                    res.ordens_parciais += 1

                if posicao is None:
                    posicao = Posicao(
                        direcao=intencao.direcao,
                        qtd=execucao.qtd_executada,
                        preco_entrada=execucao.preco_medio,
                        ts_entrada=ev.ts, sessao_id=sid, ordem=ordem,
                        risco_pts=self._risco_de(estrategia))
                    # [CAPTURA] amostra nasce no livro que a ordem viu — o
                    # mesmo mid que a simulação usou para o preço médio.
                    captura = CapturaDeTrade(
                        sessao_id=sid, ordem=ordem, direcao=intencao.direcao,
                        entrada=execucao.preco_medio,
                        mid_entrada=ultimo_livro.mid,
                        ts_entrada_ms=_ms(ev.ts), passo_ms=self.passo_ms)
                else:
                    posicao.motivo_saida = intencao.motivo or posicao.motivo_saida
                    liquido = self._liquido(posicao, ultimo_livro,
                                            preco_saida=execucao.preco_medio)
                    # [CAPTURA] consolida ANTES de fechar: o caminho termina
                    # no ponto de saída real, não no fim do dia.
                    self._consolida(captura, sid, posicao, liquido,
                                    preco_saida=execucao.preco_medio,
                                    estado=foto, agressao=agr)
                    self._fecha(estrategia, posicao, ultimo_livro, sid, res,
                                preco_saida=execucao.preco_medio, ts_saida=ev.ts)
                    posicao = None
                    captura = None
                    foto = agr = None

        estrategia.ao_fechar(sid)
        res.evento_ts_final = ultimo_livro.ts if ultimo_livro else None

    # ------------------------------------------------------------ apoio
    def _saida_simulada(self, pos: Posicao, livro: EventoBook) -> float:
        """O preço de saída que `RunnerDeExecucao._fecha` usaria no fim do dia.

        Cópia fiel do ramo `preco_saida is None` do original (mesma
        `volume_negociado`, mesmo fallback bid/ask). Duplicar é o risco
        assumido: o original não expõe a conta em função separada, e mexer
        nele mudaria o baseline. O teste de equivalência compara o resultado
        final trade a trade em vez de confiar no comentário.
        """
        saida = executa_mercado(
            self.perfil,
            LivroParaExecucao(livro.ladder, livro.bid, livro.ask),
            -pos.direcao, pos.qtd,
            volume_negociado=max(1.0, float(pos.qtd) * 10))
        if saida.qtd_executada == 0:
            return livro.bid if pos.direcao > 0 else livro.ask
        return saida.preco_medio

    def _liquido(self, pos: Posicao, livro: EventoBook,
                 preco_saida: float | None = None) -> float:
        """O mesmo líquido que `_fecha` vai registrar."""
        saida = self._saida_simulada(pos, livro) if preco_saida is None else preco_saida
        bruto = (saida - pos.preco_entrada) * pos.direcao * pos.qtd
        return bruto - custo_por_contrato(self.perfil) * pos.qtd

    def _consolida(self, captura, sid, pos, pontos_liquidos, *,
                   preco_saida=None, estado=None, agressao=None,
                   truncado=False) -> None:
        if captura is None:
            return
        a = captura.fecha(motivo=pos.motivo_saida or "a9:saida",
                          pontos_liquidos=pontos_liquidos,
                          preco_saida=preco_saida,
                          estado_a9=estado, agressao=agressao)
        a.truncado = truncado
        self.amostras.append(a.como_dict())
        if captura.caminho is not None:
            self.caminhos.append({"sessao_id": sid, "ordem": pos.ordem,
                                  **captura.caminho.como_dict()})


def main() -> None:
    saida = sys.argv[1] if len(sys.argv) > 1 else "/tmp/a9_experiencia.jsonl"
    capturar_caminho = "--caminho" in sys.argv
    passo = 500
    if "--passo-ms" in sys.argv:
        passo = int(sys.argv[sys.argv.index("--passo-ms") + 1])

    sessoes = carrega_todas()
    runner = RunnerComExperiencia(PerfilDeExecucao(),
                                  passo_ms=passo if capturar_caminho else 0)
    res = runner.roda(EstrategiaA9(), sessoes)

    total = sum(t.pontos_liquidos for t in res.trades)
    with open(saida, "w") as fh:
        for a in runner.amostras:
            fh.write(json.dumps(a, ensure_ascii=False) + "\n")
    if capturar_caminho:
        with open(saida + ".caminhos.jsonl", "w") as fh:
            for c in runner.caminhos:
                fh.write(json.dumps(c, ensure_ascii=False) + "\n")

    print(f"sessoes: {sorted(sessoes)}")
    print(f"trades: {len(res.trades)} | total {total:.1f} pts")
    print(f"amostras: {len(runner.amostras)} | caminhos: {len(runner.caminhos)}")
    print(f"escrito {saida}")


if __name__ == "__main__":
    main()
