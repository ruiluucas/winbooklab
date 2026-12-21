# Area 2 — lacunas teoricas e achados do agente 2B

Escopo: `a2b_entropia_propagador_critico.py` (ver `manifest_2B.jsonl`, 78 linhas).
Dados: cache `cache_202612/` (5 dias, WINZ26), janela comum `09:52:38→14:41:57`,
barras de **30 s**, gaps > 3 s invalidam a barra, seed=42, G=5.
Nao ha trade: `cost_pts = 0`; nada aqui e' "edge".

## 1. O que foi medido (resultados, todos `INCONCLUSIVO_G5`)

### 1.1 Irreversibilidade / producao de entropia

- **D_KL(P_fwd‖P_rev) do log(RV) (8 bins quantilicos, lag 1), por dia**:

| dia | 30s n | dkl obs | perm iid | surrogate AR(1) |
|-----|------:|--------:|---------:|----------------:|
| 08/12 | 567 | 0.0484 | 0.0776 | 0.0045 |
| 09/12 | 518 | 0.0524 | 0.0947 | 0.0014 |
| 10/12 | 439 | 0.0900 | 0.0752 | 0.0024 |
| 11/12 | 188 | 0.1472 | 0.1441 | 0.0106 |
| 14/12 | 353 | 0.1217 | 0.0855 | 0.0096 |

  Leitura: `dkl_obs` fica na mesma ordem da permutacao i.i.d. (nulo de
  acoplamento) — em 3 de 5 dias obs < perm; em todos os 5 o D_KL do
  surrogate AR(1) (que preserva so a autoestrutura linear) e' menor
  (0.0014-0.0106). Ou seja **nao ha evidencia de irreversibilidade de
  ordem>=3 discriminavel nesse n e nessa escala**; o D_KL observado se
  confunde com ruido de amostragem/nao-gaussianidade da marginal.
- **HVG in-out sobre |eps| (grau 1..5)**: `KL_fluxo` observado 0.0128–0.0670,
  e **sistematicamente menor que a permutacao i.i.d.** (0.07–0.23) nos 5
  dias — a estrutura temporal do sinal de agressao nao gera assimetria de
  grau a frente/atras; o nulo i.i.d. gera mais (artefato de amostragem).
  `H_out≈1.28–1.30` (entropia de grau, estavel).
- **Ordem 4 (Ramsey-Rothman)**: `IR4 = sum_a (B(a)-B(-a))` em log(RV) e'
  1.7–9.2 (escala de `x^2*x`; 11/12 sem `IR4` — n=188 barras), com `C(a)` linear ~96–104
  constante em a=1..8. Nao ha sinal separavel do ruido de estimacao com
  n~200–580.
- **AR(1) de log(RV) (validacao obrigatoria)**: `phi ≈ 0.998–0.999`,
  `R^2 = 0.18–0.38` (t=286–430), exceto 11/12 (-0.094), ou seja **previsibilidade linear forte**
  — enquanto o D_KL do surrogate AR(1) e' ~0.002–0.005. **Reversibilidade
  (D_KL≈0) NAO descarta previsibilidade linear**: sao objetos diferentes
  (HVG/ordem-4 veem ordem>=3; AR(1) ve ordem 2). Excecao: 11/12 tem
  `R^2=-0.094` (n=188, janela 09:47–18:24, poucos dados na janela comum).
- **Placebo circular shift 30 min**: `dkl(roll 60 barras) ≈ dkl(obs)`
  (e.g. 0.0484 vs 0.0482); o roll preserva a distribuicao conjunta
  (x_t,x_{t+1}) — o teste de shift e' degenerado por construcao, por isso
  o placebo principal adotado e' a **permutacao i.i.d.** (secao acima).
- **Por faixa horaria comum**: 09:30–10:30 tem n<40 barras em 10/12
  (buraco de 3060 s em 09:56–10:30; 10/12 termina 14:41) e em 11/12
  (comeca 09:47); 12:00–14:40 tem n<40 em 11/12 (dia acaba 14:41).
  Onde ha barras: dkl 0.11–0.28, mesmo padrao (no nivel do nulo).

**BUG DE DADO AUDITADO (`BUG_AUDITADO`):** `is_gap_after` nos *ticks* veio
todo False em `cache_202612/ticks_*.parquet` (o exportador grava
`np.zeros(...)`; so o *book* tem `is_gap_after`=True, 6 em 08/12). O
script recomputa o gap de `> GAP_S` direto de `diff(ts_ns)`
(47/108/38/9/22 gaps > 3 s nos 5 dias) e invalida a barra que o cruza.
Os numeros acima ja usam o gap recomputado.

### 1.2 Desvio critico local do propagador (`beta - beta_c`)

- **Definicoes**: `C(l)=E[eps_{t+l} eps_t] ~ l^{-gamma}` (slope log-log em
  lags 1..160 ticks, `gamma<0` => C decai ~l^{-0.5..-0.8}),
  `R(l)=E[(P_{t+l}-P_t) eps_t] ~ l^{beta}` em lags de ticks
  `{20,40,80,160}`. `beta_c=(1-gamma)/2`; `dev=beta-beta_c`.
