# Pré-registro — hipótese H1 (execução passiva + regime por beta_CKS)

**Escrito antes de ver os novos pregões. Não editar depois de abrir os dados.**

Data do registro: 2026-12-21 (commits `d737d8e` / `2af244e`).
Base: 5 pregões WINZ26 (08, 09, 10, 11, 14/12) — **usados só para desenhar a
hipótese, não para validá-la**. A validação é no bloco novo (20–30 pregões
de WING27; ver §Universo).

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

- **Universo:** **WING27** (vigente desde 17/12/2026; vence em 17/02/2027),
  pregões novos, janela comum de cada bloco novo (interseção real dos dias,
  impressa antes de qualquer cálculo). Os 5 dias de WINZ26 (08–14/12) **não**
  entram aqui e não se misturam com WING27. Reserva de tamanho: **20–30
  pregões**; 40–50 atravessam a rolagem para WINJ27 (17/02/2027) e exigem
  bloco novo separado.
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
- **Placebo de regime (único do critério):** **circular shift de 30 min** do
  vetor de `beta_CKS`, **semente `42`** (deslocamento fixo de 30 min; o
  embaralhamento por bloco/faixa horária fica só como diagnóstico
  exploratório, fora do critério). O circular shift destrói a ligação
  tempo→regime mas preserva a distribuição e a autocorrelação local. Se Δ
  sobreviver ao placebo, é artefato.

## Critério de aceite (pré-definido — um único critério, sem "ou")

**Blocos fixos.** Os dias do bloco novo são ordenados por data e cortados em
**5 blocos cronológicos iguais** (não escolhidos por resultado; o número de
dias por bloco = `floor(N/5)`, dias ímpares no último). Em cada bloco,
calcula-se `Δ_bloco = mediana(IS_B − IS_A | frágil) − mediana(IS_B − IS_A | grosso)`
com **horizonte primário fixo `h = 300 s`**: `IS_B` e `IS_A` de cada ordem
são medidos em `t0 + 300 s` (o mesmo `h` em todos os blocos e no pooled).

**Aceita se, e só se, TODOS:**
1. `Δ_bloco ≤ −0,5 pts/ponta` em **≥ 4 dos 5 blocos**;
2. **IC95 bootstrap por dia** (reamostragem de dias inteiros, 10 000 réplicas,
   semente fixa **`42`**) **inteiramente < 0** para o `Δ` pooled (mediana
   pooled: mediana(IS_B−IS_A|frágil) − mediana(IS_B−IS_A|grosso), todas as
   ordens do bloco novo);
3. sobrevive ao placebo **único** de regime — circular shift de 30 min do
   vetor de `beta_CKS` (semente **`42`**): |Δ_placebo| < 0,2·|Δ_real|. O
   embaralhamento por bloco/faixa horária não é placebo do critério (só
   diagnóstico exploratório);
4. `n ≥ 200` **ordens válidas por bloco no total do bloco** (`frágil + grosso`
   somados, não por braço do regime); se não, o bloco é ignorado e a regra
   de 4 blocos válidos em 1 vale (se < 4 blocos válidos, **inconclusivo** —
   não aceita). O `n` de cada braço é reportado, mas **não** é piso de
   aprovação.

**Métrica travada: MEDIANA** (não média) para `IS_A`, `IS_B` e `Δ` — robusta a
cauda de preço; o IC95 usa o bootstrap por dia da mediana. Média aritmética
não entra em nenhuma regra de aceite nem de refuta.

**Refuta se:** Δ_bloco > 0 em ≥ 2 blocos | IC95 cruza zero | placebo
reproduz o efeito (|Δ_placebo| ≥ 0,2·|Δ_real|). Nesse caso H1 morre e não se
reabre.

## Regra do gap (GAP_ALERTA_S = 3,0 s)

- Qualquer ordem cujo **passado de 60 s** (janela do `beta_CKS`) cruze gap
  `> 3,0 s` **é descartada** — não se calcula beta sobre janela quebrada.
- Qualquer ordem cujo **futuro de execução** (`5 s + 100 ms` do fill/catch-up)
  cruze gap `> 3,0 s` **é descartada**.
