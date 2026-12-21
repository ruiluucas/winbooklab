# Relatorio 7B — RED TEAM transversal (area_7)

**Data:** 2026-12-21 · **Agente:** 7B · **Escrita:** `area_7/` + `manifest_7B.jsonl` + `a7b_red_team.json`.

## Escopo

- Scripts auditados: **13** em areas 1..6.
- Faltantes: **nenhum**.
- 5 verificacoes: A1 mutacao do futuro; A2 nula sintetica; A3 contabilidade; A4 gaps/horario; A5 efeito cascata (posicao unica).

## Sumario executivo

| area | script | A1 | A3 | A4 | A5 | veredito |
|---|---|---|---|---|---|---|
| area_1 | `a1a_propagador_flam.py` | PASS | 0/1 ok | ok | ok | OK |
| area_1 | `a1b_arbitragem_audit.py` | PASS | 0/1 ok | ok | ok | OK |
| area_2 | `a2a_kramers_moyal_ou.py` | PASS | 0/0 ok | ok | ok | OK |
| area_2 | `a2b_entropia_propagador_critico.py` | PASS | 0/0 ok | ok | ok | OK |
| area_3 | `a3a_signatures_levy.py` | PASS | 0/0 ok | ok | ok | OK |
| area_3 | `a3b_koopman_modwt_lacunas.py` | PASS | 0/0 ok | ok | ok | OK |
| area_4 | `a4a_entropia_hvg_te.py` | PASS | 0/0 ok | ok | ok | OK |
| area_4 | `a4b_tda_rmt_spd_lacunas.py` | PASS | 0/0 ok | ok | ok | OK |
| area_5 | `a5a_hawkes_identificabilidade.py` | PASS | 0/0 ok | ok | ok | OK |
| area_5 | `a5b_rfsv_invariancia_caudas.py` | PASS | 0/0 ok | ok | ok | OK |
| area_5 | `hawkes_core.py` | N/A (lib) | N/A | N/A (lib) | N/A (lib) | INCONCLUSIVO_G5 |
| area_6 | `a6a_regimes_aci.py` | PASS | 0/0 ok | ok | ok | OK |
| area_6 | `a6b_microprice_glft_fifo.py` | PASS | 0/1 ok | ok | ok | OK |

## A1 — mutacao do futuro (anti-look-ahead)

Perturbacao em `t > t0` (aleatoria, seed 42) e comparacao em `t <= t0`: PASS = bit-a-bit identico; VIOLACAO_DE_ESCALA = mesmo rank, normalizacao vaza a distribuicao futura; FALHA = valor muda.

- `area_1/a1a_propagador_flam.py`: **PASS** (canais=2, bits_fail=[], scale_fail=[])
- `area_1/a1b_arbitragem_audit.py`: **PASS** (canais=2, bits_fail=[], scale_fail=[])
- `area_2/a2a_kramers_moyal_ou.py`: **PASS** (canais=4, bits_fail=[], scale_fail=[])
- `area_2/a2b_entropia_propagador_critico.py`: **PASS** (canais=2, bits_fail=[], scale_fail=[])
- `area_3/a3a_signatures_levy.py`: **PASS** (canais=1, bits_fail=[], scale_fail=[])
- `area_3/a3b_koopman_modwt_lacunas.py`: **PASS** (canais=1, bits_fail=[], scale_fail=[])
- `area_4/a4a_entropia_hvg_te.py`: **PASS** (canais=4, bits_fail=[], scale_fail=[])
- `area_4/a4b_tda_rmt_spd_lacunas.py`: **PASS** (canais=2, bits_fail=[], scale_fail=[])
- `area_5/a5a_hawkes_identificabilidade.py`: **PASS** (canais=1, bits_fail=[], scale_fail=[])
- `area_5/a5b_rfsv_invariancia_caudas.py`: **PASS** (canais=6, bits_fail=[], scale_fail=[])
- `area_6/a6a_regimes_aci.py`: **PASS** (canais=2, bits_fail=[], scale_fail=[])
- `area_6/a6b_microprice_glft_fifo.py`: **PASS** (canais=4, bits_fail=[], scale_fail=[])

## A2 — nula sintetica (passeio aleatorio + AR(1) gaussiano)

40 replicas por nulo (n=1500, seed 42); taxa esperada ~alpha=0.05 (coerente se <= 0.20).

- `direcao_retorno_rw`: rej=39/520 (taxa=0.07) coerente=True
- `direcao_retorno_ar1_08`: rej=26/520 (taxa=0.05) coerente=True
- `ar1_phi_rw`: rej=52/520 (taxa=0.10) coerente=True
- `ar1_phi_ar1_08`: rej=520/520 (taxa=1.00) coerente=True

## A3 — contabilidade

### `area_1/a1a_propagador_flam.py`
- L29 **dupla_contagem_spread** [OK_SUSPEITO]: `(iii) edge liquido por horizonte (custo 2.56 passivo / 7.56 ativo) e`

### `area_1/a1b_arbitragem_audit.py`
- L0 **volume_neutro** [OK]: `flags&96==96 neutro: nao abate Q_frente, volume mantido`

### `area_2/a2a_kramers_moyal_ou.py`
- nenhum achado automatico.

