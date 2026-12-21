# Relatório 1A — Propagador de inovação de sinal + FLAM (WIN, 5 dias)

**Agente:** 1A · **Área:** area_1
**Script:** `research/paralelo_teoria/area_1/a1a_propagador_flam.py`
**Saída bruta:** `research/paralelo_teoria/area_1/resultado_1A.json`
**Manifest:** `research/paralelo_teoria/manifest_1A.jsonl` (8 linhas, 1 por config/variante)

## Regras aplicadas

- Janela comum **09:52:38 → 14:41:57** (`SOD_LO=35558.1`, `SOD_HI=52917.9`).
- Barras de **1 s**; qualquer barra com gap `> 3,0 s` (e a barra seguinte, que
  cruzaria a lacuna) é **invalidada**.
- 5 dias separados: `20261208, 20261209, 20261210, 20261211, 20261214`.
- Custos congelados de `research/sanitizacao.py`: **2,56 pts passivo**,
  **7,56 pts ativo**.
- **Placebo:** circular shift de **30 min** do fluxo (1800 barras).
- Inferência **por dia** (`clusters_G = 5`, t de Student com 4 gl; t_crit 5% =
  2,776), nunca t i.i.d. intra-dia.
- Semente `seed=42`. Nenhum dado inventado.

## Modelo (Hasbrouck 1991 / Beveridge-Nelson)

`y_t = [r_t, x_t]'`, `r_t = Δmid` (pts), `x_t` = fluxo agressivo líquido
(`Σ lado_valido·vol` por barra de 1 s).

VAR(L=10) `y_t = Σ A_l y_{t-l} + u_t`, `u_t = P e_t`, `P = chol(Sigma_u)`
(Cholesky inferior). `Psi(1) = (I − ΣA_l)^{-1}`; `G(1) = Psi(1)·P`.

Decomposição: `r_t = G(1)(ε_t − ε̂_t) + η_t`
- `ε_t` = informação privada (choque de fluxo `e2`, propagado);
- `ε̂_t` = parte de `ε_t` previsível do passado público (`C(l)`);
- `η_t` = ruído de pricing independente (componente transitória);
- `G(1)` = ganho de longo prazo do preço ao sinal (`g1 = [G(1)]_{0,1}`,
  `g2 = [G(1)]_{0,2}`).

Definições usadas:
- **BR\*** = `σ_s² / σ_w²`, ambas variâncias de longo prazo por
  Bartlett/Newey-West (`M = 2L`), **corrigidas pela autocorrelação serial real**
  (não i.i.d.). Reporta-se também `BR*_z = BR*·var(r)/var(flow)` (adimensional —
  "largura efetiva" em unidades de variância padrão; = correlação de longo
  prazo ao quadrado entre fluxo e preço).
- **FLAM** = `g2² / (g1² + g2²)` — share da informação privada na variância
  permanente do preço eficiente (Hasbrouck information share do choque de fluxo).
- **Decaimento de G(l) vs C(l):** teste do nulo martingala. Se `ε` tem
  autocorrelação `C(1)`, o preço eficiente é martingala e a resposta ao choque
  "cancela" exatamente `C(1)`: previsto `IRF(1) = g2·(1 − C(1))`.
  `ratio = IRF(1) / previsto`; `ratio ≈ 1` = decaimento é **só** cancelamento
  de autocorrelação (sem sobra explorável); `ratio > 1` = excesso acima do nulo.
- **Edge:** sinal `sign(x_t)`, retorno `r_{t+1}+…+r_{t+h}` (mid-to-mid),
  horizonte `h ∈ {1,2,5,30,120}` s; líquido = bruto − custo.
- **Anos** `T = (z/IR)²` para `t=2,0` e `t=3,0`: `IR_ano = (μ_net/σ)·√(n_obs·252/5)`.

## Tabela dos 5 dias

| Dia | n barras | BR\* | BR\*_z | FLAM | FLAM rev | g1 | g2 | IRF(1) pts | C(1) | ratio decaimento | excesso pts | corr(r,x) | FLAM placebo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261208 | 7918 | 10244 | 2.166 | 0.0129 | 0.578 | 15.91 | 1.82 | 2.11 | 0.260 | 1.57 | +0.76 | 0.654 | 0.0000 |
| 20261209 | 9437 | 17006 | 2.235 | 0.0051 | 0.472 | 10.58 | 0.76 | 1.42 | 0.233 | 2.46 | +0.85 | 0.615 | 0.0005 |
| 20261210 | 4636 | 9726  | 1.870 | 0.0192 | 0.434 | 14.04 | 1.96 | 1.82 | −0.003 | 0.92 | −0.15 | 0.500 | 0.0007 |
| 20261211 | 4361 | 15077 | 2.069 | 0.0159 | 0.542 | 11.49 | 1.46 | 1.44 | 0.181 | 1.20 | +0.24 | 0.628 | 0.0002 |
| 20261214 | 4718 | 18993 | 2.033 | 0.0243 | 0.584 | 11.08 | 1.75 | 1.43 | 0.234 | 1.07 | +0.10 | 0.631 | 0.0007 |

