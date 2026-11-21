"""Amostra por trade: MAE/MFE, tempos até cada extremo, caminho opcional.

POR QUE MAE/MFE E NÃO "o caminho inteiro"
    Alvo, stop e trailing dependem só de duas coisas do passado do trade: o
    quão longe ele foi CONTRA (MAE) e o quão longe foi A FAVOR (MFE), e em
    que ORDEM esses dois extremos ocorreram. Isso é 9 números por trade. O
    caminho completo é ~680 números por trade (medido) para responder quase
    a mesma pergunta — e responde uma que o MAE/MFE não responde: parciais
    e múltiplas pernadas de saída. Por isso o caminho é OPCIONAL e limitado.

O QUE MAE/MFE NÃO RESPONDE (dizer em voz alta)
    1. Se o preço tocou alvo ANTES do stop ou depois -> `mfe_antes_da_mae`.
       Se o MAE veio primeiro, o trade teria morrido no stop novo e o MFE é
       ficção para essa regra. Quem simula alvo/stop TEM de checar a bandeira.
    2. O toque no nível não garante execução (fila, latência). MAE/MFE dizem
       "o preço passou por lá", não "você teria sido preenchido".
    3. MAE/MFE de MID superestimam o favorável e subestimam o adverso: a saída
       real paga o outro lado do spread. `mae_pts`/`mfe_pts` são de mid;
       a simulação desconta custo como sempre (`custo_por_contrato`).

DE QUE PREÇO?
    Do MID do book. É o único preço que existe em todo snapshot e é o que o
    A9 enxerga. Usar `last` da fita misturaria negócio isolado com livro.

ORDEM DOS EVENTOS
    O cursor entrega tick antes de book no mesmo instante (ver `replay.py`).
    A captura respeita a ordem em que `observa()` é chamado — não reordena.
    Assim `mfe_antes_da_mae` reflete a sequência que o operador teria vivido.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class ResumoTick:
    """Fita agregada de uma faixa de tempo. Sempre barato (1 linha)."""

    n: int = 0
    compra: int = 0          # negócios a favor da direção da entrada
    venda: int = 0           # negócios contra
    indefinido: int = 0      # lado 0: dentro do spread, não conta
    volume: float = 0.0

    def soma(self, lado: int, volume: float) -> None:
        self.n += 1
        if lado > 0:
            self.compra += 1
        elif lado < 0:
            self.venda += 1
        else:
            self.indefinido += 1
        self.volume += float(volume or 0.0)

    @property
    def razao(self) -> float | None:
        """Compra / (compra+venda). None quando não houve negócio definido.

        None e não 0.0: "metade" e "ninguém negociou" são estados diferentes,
        e tratá-los igual fabrica conclusão a partir de silêncio.
        """
        tot = self.compra + self.venda
        return (self.compra / tot) if tot else None


@dataclass(slots=True)
class CaminhoDoTrade:
    """Série de mids entre a entrada e a saída. OPCIONAL, amostrada.

    Gravada só quando o experimento pede (`capturar_caminho=True`). `passo_ms`
    > 0 guarda no máximo um ponto a cada `passo_ms`: 348 trades por dia com
    caminho cru seriam ~237 mil pontos; a 500 ms, cai para ~ordem de milhares
    e ainda preserva a forma do trade (mediana de 42 s = ~84 pontos).

    A série é guardada em PONTOS a partir do mid de entrada, não em preço
    absoluto: torna o arquivo comparável entre dias e 40% menor.
    """

    passo_ms: int
    ts: list[int] = field(default_factory=list)        # ms desde a entrada
    pontos: list[float] = field(default_factory=list)  # mid - mid_entrada

    def regista(self, ms_desde_entrada: int, deslocamento: float) -> None:
        """Amostra por intervalo, com um ponto "pendente" por intervalo.

        O primeiro ponto (a entrada) é escrito na abertura, fora da regra —
        ele é o marco zero e não pode ser sobrescrito. Depois disso, o ponto
        pendente guarda o valor MAIS RECENTE dentro do intervalo e é
        substituído até o próximo ponto virar pendente. Assim o caminho nunca
        fica com um degrau antigo: o último valor amostrado é sempre o último
        mid visto, que é o que casa com a saída realizada.
        """
        t = int(ms_desde_entrada)
        v = round(float(deslocamento), 1)
        if not self.ts:                 # marco zero: nunca sobrescreve
            self.ts.append(t)
            self.pontos.append(v)
            return
        if (t - self.ts[-1]) >= self.passo_ms:
            self.ts.append(t)           # novo intervalo: fecha o anterior
            self.pontos.append(v)
        else:
            self.pontos[-1] = v         # ainda no mesmo intervalo: atualiza

    def como_dict(self) -> dict:
        return {"passo_ms": self.passo_ms, "ts": self.ts, "pts": self.pontos}


@dataclass(slots=True)
class AmostraDeTrade:
    """O que faltava por trade. Uma linha, ~9 números, sem o caminho.

    O caminho (quando pedido) vive em arquivo próprio por sessão — ele é o
    único campo que cresce com o tempo e não pode inflar a base principal.
    """

    sessao_id: str
    ordem_na_sessao: int
    direcao: int
    entrada: float

    # --- excursão, em pontos, sempre POSITIVOS ---
    mae_pts: float = 0.0
    mfe_pts: float = 0.0

    # --- quando cada extremo aconteceu (ms desde a entrada) ---
    ms_ate_mae: int | None = None
    ms_ate_mfe: int | None = None

    # A saída realizada, em pontos de MID, antes de custo.
    pts_final_mid: float = 0.0
    # A saída real do harness, em pontos líquidos (já com custo e fila).
    pontos_liquidos: float = 0.0
    motivo: str = ""

    # --- o que o MAE/MFE sozinho não diz ---
    mfe_antes_da_mae: bool | None = None
    # Quantos sinos/snapshots a posição durou. É a "amostra" do resumo.
    n_snapshots: int = 0
    # True se o caminho foi gravado; False se só o resumo.
    tem_caminho: bool = False

    # Preenchidos por `agressao.py` e `estado_a9.py` (ver módulos).
    agressao: dict | None = None
    estado_a9: dict | None = None

    # Ninguém olhou a posição depois do último snapshot? Improvável, mas se
    # acontecer o MAE/MFE é um PISO, não a verdade. A simulação tem de saber.
    truncado: bool = False

    def como_dict(self) -> dict:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}  # type: ignore[attr-defined]


class CapturaDeTrade:
    """Acumula excursão de UMA posição aberta. O(n) em tempo, O(1) em espaço.

    Uso (dentro do laço do runner, ver `runner.py::_roda_sessao`):

        cap = CapturaDeTrade(...)   # ao abrir posição
        cap.observa(ev, mid, dir=...)  # a cada evento com mid, entrada inclusive
        amostra = cap.fecha(motivo=...)  # ao fechar; devolve AmostraDeTrade

    NÃO é reutilizável entre trades: um trade novo é um `CapturaDeTrade` novo.
    Guardar o objeto entre trades é como se esquecer de zerar um contador.
    """

    __slots__ = ("_dir", "_mid_entrada", "_ts_entrada_ms", "_mae", "_mfe",
                 "_ms_mae", "_ms_mfe", "_i_mae", "_i_mfe", "_i", "_mid",
                 "_caminho", "_fita", "_sessao_id", "_ordem", "_entrada",
                 "_truncado")

    def __init__(self, *, sessao_id: str, ordem: int, direcao: int,
                 entrada: float, mid_entrada: float, ts_entrada_ms: int,
                 passo_ms: int = 0):
        self._sessao_id = sessao_id
        self._ordem = ordem
        self._dir = direcao
        self._entrada = entrada
        self._mid_entrada = mid_entrada
        self._ts_entrada_ms = ts_entrada_ms

        self._mae = 0.0
        self._mfe = 0.0
        self._ms_mae = None
        self._ms_mfe = None
        self._i_mae = -1       # ordem em que cada extremo foi tocado
        self._i_mfe = -1
        self._i = 0

        self._mid = mid_entrada
        self._caminho = CaminhoDoTrade(passo_ms=passo_ms) if passo_ms else None
        self._fita = ResumoTick()
        self._truncado = False

        # O ponto de entrada participa: excursão zero, índice 0.
        self._anota(0, mid_entrada)

    # ------------------------------------------------------------ leitura
    def observa(self, mid: float, ts_ms: int) -> None:
        """Um snapshot de book com mid. Chamar para TODO evento de book.

        Não recebe o evento cru de propósito: quem já tem o mid (o runner)
        não deve reabrir o ladder só para reler bid/ask.
        """
        self._anota(ts_ms, mid)
        self._i += 1

    def observa_tick(self, lado: int, volume: float) -> None:
        """Um negócio da fita DENTRO da posição. Alimenta só o resumo leve."""
        self._fita.soma(lado, volume)

    def _anota(self, ts_ms: int, mid: float) -> None:
        self._mid = float(mid)
        d = (self._mid - self._mid_entrada) * self._dir
        ms = max(0, int(ts_ms - self._ts_entrada_ms))
        if d < -self._mae:
            self._mae = -d
            self._ms_mae = ms
            self._i_mae = self._i
        if d > self._mfe:
            self._mfe = d
            self._ms_mfe = ms
            self._i_mfe = self._i
        if self._caminho is not None:
            self._caminho.regista(ms, d)

    # ------------------------------------------------------------ fecho
    def fecha(self, *, motivo: str, pontos_liquidos: float,
              preco_saida: float | None = None,
              estado_a9: dict | None = None,
              agressao: dict | None = None) -> AmostraDeTrade:
        """Fecha a amostra. Não decide nada; só consolida.

        `mfe_antes_da_mae`:
            True  -> o favorável veio primeiro; o MAE é posterior (o trade
                     sobreviveu ao próprio extremo adverso).
            False -> o adverso veio primeiro; para uma regra de stop apertada
                     o MFE é FICÇÃO (a posição já teria morrido).
            None  -> um dos extremos nunca foi tocado (é 0): não há ordem.

        O DESEMPATE VAI PARA O PIOR (True) — e isso é o oposto de ser
        otimista. Como o cursor entrega ~100 ms de granularidade, o snapshot
        que tocou o favorável é compatível com o adverso ter acontecido no
        intervalo entre ele e o anterior; dentro desse intervalo não há como
        provar a ordem, e a leitura pessimista é "o adverso pôde vir antes".
        Sem esse desempate, um trade que bateu DURO nos dois lados — o caso
        que mata alvo apertado — seria classificado como favorável.
        """
        antes = None
        if self._mfe > 0 and self._mae > 0:
            antes = self._i_mfe <= self._i_mae

        pts_final = (self._mid - self._mid_entrada) * self._dir
        if preco_saida is not None:
            pts_final = (preco_saida - self._mid_entrada) * self._dir

        return AmostraDeTrade(
            sessao_id=self._sessao_id, ordem_na_sessao=self._ordem,
            direcao=self._dir, entrada=self._mid_entrada,
            mae_pts=round(self._mae, 1), mfe_pts=round(self._mfe, 1),
            ms_ate_mae=self._ms_mae, ms_ate_mfe=self._ms_mfe,
            pts_final_mid=round(pts_final, 1),
            pontos_liquidos=round(pontos_liquidos, 1), motivo=motivo,
            mfe_antes_da_mae=antes, n_snapshots=self._i + 1,
            tem_caminho=self._caminho is not None,
            agressao=agressao, estado_a9=estado_a9,
            truncado=self._truncado,
        )

    @property
    def caminho(self) -> CaminhoDoTrade | None:
        return self._caminho

    @property
    def fita(self) -> ResumoTick:
        return self._fita


__all__ = ["ResumoTick", "CaminhoDoTrade", "AmostraDeTrade", "CapturaDeTrade"]
