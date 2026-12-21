# Pré-registro — hipótese H1 (execução passiva + regime por beta_CKS)

**Escrito antes de ver os novos pregões. Não editar depois de abrir os dados.**

Data do registro: 2026-12-21 (commits `d737d8e` / `2af244e`).
Base: 5 pregões WINZ26 (08, 09, 10, 11, 14/12) — **usados só para desenhar a
hipótese, não para validá-la**. A validação é no bloco novo (20–50 pregões).

## Estado congelado do que já foi aceito

| bloco | evidência (5 dias) | uso |
|---|---|---|
| `beta_CKS` (OFI CKS) → RV 60 s | ΔR² +0,078 a +0,166 em 5/5 (R² 0,158–0,478 vs base 0,014–0,401) | sizing / regime |
| `acf1` do agressor → RV 60 s | ΔR² +0,067 a +0,146 em 5/5; QLIKE −8,7% a −15,6% | regime |
| execução passiva `B` vs cruzar `A` | B−A = −1,77 pts/ponta (-3,53 ida e volta), 5/5 | execução |

## Definições exatas (sem ambiguidade)

- **`beta_CKS`** = `cov(Δmid, OFI_CKS) / var(OFI_CKS)` sobre a **janela de
  60 segundos** (≈600 snapshots a 10 Hz — a mesma da Fase 1, que produziu os
  R² 0,158–0,478; NÃO a janela de 60 snaps/6 s usada na F5 experimental).
  `OFI_CKS` é o **OFI CKS real** de 5 níveis
  (`diagnostico_sensores_literatura.ofi_nivel(pb,qb,pa,qa,5)`) — NÃO o
  `ΔQ`/imbalance que a Fase 1 original usou por engano. `Δmid` é o Δmid
  snap-a-snap.
- **Domínio do OFI_CKS.** `ofi_l1(pb0,qb0,pa0,qa0,pb1,qb1,pa1,qa1)` é
  calculado sobre pares consecutivos de snapshots: `xf = x1 − x0`.
- **Topo do lado da ordem (não `Q_nivel0`):** `BID` → nível 0 do book;
  `ASK` → nível 10 do book de 20 linhas (`lado=1` ASK 10..19, `lado=2` BID
  0..9, conforme o schema atual). Em símbolos: `p_topo = schema.bid[0]` para
  compra, `schema.ask[10]` para venda (`_book_arrays` já devolve arrays
  10-col por lado, onde índice 0 é o topo em ambos).
- **Alternância simétrica compra/venda:** grade de 30 s com **`k % 2`**
  (k=0 compra, k=1 venda, k=2 compra…), independente de preço ou sinal.

## Hipótese H1

**Afirmação.** A vantagem da execução passiva `B` (apregoar no topo, fila
conservadora, expiração 5 s, catch-up +100 ms) sobre cruzar `A` é **maior
nos regimes de livro frágil** (beta_CKS alto) do que nos de livro grosso.

    Δ = (IS_B − IS_A)|beta_CKS > p70  −  (IS_B − IS_A)|beta_CKS <= p70

Aceita se **Δ ≤ −0,5 pts/ponta** (mais negativa = mais economia em B no
regime frágil).

## Desenho (fixo, sem tuning)

- **Universo:** WINZ26, pregões novos, janela comum de cada bloco novo
  (interseção real dos dias, impressa antes de qualquer cálculo); se houver
  `09:52:38 → 15:59` disponível, usar.
- **Grade de ordens:** a cada 30 s, alternando compra/venda por `k % 2`.
- **beta_CKS:** janela de **60 s** (≈600 snaps), causal; p70 **refit em cada
  fold de treino** (LODO 4→1 sobre o bloco novo), nunca calculado nos 5 dias
  antigos.
- **Execução A:** `ask`/`bid` de `t0 + 100 ms`.
- **Execução B:** topo do lado em `t0 + 100 ms`, fila conservadora
  `Q_frente = Q_topo`, fill por (i) cruzamento de preço além do nível, ou
  (ii) volume executado no preço do nível consumindo `Q_frente`; expiração
  5 s; **catch-up a mercado com `+100 ms` após a expiração** (correção vs.
  simulador anterior).