Médias (cluster/dia, G=5):
- **FLAM = 0.0155**, t = 4.81 (mas FLAM é share de variância, **não é edge**).
- **BR\* = 14209**, **BR\*_z = 2.074**.
- **FLAM placebo = 0.0004** (≈0; o sinal de fluxo é real, não artefato).
- **FLAM reverso (Cholesky fluxo→retorno) = 0.522** (t=17,5): o FLAM é
  **muito sensível à ordem de identificação** — intervalo [0,01, 0,58].
  Em nenhuma ordem o FLAM representa edge: é só share de variância, e a
  variância permanente do preço não é capturável a custo 2,56/7,56.

## Edge líquido por horizonte (sinal = sign(fluxo), entrada no mid)

| h (s) | bruto (pts) | sinal do bruto t | líquido passivo (2,56) | t passivo | líquido ativo (7,56) | t ativo | placebo (líquido) |
|---|---|---|---|---|---|---|---|
| 1 | 0.964 | 6.35 | **−1.596** | −10.51 | −6.596 | −43.4 | −2.564 |
| 2 | 0.902 | 5.38 | **−1.658** | −9.89  | −6.658 | −39.7 | −2.650 |
| 5 | 1.104 | —    | **−1.456** | −5.12  | −6.456 | —     | −2.518 |
| 30 | 1.135 | —   | **−1.425** | −2.19  | −6.425 | —     | −3.375 |
| 120 | 1.363 | 1.43 | **−1.197** | −1.26 | −6.197 | −6.52 | −3.500 |

O fluxo contemporâneo tem correlação forte com o retorno no mesmo segundo
(corr ≈ 0,50–0,65), mas o **retorno previsível depois do sinal é ≤ 1,4 pts**
(bem abaixo do custo passivo de 2,56 e do ativo de 7,56). O placebo (shift 30 min)
é mais negativo que o sinal real em todos os horizontes, ou seja, o sinal real
tem alguma informação — mas ela não paga nem o custo passivo.

## Anos T = (2/IR)² e (3/IR)²

**Não definidos (null).** O IR líquido é **negativo em todos os horizontes**
(μ_net < 0 em passivo e ativo; t ≤ −1,26). Com IR ≤ 0, `T = (z/IR)²` não existe
— não há edge para levar a t=2,0 ou t=3,0. Para dimensionar a magnitude:
o IR anual seria negativo; o teste nunca atinge significância positiva.
Se o custo passivo fosse zero (bruto), o IR anual do horizonte 1 s seria
≈ (0,964/13,0)·√(31065·252/5) ≈ 92,8 → T_t2 ≈ 0,00046 ano — porém **o custo
passivo de 2,56 pts já come 2,65× o bruto**, de modo que a conclusão econômica
é NO_GO.

## Veredito

```
[PASS] 1A-FLAM-BR  — decomposição: FLAM 1,55% (share de variância, NÃO edge)
[PASS] 1A-FLAM-REV — FLAM reverso 52,2% (ordem Cholesky fluxo→retorno)
[PASS] 1A-EDGE-1S  — líquido passivo −1,60 pts/trade, t=−10,51 → NO_GO
[PASS] 1A-EDGE-2S  — líquido passivo −1,66 pts, t=−9,89 → NO_GO
[PASS] 1A-EDGE-5S  — líquido passivo −1,46 pts, t=−5,12 → NO_GO
[PASS] 1A-EDGE-30S — líquido passivo −1,43 pts, t=−2,19 → NO_GO
[PASS] 1A-EDGE-120S— líquido passivo −1,20 pts, t=−1,26 → NO_GO
[PASS] 1A-DECAY    — ratio 1,44 (≈ só cancelamento de C(l)); excesso ≤0,85 pts
                     ≪ custo 2,56 → não explorável (INCONCLUSIVO_G5 na tabela)
```

**NO_GO.** O decaimento de G(l) é essencialmente o cancelamento da
autocorrelação serial de ε_t (`C(1)` 0,18–0,26; IRF(1) ≈ g2·(1−C(1)); o
excesso acima do nulo, 0,10–0,85 pts, está muito abaixo do custo passivo de
2,56 pts). A informação privada explica só ~1,55% da variância permanente do
preço (FLAM), e nenhum horizonte de 1 s a 120 s produz retorno líquido
positivo. Placebo circa 0 em FLAM confirma que o sinal de fluxo é real, mas
não explorável após custo.

## Limites / não feito

- Decomposição usa **perfil VAR(10) em barras de 1 s** (agregação intra-barra
  não observada). O identificador é Cholesky inferior (ordem retorno→fluxo);
  inverter a ordem é a única variante de identificação testada (§ abaixo).
- Não se testou dado L3/MBO (não há no cache) — `BLOQUEADO_DADO` para
  identificação fina de informação privada por ordem.
- `t` intra-dia não é usado; todos os `t` são de cluster por dia (G=5).

## Registro no manifest (8 linhas)

`1A-FLAM-BR` (NO_GO) · `1A-FLAM-REV` (NO_GO) · `1A-EDGE-1S` · `1A-EDGE-2S` ·
`1A-EDGE-5S` · `1A-EDGE-30S` · `1A-EDGE-120S` (todos NO_GO) · `1A-DECAY`
(INCONCLUSIVO_G5).
Campos completos em `research/paralelo_teoria/manifest_1A.jsonl`.