- A invalidação é **por janela**, nos dois insumos: gap `> 3,0 s` no **livro
  (snapshots)** ou **nos ticks** dentro de qualquer janela usada pela ordem
  (`beta_CKS` 60 s passado, execução 5 s + 100 ms futuro, ou o `t0 + h`
  primário `h = 300 s` para `IS_A`/`IS_B`) invalida a janela; gap exatamente
  `3,0 s` é válido (`>` estrito, igual a `sanitizacao.GAP_ALERTA_S`).
- O `p70` do beta_CKS é calculado **apenas sobre barras/janelas válidas do
  treino** (as que passaram nas travas acima).

## Posição única e controle de regime

- **Posição única:** cada ordem é avaliada sob **1 vaga por vez** em `t + h`
  (`h = 300 s`); se já há posição aberta em `t`, a ordem é ignorada (escada
  de posição única obrigatória — sem sobreposição de ordens).
- **Controle do regime contra `RV` (especificação fechada):**
  - **Janela da `RV`:** variância realizada do **retorno do mid na mesma
    janela de 60 s** do `beta_CKS` (`RV_t = Σ(Δmid_i)²` sobre os ≈600
    snapshots de `[t−60 s, t]`, em **pts²**, causal). Os lags são **blocos
    inteiros anteriores de 60 s**: `RV_{t−1}` = janela `[t−120 s, t−60 s]`
    e `RV_{t−2}` = janela `[t−180 s, t−120 s]` — **não** os 2 snapshots
    imediatamente anteriores (`−100 ms`). Nada de `RV` de lags longos tipo
    HAR (o horizonte do regime é o mesmo de 60 s do `beta_CKS`).
  - **Ajuste causal, dentro do treino de cada fold (LODO):** `beta_CKS` do
    fold é regredido em `[1, RV_t, RV_{t−1}, RV_{t−2}]` por OLS **somente nas
    janelas válidas do treino** (as que passaram nas travas de gap), e o
    **resíduo** `ε_t = beta_t − beta_hat_t` é a variável de regime do fold
    de teste (sem refit no teste, sem `RV` futura). O `p70` (do resíduo) é
    recalculado no treino de cada fold, como o `p70` do `beta_CKS`.
  - **Papel do corte:** o **corte primário `frágil`/`grosso`** usa o
    **resíduo** `ε_t` (não o `beta_CKS` bruto) — é o que impede o regime de
    ser proxy de vol. O `beta_CKS` bruto entra só como **controle
    declarado**, reportado lado a lado (se o Δ só existir no bruto e sumir
    no resíduo, o efeito é de vol passada, não de fragilidade). Nenhum `p70`
    híbrido: ou resíduo (primário) ou bruto (controle), nunca os dois na
    regra de aceite.
  - Se o Δ no resíduo sumir ao controlar por `RV`, o efeito é de vol, não de
    regime: refuta-se H1 como `frágil` (mas o bruto + `RV` fica registrado
    como diagnóstico, fora da regra de aceite).

- **Piso de amostra:** `n ≥ 200` é o total de ordens válidas do bloco
  (`frágil + grosso`), **não** por braço do regime. O `n` por braço é só
  reportado.
 
**Nota de execução (não é regra de aceite, não altera o corte):** `RV` é
variância em **pts²** (não desvio `√Σdmid²` em pts). Na hora de rodar, checar
o `R²` do OLS e a alavancagem (influência) dos pontos — picos da abertura
podem puxar o ajuste linear; se o `R²` for baixo ou houver outlier de
alavancagem, registrar o diagnóstico e reportar o Δ também sem os 5 min
iniciais como leitura descritiva, **sem mudar o corte primário**.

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
- Não altera `core/` nem o coletor (a troca de símbolo default para WING27
  é só config, sem lógica de captura).

## Regra de parada

Rodar **uma única vez** sobre o bloco novo, com o código como está. Se
**Aceita**, vira baseline de execução; se **Refuta**, fecha a família
"execução condicionada a regime". Sem re-tentativa com limiares diferentes.

## Congelado em 21/12/2026 — bloco novo (20–30 pregões de WING27, SEPARADOS de 08–14/12)

**Régua oficial do bloco novo (a partir de 21/12):**
- Custos **2,56 (passivo) / 7,56 (ativo)** — alinhados a `sanitizacao.py`;
  o harness aceita 2,5/7,5 só para os trials antigos de fase 1.
