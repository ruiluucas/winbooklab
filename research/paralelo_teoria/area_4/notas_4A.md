# Area 4A — Entropia de permutação, TE/HVG-TE e viés de DFA/Hurst

Script: `a4a_entropia_hvg_te.py` (rodar com `env -u PYTHONPATH .venv/bin/python`
a partir da raiz).  Saídas: `resultados_4A.json` e
`research/paralelo_teoria/manifest_4A.jsonl` (32 linhas: 5 canais × 3
estatísticas + 8 pares × 2 direções/estatísticas + 1 resumo).

## Dados e desenho

- Cache `cache_202612/` (5 dias: 08/09/10/11/14 dez/2026), janela comum
  `09:52:38 → 14:41:57` (`SOD_LO=35558.1`, `SOD_HI=52917.9`), seed=42.
- **Barras de volume 500** sobre ticks da janela: 15 133 / 12 910 / 10 917 /
  7 258 / 6 946 barras válidas por dia (gaps>3 s invalidam a barra; livro =
  último snapshot ≤ ts de fechamento, sem lookahead).
- Canais internos do livro: `ofi_l1` (ΔQb0−ΔQa0), `ofi_25` (ΔQb1..4−ΔQa1..4),
  `ag_buy`, `ag_sell` (agressão por lado no volume da barra) e `dmid`
  (Δmid entre snapshots consecutivos).
- **m de PE**: maior `m ∈ {3,4,5}` com `N ≥ 2·10·m!` → m=5 (N≥2400) em todos
  os dias (`N_efetivo` = nº de barras ≈ 7–15 mil >> 10·5! = 1200).
- **Surrogates**: IAFT (amplitude FFT + distribuição marginal, 20 iterações
  de rank-mapping) e circular shift.  N por estatística em
  `N_IAFT_PE/N_CIRC_PE` etc. no topo do script.
- **Inferência**: por dia (5 dias impressos separados no `by_day` do
  manifest; `clusters_G=5`).  Nenhum veredito usa t-stat i.i.d. intra-dia.

## Resultados (5 dias separados)

### (1a) Permutation Entropy / GWPE — sinal forte e consistente
PE normalizada dos 5 canais fica **abaixo** do surrogate IAFT em 5/5 dias
(z de −14 a −1 375; `p_iaft` saturando em 1/(64+1)=0,0154 nos 5 dias).
Interpretação: os canais têm estrutura temporal (baixa entropia relativa ao
i.i.d.), não são ruído de permutação.  `p_circ` é inútil para PE (PE é
invariante a deslocamento circular por construção — usa-se só o IAFT como
nula válida).

### (1b) Sample Entropy (m=2, r=0.2·sd, subsample passo 4)
SampEn observado **não** se separa do circular-shift (p=0,14–1,0 nos 5
dias; n_circ pequeno por custo O(n²) com kernel numba).  `INCONCLUSIVO_G5`
— sem evidência de excesso ou déficit de complexidade.

### (1c) Transfer Entropy e HVG-TE direcionais
Nula válida = circular shift do **fonte** (preserva a marginal; a
simbolização por rank usa jitter para não colapsar os zeros — sem o jitter
o shift inventava TE espúrio, ver comentário em `_quant_symbols`).

Pares com `p_circ < 0,05` em ≥4/5 dias (`GO_CANDIDATO`, z_circ mediano 9–42):
`ofi_l1→ofi_25`, `ofi_l1→dmid`, `ag_buy→ag_sell`, `ofi_25→dmid`,
`ag_buy→dmid`, `ag_sell→dmid`.
`ofi_l1→ag_buy` e `ofi_l1→ag_sell` não passam (`p≈0,22`; apenas 1 dia < 0,05).
HVG-TE confirma a mesma direção (`p_hvg` ≤ 0,01) para 6/8 pares.

**Caveat científico**: o TE mede dependência temporal além da marginal
*condicionada ao próprio passado do alvo*; a nula circular-shift é válida
mas conservadora, e o nível absoluto de TE é pequeno (~0,003 nats).  Não é
"edge" de trading — é dependência estatística descritiva; nada aqui entra
sozinho em previsão de preço (custo PASSIVO=2,56 / ATIVO=7,56 pts e a
lista morta de features continuam valendo).

### (2) Viés de DFA/Hurst em janelas curtas
Calibração em fGn (incrementos de fBm) e ruído branco, 120/300/600 barras,
120 réplicas por feed (tabelas em `calib_dfa` do json):

| W  | wn p50 | fGn H=0,2 p50 | H=0,5 p50 | H=0,8 p50 |
|----|--------|---------------|-----------|-----------|
| 120| 0,483  | 0,253         | 0,487     | 0,823     |
| 300| 0,507  | 0,228         | 0,510     | 0,799     |
| 600| 0,505  | 0,233         | 0,513     | 0,813     |

No WIN (mediana das janelas, W=600): `ofi_l1` 0,60–0,67 → H ≈ 0,5–0,8;
`ofi_25` 0,62–0,78; `ag_buy`/`ag_sell` 0,83–0,92 → **H ≈ 0,8**;
`dmid` 0,72–0,92.  Ou seja, **agressão e dmid mostram persistência
forte (H≈0,8) que excede o ruído branco**, enquanto OFI fica moderado
(H≈0,6–0,7).

Teste decisivo contra o próprio surrogate: o DFA observado é
**indistinguível do IAFT do mesmo canal** (p_iaft 0,03–1,0, sem padrão nos
5 dias) → a aparente memória de longo alcance é reproduzida pelo espectro
de amplitude do próprio canal; `INCONCLUSIVO_G5` para "regime LRD genuíno
além do espectro".  A classificação ("ACIMA_P95" no json, 58/75 células) é
só contra o feed de ruído branco e deve ser lida como "DFA alto", não como
regime validado.

## Veredito

- **PE/GWPE**: `GO_CANDIDATO` (estrutura temporal presente em 5/5 dias,
  nula IAFT).
- **SampEn**: `INCONCLUSIVO_G5`.
- **TE/HVG-TE**: `GO_CANDIDATO` para 6/8 pares (nula circular-shift, 5
  dias), 2/8 inconclusivos.
- **DFA/Hurst**: `INCONCLUSIVO_G5` (vs IAFT); DFA alto vs ruído branco
  apenas descritivo; sem regime LRD demonstrado além do espectro.
- Nenhum destes testes é avaliado como edge executável (custo e lista
  morta do BENCHMARK_COMUM.md); são estatísticas descritivas de estrutura.