- **Resultado (5 dias, separados)**:

| dia | beta | beta_c | dev | H_var (stride 50) | H_q |
|-----|-----:|-------:|----:|------------------:|----:|
| 08/12 | 0.062 | 0.867 | -0.805 | 0.482 | 0.601 |
| 09/12 | 0.105 | 0.835 | -0.729 | 0.451 | 0.472 |
| 10/12 | 0.107 | 0.902 | -0.796 | 0.481 | 0.576 |
| 11/12 | 0.010 | 0.834 | -0.825 | 0.483 | 0.576 |
| 14/12 | -0.008 | 0.789 | -0.796 | 0.478 | 0.472 |

  **dev < 0 nos 5 dias e em todas as 3 faixas horarias** (faixa a faixa,
  dev -0.67 a -0.91) — leitura: `beta << beta_c` => **superdifusao**
  esperada pela condicao critica. MAS:
  - `beta` empirico ~0.06–0.11 (quase plano) porque `R(l)` e' dominado
    pela **reversao imediata do banho bid-ask** (R≈-1 pt em todo l):
    o impacto contemporaneo a um tick e' +1.46 pt (`corr(dl,lado)=+0.38`),
    mas em l>=10 o que sobra e' `-1.0` pt constante, e nao um impacto
    propagador `~l^{0.5}`. Logo, `dev<0` **nao** e' evidencia de
    superdifusao fisica — e' artefato de estimar beta em `R(l)` mascarado
    por microestrutura (bounce).
  - `H_var ≈ 0.45–0.49` (stride 50 ticks; estavel em 20..200) =>
    **subdifusao fraca** (H<0.5), com a direcao OPOSTA ao sinal de
    `dev<0`. Consistente: o `beta_c` de C(l) (que decai duro por causa do
    agrupamento de `lado`, runs mean 3.79) e' que infla `beta_c`; o
    `beta` real fica baixo.
  - `H_var` em **stride 1** e' 0.22–0.30 (contaminado pelo bounce,
    sempre abaixo do stride 50) — reportado a parte.
  - **TIM1 vs HDIM** (`R(-l)` proxy): `ratio = sd(Rrev)/sd(Rdir)` =
    2.47, 2.39, 2.44, 2.01, 1.70 — **> 1 nos 5 dias** => o propagador
    reverso (HDIM-proxy) e' MAIS instavel (2x o sd entre janelas de
    10 min) que o direto R(l) (TIM1), i.e. **TIM1 e' a direcao mais
    estavel**. R_rev medio ~+4 a +7.6 pt (positivo, vs R_dir ~-1), o que
    confirma: R_rev e' o "impacto removido" (o preco ja subiu antes do
    sinal), nao impacto de sinal; a assimetria e' real mas nao e' a de
    um propagador causal — e' a assinatura de agressao seguindo o preco
    (sem informacao), o oposto de "long memory de fluxo".
  - Limite declarado: HDIM nao e' observavel em L2 (precisa da matriz
    Z completa de Bouchaud / prop. de Hodograph); o proxy e' R(-l) sobre
    a mesma serie de ticks. **Nao e' uma medida de HDIM real**.
  - AR(1) de log(RV) como nulo linear: phi 0.998 / R^2 0.19–0.34 (ver
    1.1). O desvio de beta se afasta do null assim que R(l) cresce — mas
    como R(l) e' ruido de bounce, o teste nao identifica desvio.

## 2. Lacunas teoricas (o que NAO e' calibrado / nao e' testavel com L2)

Preenche a lista pedida no escopo; cada item = lacuna explicita, com o
que seria necessario e o que foi possivel apenas sinteticamente.

### 2.1 Kramers escape em LOB
A fisica de barreira de precos (escape de Kramers: `tau ~ exp(ΔU/σ^2)`)
nao tem calibracao neste dataset:
- O book L2 disponivel so tem 10 niveis por lado (`Q_b0..Q_b9`,
  `Q_a0..Q_a9`; verificado: Q_a5..Q_a9 existem no cache), nao ha
  profundidade agregada alem disso nem parametro de potencial `U(x)`
  estimavel sem supor um modelo de restauracao (OU de preco).
- Nao ha dados de **correlacao entre ordens** (arrival rate como funcao
  do desequilibrio) nem de **decomposicao de metaordens**; sem isso,
  `ΔU` e'o `sigma^2` sao identificaveis so' de forma degenerada.
- Status: `LACUNA_TEORICA`. Teste sintetico viavel: simular um OU
  digito com barreira e verificar que `tau_escape` estimado por MLE
  reproduz `exp(ΔU/σ^2/2)` (nao cobre a LOB real).

### 2.2 Violacao da FDT (flutuacao-dissipacao)
Testar FDT exige a **funcao de resposta** `χ(t)` a um pulso externo
(forcamento de preco) e a **funcao de autocorrelacao de equilibrio**
`C(t)` (fluctuacao), com `χ(t) = -(1/kT) dC/dt`.
- O L2 do WIN nao contem um experimento de "forcing" nem cobertura de
  calibracao; medidas de resposta a fluxo (propagador) e autocorrelacao
  sao ambas endogenas, e a violacao de FDT nao e' testavel sem separar
  `χ` de `C` — ha' violacao aparente por construcao (o R(l) da secao
  1.2 e' a resposta a `eps_t`, nao um pulso).
