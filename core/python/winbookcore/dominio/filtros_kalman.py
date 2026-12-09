"""Filtros de Kalman escalares 1D causais (09/12/2026).

O QUE ESTES FILTROS SUBSTITUEM

    A A9 compara a agressão de 30 s com um fator fixo (1,5x) e um limiar
    absoluto (`AGRESSAO_MIN = 50`). Dois problemas medidos:

    1. O limiar fixo não sabe se o horário tem liquidez. 50 negócios em 30 s
       às 10h e às 16h são fluxos completamente diferentes.
    2. A janela de 30 s carrega memória velha. Quando o preço repica em V,
       o saldo vendedor ainda está lá e a regra vende no pior instante
       (#30, #42 do bookmap de 08/12).

    Um filtro de estado com ganho que se ADAPTA à incerteza resolve os dois:
    ele aprende "quanto o preço deveria andar para este OFI" e acusa quando o
    preço anda muito menos (absorção) ou muito mais (aceleração), sem janela
    fixa.

POR QUE ESCALAR (1D) E NÃO UM KALMAN COMPLETO

    Custo: < 10 µs por evento. Um Kalman de matriz (4x4) num laço de ticks a
    ~780/s é desperdício — as quantidades são escalares por construção (um
    beta, um desvio de microprice). E a derivação escalar é auditável à mão,
    o que um filtro matricial não é.

OS DOIS FILTROS

    A) beta_t  — impacto dinâmico do OFI no preço
         ΔP_t = beta_t · OFI_t + e_t
         beta_t = beta_{t-1} + w_t          (random walk)
       O resíduo normalizado z_t mede absorção: se entra fluxo grande e o
       preço NÃO se move como o beta previa, z_t é muito negativo -> absorção.
       É a "exaustão adaptada à liquidez do horário" que a A9 não tinha.

    B) desvio do microprice
         d_t = P_micro,t - M_t
         d_t = d_{t-1} + w_t                (random walk)
       com variância de ruído R_t UP-DATED pela taxa de flickering. Book que
       cancela sem executar é ruído: aumenta R_t e o filtro passa a confiar
       menos na leitura instantânea.

CAUSALIDADE — O PONTO QUE DECIDE SE ISSO VALE

    Em ambos, o estado em `t` usa SÓ a observação em `t` e o estado em `t-1`.
    Nenhum passo olha `t+1`. O ganho de Kalman usa as variâncias correntes,
    que são estimadas por exponencial causal (alpha fixo por evento), não por
    média de janela que exigiria o futuro.

REFERÊNCIA
    Kalman, R.E. (1960), "A New Approach to Linear Filtering and Prediction
    Problems". Para o modelo escalar com random walk de estado:
        previsão:  x^- = x_prev
        P^-       = P_prev + Q
        ganho:     K  = P^- / (P^- + R)
        correção:  x  = x^- + K * (z - x^-)
        P         = (1 - K) * P^-
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class KalmanBeta:
    """Kalman escalar do impacto do OFI no preço.

    Modelo
        ΔP_t   = beta_t * ofi_t + e_t,   e_t ~ N(0, R)   (observação)
        beta_t = beta_{t-1} + w_t,       w_t ~ N(0, Q)   (estado, random walk)

    `ofi_t` é um REGRESSOR conhecido (não estado). O filtro estima o
    coeficiente — então é um Kalman de regressão dinâmica, não de nível.

    POR QUE `Q` (variância de processo) E NÃO UM DECAIMENTO FIXO
        `Q` controla quanta adaptação o beta permite. Q alto = segue o
        mercado rápido e é ruidoso; Q baixo = estável e lento. Fica em
        parâmetro, não hardcoded.

    Resíduo normalizado (innovation)
        z = (ΔP - beta_prev * ofi) / sqrt(S),  S = P^- + R
        z é ADIMENSIONAL. Por isso serve para comparar absorção às 10h e às
        16h: é o desvio medido em unidades do seu próprio erro esperado.
        |z| > 2 => o preço andou de forma que o modelo não esperava.
        z < 0 com ofi > 0: fluxo comprador forte, preço não subiu ->
        ABSORÇÃO no lado comprador (paredes passivas defendendo a oferta).

    Unidade: pontos, se `delta_preco` e `ofi` estiverem em pontos. Não se
    normaliza aqui — o beta resultante carrega a unidade do input.
    """

    beta: float = 0.0
    P: float = 1.0            # variância do estado
    Q: float = 1e-5           # variância de processo (adaptação permitida)
    R: float = 1.0            # variância de observação
    n: int = 0

    def passo(self, delta_preco: float, ofi: float) -> dict:
        """Um update causal. Devolve estado, ganho e resíduo normalizado."""
        # ── previsão (random walk: a média é o valor anterior)
        beta_prev = self.beta
        P_prev = self.P + self.Q

        # ── inovação: erro da previsão dada a observação desta barra
        previsto = beta_prev * ofi
        inov = delta_preco - previsto
        S = P_prev * (ofi * ofi) + self.R      # variância da inovação
        S = max(S, 1e-12)                       # ofi == 0 -> S = R, não zero

        # ── ganho e correção
        K = P_prev * ofi / S
        self.beta = beta_prev + K * inov
        self.P = max((1.0 - K * ofi) * P_prev, 1e-12)
        self.n += 1

        return {
            "beta": self.beta,
            "z": inov / (S ** 0.5),      # resíduo NORMALIZADO
            "inovacao": inov,
            "ganho": K,
            "n": self.n,
        }


@dataclass
class KalmanDesvioMicroprice:
    """Kalman escalar do desvio `microprice - mid`.

    Modelo
        d_t = d_{t-1} + w_t,   w ~ N(0, Q)      (a pressão do book persiste)
        y_t = d_t + v_t,       v ~ N(0, R_t)    (leitura instantânea, ruidosa)

    POR QUE `R_t` VARIA (o ponto do filtro)
        Um book que troca de preço e cancela sem executar (flickering) gera
        leituras de microprice que NÃO representam pressão real. Nesses
        momentos `R_t` sobe e o ganho K cai: o filtro acredita menos no que
        vê agora e mantém a estimativa anterior.

        Isso é o que uma janela fixa não faz: com janela de 1 s, um segundo
        de flickering envenena a média; aqui ele só REBAIXA a confiança.

    `R_base` é a variância com book calmo; `R_t = R_base * (1 + k*flick)`.
    """

    desvio: float = 0.0
    P: float = 1.0
    Q: float = 1e-4
    R_base: float = 1.0
    k_flick: float = 4.0
    n: int = 0

    def passo(self, desvio_obs: float, flickering: float = 0.0) -> dict:
        """Um update causal. `flickering` em [0, >1]: taxa de cancelamento.

        `flickering = 0` -> book calmo; `1` -> o dobro da confiança perdida.
        """
        R = self.R_base * (1.0 + self.k_flick * max(flickering, 0.0))

        # previsão
        x_prev = self.desvio
        P_prev = self.P + self.Q

        # correção
        S = P_prev + R
        K = P_prev / S
        self.desvio = x_prev + K * (desvio_obs - x_prev)
        self.P = max((1.0 - K) * P_prev, 1e-12)
        self.n += 1

        return {
            "desvio": self.desvio,
            "ganho": K,
            "R": R,
            "n": self.n,
        }

    def zera(self) -> None:
        """Novo dia: o estado não atravessa a sessão."""
        self.desvio = 0.0
        self.P = 1.0
        self.n = 0


@dataclass
class KalmanNivel:
    """Kalman escalar de NÍVEL: suaviza um preço sem atraso de janela.

    Usado no microprice (camada 2): a direção causal sai da EMA do microprice
    filtrado, e o filtro tem ganho que decai conforme a confiança cresce —
    em regime estável ele fica suave; num salto, o resíduo grande aumenta K
    e ele acompanha rápido. Uma média móvel de N passos não faz isso.
    """

    x: float | None = None
    P: float = 1.0
    Q: float = 1e-3
    R: float = 1.0

    def passo(self, obs: float) -> dict:
        if self.x is None:
            self.x = obs
            return {"x": self.x, "ganho": 1.0, "z": 0.0}
        P_prev = self.P + self.Q
        S = P_prev + self.R
        K = P_prev / S
        inov = obs - self.x
        self.x = self.x + K * inov
        self.P = max((1.0 - K) * P_prev, 1e-12)
        return {"x": self.x, "ganho": K, "z": inov / (S ** 0.5)}