### `area_2/a2b_entropia_propagador_critico.py`
- nenhum achado automatico.

### `area_3/a3a_signatures_levy.py`
- nenhum achado automatico.

### `area_3/a3b_koopman_modwt_lacunas.py`
- nenhum achado automatico.

### `area_4/a4a_entropia_hvg_te.py`
- nenhum achado automatico.

### `area_4/a4b_tda_rmt_spd_lacunas.py`
- nenhum achado automatico.

### `area_5/a5a_hawkes_identificabilidade.py`
- nenhum achado automatico.

### `area_5/a5b_rfsv_invariancia_caudas.py`
- nenhum achado automatico.

### `area_5/hawkes_core.py`
- nenhum achado automatico.

### `area_6/a6a_regimes_aci.py`
- nenhum achado automatico.

### `area_6/a6b_microprice_glft_fifo.py`
- L0 **volume_neutro** [OK]: `flags&96==96 neutro: nao abate Q_frente, volume mantido`

## A4 — gaps e horario

- `area_1/a1a_propagador_flam.py`: gap_s_ok=True estratificado=True (janela=True, faixas=False) recompute=False tick_gap_bug=False
- `area_1/a1b_arbitragem_audit.py`: gap_s_ok=True estratificado=True (janela=True, faixas=True) recompute=False tick_gap_bug=False
- `area_2/a2a_kramers_moyal_ou.py`: gap_s_ok=True estratificado=True (janela=True, faixas=False) recompute=False tick_gap_bug=False
- `area_2/a2b_entropia_propagador_critico.py`: gap_s_ok=True estratificado=True (janela=True, faixas=True) recompute=True tick_gap_bug=False [L120]
- `area_3/a3a_signatures_levy.py`: gap_s_ok=True estratificado=True (janela=True, faixas=True) recompute=True tick_gap_bug=False [L319]
- `area_3/a3b_koopman_modwt_lacunas.py`: gap_s_ok=True estratificado=True (janela=True, faixas=False) recompute=False tick_gap_bug=False
- `area_4/a4a_entropia_hvg_te.py`: gap_s_ok=True estratificado=True (janela=True, faixas=False) recompute=True tick_gap_bug=False [L592]
- `area_4/a4b_tda_rmt_spd_lacunas.py`: gap_s_ok=True estratificado=True (janela=True, faixas=False) recompute=True tick_gap_bug=False [L466]
- `area_5/a5a_hawkes_identificabilidade.py`: gap_s_ok=True estratificado=True (janela=True, faixas=False) recompute=True tick_gap_bug=False [L71]
- `area_5/a5b_rfsv_invariancia_caudas.py`: gap_s_ok=True estratificado=True (janela=True, faixas=False) recompute=True tick_gap_bug=False [L784]
- `area_5/hawkes_core.py`: N/A (biblioteca pura, sem leitura de cache)
- `area_6/a6a_regimes_aci.py`: gap_s_ok=True estratificado=True (janela=True, faixas=True) recompute=True tick_gap_bug=False [L166]
- `area_6/a6b_microprice_glft_fifo.py`: gap_s_ok=True estratificado=True (janela=True, faixas=True) recompute=True tick_gap_bug=False [L139]

## A5 — efeito cascata sob posicao unica

- `area_1/a1a_propagador_flam.py`: re_sim=False soma_barrados=False flag=False
- `area_1/a1b_arbitragem_audit.py`: re_sim=False soma_barrados=False flag=False
- `area_2/a2a_kramers_moyal_ou.py`: re_sim=False soma_barrados=False flag=False
- `area_2/a2b_entropia_propagador_critico.py`: re_sim=False soma_barrados=False flag=False
- `area_3/a3a_signatures_levy.py`: re_sim=False soma_barrados=False flag=False
- `area_3/a3b_koopman_modwt_lacunas.py`: re_sim=False soma_barrados=False flag=False
- `area_4/a4a_entropia_hvg_te.py`: re_sim=False soma_barrados=False flag=False
- `area_4/a4b_tda_rmt_spd_lacunas.py`: re_sim=False soma_barrados=False flag=False
- `area_5/a5a_hawkes_identificabilidade.py`: re_sim=False soma_barrados=False flag=False
- `area_5/a5b_rfsv_invariancia_caudas.py`: re_sim=False soma_barrados=False flag=False
- `area_5/hawkes_core.py`: re_sim=False soma_barrados=False flag=False
- `area_6/a6a_regimes_aci.py`: re_sim=False soma_barrados=False flag=False
- `area_6/a6b_microprice_glft_fifo.py`: re_sim=False soma_barrados=False flag=False

Simulacao de controle (phi=0.5, n=4000): soma_barrados=19.02 vs re_sim_posicao_unica=-1.45 (sem_filtro=6.36); discrepancia=26.83. A soma dos barrados nao e' a avaliacao correta — o script que so' tem a soma e' flagrado.

## Faltantes

- nenhuma area faltante.

## Limitacoes

- A1 cobre features adaptadas por script (nao a totalidade).
- A2 testa replicas numericas dos testes de retorno/AR1, nao o script completo.
- A3/A4/A5 combinam busca estatica (regex) e runtime; falsos positivos/negativos de regex sao possiveis.