- Status: `LACUNA_TEORICA`; teste sintetico viavel: gerar Lengevin
  ativo (FDT exata) e processo ativo com memoria (viola FDT), mostrar
  que o estimador distingue; nao trasladar ao WIN.

### 2.3 SOC (self-organized criticality) em LOB
SOC em LOB (fractal/ avalanches de volume, expoente de tamanho de
evento, Omori-like) exige estatistica de **avalanches** (cascatas de
ordens) e um livro com profundidade suficiente para definir "evento".
- No cache L2 so ha 10 niveis e `Q_b0..Q_b9`, `Q_a0..Q_a9`; sem L3/MBO
  nao se reconstroem cascatas de cancelamento/adicao (o sinal de
  `Q_a5..Q_a9` nao existe).
- Status: `LACUNA_TEORICA`/`BLOQUEADO_DADO` (L3/MBO). Teste sintetico
  viavel: gerar processo de branching critical (expoente de avalanche
  =3/2) e verificar estimador de `p_tail`.

### 2.4 PDE de liquidez latente (Donier et al., 2015)
A PDE de liquidez latente `∂_t ρ = D ∂_x^2 ρ - ν ∂_x ρ + ...` (difusao
da liquidez latente com reacao de mercado) nao e' estimavel:
- Requer `ρ(x,t)` = liquidez latente (densidade de ordens limitadas
  coladas), que e' uma variavel latente — inferivel so' sob o proprio
  PDE (circularidade) e precisa de **profundidade completa** do book
  (nao so 10 niveis) e de **tempo de vida de ordens** (cancelamento).
- O cache nao tem cancelamentos unitarios nem L3; so tem `Q_k` por
  nivel. `D` (difusividade da liquidez) e `ν` (reacao) nao sao
  identificaveis.
- Status: `LACUNA_TEORICA`. Teste sintetico viavel: discretizar a PDE
  para perfis `ρ0` e verificar conservacao/estabilidade do esquema
  (sem calibracao contra dados).

### 2.5 Transformada de Laplace da densidade de FPT do OU
O OU `dX = -θ X dt + σ dB` tem densidade de primeiro passo (FPT) em
`X=x0` ate barreira `a`, e a transformada de Laplace
`E[e^{-s τ}] = M(a/2; s/θ; x0^2...)` (parabolic cylinder / confluente
hipergeometrica) — **nao foi calibrada** contra o WIN:
- A calibracao exige estimar `θ` (reversao) e `σ` de um OU ao preco, o
  que este cache nao permite de forma robusta (preco tick-a-tick tem
  bounce e H_var≈0.47, nao e' OU de equilibrio); e exige definir
  barreira (`a`) e o estado inicial `x0`, que nao sao observaveis na
  LOB.
- Status: `LACUNA_TEORICA`; teste sintetico viavel: validar a formula
  de Laplace do OU (hipergeometrica confluente) por inversao numerica
  contra simulacao (nosso script nao faz: fica como verificacao
  algebrica de nota, sem dados).

## 3. Achados de microestrutura (supporting, nao edge)

- `lado` do cache tem autocorrelacao ~0.5 em l=1 (runs de mesmo sinal
  media 3.79, p99=40) — agressao agrupada (metaordens/ype).
- `corr(dl_t, lado_t) = +0.38` no tick (impacto contemporaneo), mas
  `dl_{t+1}` reverte ~-1.15 pt (autocorr de `dl` = -0.47) => banho
  bid-ask de 1 tick (5.0 pts, `spread` mediano 5.0).
- Por isso `R(l)=E[dl·eps]` em l>=10 e' ~-1 pt em todo l (retorno do
  banho), nao impacto elegante `~l^{0.5}`; qualquer propagador que use
  `eps_t` para impacto no WIN precisa remover primeiro o banho
  (e.g. comparator com mid do book), o que nao foi feito aqui.
- Spread mediano = 5.0 pts; custo passivo 2.56 / ativo 7.56 (congelados
  em `sanitizacao.py`).

## 4. Referencias de metodo
- Ramsey-Rothman (2011), "Comment on statistical tests of mathematical
  models" / acessibilidade de produção de entropia (aplicado por
  CA-ES-4).
- Bury, Wang, O'Neill, Steele (2020) - irreversibility via HVG in-out
  (Kullback-Leibler de grau de entrada/saida).
- Lillo-Farmer / Bouchaud "Propagator" condition `beta=(1-gamma)/2`
  (relação de difusao normal, critério de super/subdifusão).
- Donier, Bonart, Mastromatteo, Bouchaud (2015), "A fully consistent,
  minimal model of market impact" (PDE de liquidez latente).
- Kramers (1940) escape rate; Kubo FDT; SOC (Bak-Tang-Wiesenfeld).
