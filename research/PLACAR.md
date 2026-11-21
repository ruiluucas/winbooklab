# PLACAR — hipóteses testadas neste projeto

**Atualizado:** 20/11/2026 · Resultados negativos ficam registrados. Nada é
apagado.

---

## Refutadas com dado

| hipótese | resultado | amostra |
|---|---|---|
| Reversão de delta (M1) | **significativamente NEGATIVO** — fluxo prevê continuação | Holm passa |
| Absorção em POC/HVN (M2) | **pior que placebo** (−4,38 dif) | n=23 |
| Continuação de fluxo (M3) | IC cruza zero, instável entre dias | — |
| Reposição de book / iceberg (M4) | sinal **inverte** entre dias; placebo supera | 3.620 eventos |
| Delta prevê reversão (Etapa 4) | efeito é **bid-ask bounce**; ~0 na execução real | — |
| Exaustão por eficiência de fluxo | sem evidência operacional | — |
| Rompimento de HVN/LVN, rejeição de POC | sem evidência | — |
| Volume Profile acrescenta informação | não demonstrado | — |
| BB re-entry, RSI, volume como filtro | sem edge | — |
| Gap de abertura | refutado | — |
| LSTM | refutado | — |
| Arquitetura 2 modelos (gate + direção) | gate AUC 0,626 = moeda; direção 0,508 | — |
| Opção como veículo | spread 35,2% | — |
| Straddle vendido do dólar | lucro só por sobreposição; t = −0,32 limpo | — |
| Dispersão do Focus | corr +0,07 | — |
| Zigzag tend=0 vs tend=1 | 245 vs 339 pernadas, 26 pts de diferença | — |

---

## Testadas na sessão de 20/11 — todas refutadas ou inconclusivas

| etapa | hipótese | resultado |
|---|---|---|
| **A9 (zigzag + zonas)** | estratégia base | **REPROVADA** — compra na posição média de **86%** do range dos 60 s (mediana 97%); −703 pts em 50 trades |
| **7** | stop por velocidade de invalidação | −703 → −128 pts (**−82%**), mas **segue negativo** e inverte o único dia positivo |
| **8** | filtro de book na entrada | "parede do lado oposto" **não separa** (+0,4 pts nos dois lados) |
| **9** | agressão relativa à mediana do horário | melhor célula +6,71 pts, mas **é a melhor de 24** e **76% é drift do dia** (vender qualquer segundo rende +3,4 a +4,2) |
| **10** | H3 subida sem participação / H4 chegou no pico | pré-registrado; **sanidade falhou nos 3 casos** marcados |
| **11** | vizinhos em 22 features (36.601 s) | 8 de 8: **~5 vizinhos** (pedido 200) |
| **12** | teto de previsibilidade | **R² NEGATIVO** em h30 e h60 (−0,003 a −0,016) |

---

## O que sobrou (hipótese, NÃO achado)

1. **Assimetria venda/compra** — agressão de venda acima da mediana parece
   preceder queda; agressão de compra não precede alta. Mas: melhor de 24
   células, n=105 (<200), e a maior parte é drift. **Pendente de teste com
   regressão contra o retorno do dia.**

2. **Stop por velocidade** — curva suave com mínimo largo entre 15 e 25 (não é
   pico isolado). Reduz perda em 82% e continua negativo.

3. **Timing de entrada** — o problema do A9 é entrar no topo. Não é sinal, é
   vício de execução. Testável como filtro, sem nova hipótese de fluxo.

---

## Constatações de método

| fato | valor medido |
|---|---|
| autocorrelação dos retornos de 60 s | **rho = +0,989** |
| n_eff de 20.653 segundos | **116** (fator 0,006) |
| dias para detectar 7,6 pts com 80% de poder | **21** |
| dias para detectar 15 pts | 5,4 |
| sd do retorno de 60 s | 69,6 pts |

**Consequência:** a meta de 28 h em 6 dias **não atinge poder** para um edge de
7,6 pts. Menos horas por dia, mais dias.

---

## Bugs encontrados e corrigidos

| bug | impacto | status |
|---|---|---|
| exportação agregava segundo com `max(volume)` | **92%** das colunas com book cruzado | corrigido |
| setas de trade liam `a9h2.json` (mid bugado) | entrada marcada 34 pts fora do preço | corrigido, reancorado |
| `pico_c` em `etapa11` v1 recalculava janela atual | resultados da v1 inválidos | corrigido na v2 |
| `dur` do A9 usa `time.time()` | mede relógio da parede, não do mercado | **pendente** |
| A9 registrado (−938,6) não reproduz | código atual dá +621 com outros parâmetros | **pendente: decidir qual é oficial** |

---

## O que NÃO fazer

- Não citar o −938,6 pts da A9 em registro até regenerar com código que rode.
- Não tratar segundos como observações independentes (infla z em ~13×).
- Não reportar a melhor célula de uma varredura como achado.
- Não escolher threshold olhando o resultado.
- Não abrir holdout com 3 dias.
- Não confundir significância com rentabilidade.