- **Horizontes do bloco novo: `{180, 300, 900}` s** (os horizontes
  estendidos). **Horizonte primário: `h = 300 s`** (o único que entra na
  regra de aceite/refuta do `Δ_bloco` e do `Δ` pooled); `180 s` e `900 s`
  são **secundários/descritivos**, fora da regra de aprovação. `{5, 15, 30,
  60}` s ficam apenas como **referência** (o que já foi testado; não é o
  alvo do bloco).
- **Escada de posição única obrigatória** no harness: P1/P2 finais são os
  do subconjunto com 1 vaga (um trade aberto por vez em `t+h`); `n=65k`
  sobreposto não vale se na escada cair para `t<2`. O harness agora reporta
  `escada` (n, IC, t, liq, p1, p2) e `p1/p2` finais = cru E escada.
- **P2 corrigido:** `r = sign(sinal)·alvo` (tamanho unitário) e
  `liq_extremo > custo` (buffer 2×: exige > 2,56 passivo / > 7,56 ativo),
  sem `max(lado)`.

**Poder de magnitude do A5 (aproveitado em H1):** na fase 2, `beta_CKS`
previu **magnitude** `|Δmid|` com IC **+0,234** (t 12,0, 5/5 dias) — o mais
forte preditor da rodada, mas não direcional e sem pagar custo. H1 usa esse
poder como **regime** (p70 de beta_CKS), não como sinal.

**H1 — prioridade #1 do bloco novo.** Execução passiva `B` × regime
`beta_CKS` (o desenho acima já está fixo; usar os horizontes estendidos
`{180, 300, 900}` s para a leitura de execução — a hipótese segue
`Δ = (IS_B − IS_A)|frágil − (IS_B − IS_A)|grosso ≤ −0,5 pts/ponta`, com os
mesmos 5 blocos fixos, IC95 bootstrap por dia (semente 42), placebo circular
shift 30 min (semente 42), n ≥ 200/bloco, mediana travada).

**Não re-testar no bloco novo** (já encerrado com 5 dias e auditor):
A1–A5, B1–B3, C1–C4, D1–D2 (Fase 2), F1–F5, Onda 1, A9/absorção/sweep/
exaustão, etc. Só H1 (e, se o Rui aprovar, as extensões abaixo).

**Extensões abertas para aprovação (contam no N do bloco novo):**
1. `acf1` do agressor como preditor de RV/amplitude (sobreviveu à fase 2
   como vol, não direção) — usar apenas para sizing/regime.
2. Re-testar B2 (Hawkes) **só se** o grid de β for estendido
   (`0.002..0.5`) e o perfil `n(β)` reportado — o ajuste atual ficou no piso
   (`b=0,020` em 5/5).
3. Série sincronizada adicional (`IND` ou `WDO`) — ver viabilidade abaixo.

## Viabilidade de série sincronizada (IND/WDO) — só diagnóstico, sem tocar coleta

- O coletor atual grava **um símbolo** por sessão (`WBL_SIMBOLO`, default
  `WING27`); a coleta está congelada e não será alterada para o bloco novo.
- Um segundo ativo exigiria uma segunda instância do coletor ou um campo
  `symbol` com filtro no mesmo processo (mudança em `core/`, vedada agora).
- Alternativa **sem tocar a coleta**: depois de acumular os 20–30 pregões do
  WIN, comparar com séries públicas do mesmo período (IND/FUT/IBOV diário do
  banco/BCB ou arquivo do MT5) — só para regime/contexto, não para sinal
  sincronizado de book (o L2 do IND não está no banco).
- **Conclusão:** para o bloco novo, **um ativo só (`WING27`)**. A série
  sincronizada (IND/WDO) fica para uma rodada seguinte, com mudança de
  coletor aprovada pelo Rui.

## Sessões atípicas do bloco WING27 — etiqueta separada

- Sessões fora do padrão de horário **não** entram no mesmo baldes dos
  pregões regulares: `28–30/12/2026` (entre festas de fim de ano, liquidez e
  escala reduzidas) e `10/02/2027` (Quarta-feira de Cinzas, abertura às
  13h). Cada uma é etiquetada (`atipica=1`, com o motivo no campo `nota`) e:
  - fica **fora** da regra de aceite (não conta para `Δ_bloco`, `IC95` nem
    `n ≥ 200` por bloco);
  - é reportada **só como leitura descritiva**, `atipica` a parte.
- O bloco cronológico de 5 partes é montado apenas sobre os pregões
  regulares; as atípicas são listadas em tabela própria.