- **Custo:** IS em pts contra o mid de `t0+100 ms`; tarifa B3 (2,56 pts)
  reportada separadamente, não somada ao IS.
- **1 posição por vez**, cooldown 30 s, sem cruzar gap > 3 s.
- **Métricas por fold OOS:** `n`, `IS_A`, `IS_B`, `B − A`, dentro de cada
  regime.
- **Controle pareado:** mesma grade com sinal aleatório por horário.
- **Placebo de regime:** beta_CKS **embaralhado por bloco/faixa horária**
  (ou *circular shift* do vetor de beta por um deslocamento de ~30 min) —
  destrói a ligação tempo→regime mas preserva a distribuição e a
  autocorrelação local. Se Δ sobreviver ao placebo, é artefato.

## Critério de aceite (pré-definido — um único critério, sem "ou")

**Blocos fixos.** Os dias do bloco novo são ordenados por data e cortados em
**5 blocos cronológicos iguais** (não escolhidos por resultado; o número de
dias por bloco = `floor(N/5)`, dias ímpares no último). Em cada bloco,
calcula-se `Δ_bloco = mediana(IS_B − IS_A | frágil) − mediana(IS_B − IS_A | grosso)`.

**Aceita se, e só se, TODOS:**
1. `Δ_bloco ≤ −0,5 pts/ponta` em **≥ 4 dos 5 blocos**;
2. **IC95 bootstrap por dia** (reamostragem de dias inteiros, 10 000 réplicas,
   semente fixa **`42`**) **inteiramente < 0** para o `Δ` pooled (mediana
   pooled: mediana(IS_B−IS_A|frágil) − mediana(IS_B−IS_A|grosso), todas as
   ordens do bloco novo);
3. sobrevive ao placebo de beta por bloco/circular shift (deslocamento de
   **30 min**, semente **`42`**): |Δ_placebo| < 0,2·|Δ_real|;
4. `n ≥ 200` ordens por bloco (se não, bloco é ignorado; se < 4 blocos
   válidos, **inconclusivo** — não aceita).

**Métrica travada: MEDIANA** (não média) para `IS_A`, `IS_B` e `Δ` — robusta a
cauda de preço; o IC95 usa o bootstrap por dia da mediana.

**Refuta se:** Δ_bloco > 0 em ≥ 2 blocos | IC95 cruza zero | placebo
reproduz o efeito (|Δ_placebo| ≥ 0,2·|Δ_real|). Nesse caso H1 morre e não se
reabre.

## Regra do gap (GAP_ALERTA_S = 3,0 s)

- Qualquer ordem cujo **passado de 60 s** (janela do `beta_CKS`) cruze gap
  `> 3,0 s` **é descartada** — não se calcula beta sobre janela quebrada.
- Qualquer ordem cujo **futuro de execução** (`5 s + 100 ms` do fill/catch-up)
  cruze gap `> 3,0 s` **é descartada**.
- O `p70` do beta_CKS é calculado **apenas sobre barras/janelas válidas do
  treino** (as que passaram nas duas travas acima).

## Abate da fila `Q_frente` — só lado único válido

- Só abatem fila os negócios com **`(flags & 96) IN (32, 64)`** (lado único
  válido: 32 = BUY, 64 = SELL) e **do lado oposto** à ordem.
- Ticks **neutros** (`96`, BUY|SELL simultâneos) e **sem lado** (`0`) **não
  abatem fila** — não entram no cômputo de `Q_frente`.
- Fill por **cruzamento de preço** (bid < p_ent p/ compra; ask > p_ent p/
  venda) continua válido independentemente do flag.

## O que H1 NÃO testa

- Não testa direção (sinal) — só custo de execução condicionado a regime.
- Não usa os 5 dias de 08–14/12 para validação; eles são só o desenho.
- Não inclui `C` (microprice) nem outros filtros de timing — já refutados.
- Não altera `core/` nem o coletor.

## Regra de parada

Rodar **uma única vez** sobre o bloco novo, com o código como está. Se
**Aceita**, vira baseline de execução; se **Refuta**, fecha a família
"execução condicionada a regime". Sem re-tentativa com limiares diferentes.
