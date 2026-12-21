# Pré-registro — hipótese H1 (execução passiva + regime por beta_CKS)

**Escrito antes de ver os novos pregões. Não editar depois de abrir os dados.**

Data do registro: 2026-12-21 (commit `d737d8e`).
Base: 5 pregões WINZ26 (08, 09, 10, 11, 14/12) — **usados só para desenhar a
hipótese, não para validá-la**. A validação é no bloco novo (20–50 pregões).

## Estado congelado do que já foi aceito

| bloco | evidência (5 dias) | uso |
|---|---|---|
| `beta_CKS` (OFI CKS) → RV 60 s | ΔR² +0,078 a +0,166 em 5/5 (R² 0,158–0,478 vs base 0,014–0,401) | sizing / regime |
| `acf1` do agressor → RV 60 s | ΔR² +0,067 a +0,146 em 5/5; QLIKE −8,7% a −15,6% | regime |
| execução passiva `B` vs cruzar `A` | B−A = −1,77 pts/ponta (-3,53 ida e volta), 5/5 | execução |

## Hipótese H1

**Afirmação.** A vantagem da execução passiva `B` (apregoar no topo, fila
conservadora, expiração 5 s, catch-up +100 ms) sobre cruzar `A` **é maior
nos regimes de livro frágil** (beta_CKS alto) do que nos regimes de livro
grosso. Em termos de Implementation Shortfall:

    IS(B | beta_CKS > p70) - IS(A | beta_CKS > p70)
        < IS(B | beta_CKS <= p70) - IS(A | beta_CKS <= p70)

com a diferença menor (mais negativa = mais economia em B) em **≥ 60% dos
dias** do bloco novo, e média ≥ 0,5 pts/ponta.

**Por que faz sentido (mecanismo).** beta_CKS alto = livro fino/instável.
Num livro fino, o spread é mais provavelmente atravessado (o `A` paga mais
spread) e a fila da frente é mais curta (o `B` tem mais chance de preencher
sem esperar), mas também há mais seleção adversa — por isso a diferença não
é automática e é isso que H1 testa.

## Desenho (fixo, sem tuning)

- **Universo:** WINZ26, pregões novos, janela comum `09:52:38 → 15:59` (o que
  estiver disponível); rupturas de sessão mudam por dia — usar a interseção
  REAL dos dias do bloco novo, impressa antes de qualquer cálculo.
- **Grade de ordens:** a cada 30 s, alternando COMPRA/VENDA (neutro).
- **Beta_CKS:** `cov(Δmid, OFI_CKS)/var(OFI_CKS)` em 60 snaps (10 s), causal.
  p70 **calculado no treino (bloco novo, 4 de 5 folds)**, não nos 5 dias
  antigos — percentil é refit a cada fold LODO.
- **Execução A:** `ask`/`bid` de `t0+100 ms`; **B:** fila conservadora
  `Q_frente = Q_nivel0` em `t0+100 ms`, fill por cruzamento de preço ou
  volume executado no preço consumindo `Q_frente`, expiração 5 s, catch-up
  `+100 ms` após a expiração (este é o ponto corrigido vs. o simulador
  anterior).
- **Custo:** IS em pts contra o mid de `t0+100 ms`; tarifa B3 2,56 separada
  (não somada dentro do IS).
- **1 posição por vez**, cooldown 30 s, sem cruzar gap > 3 s.
- **Métricas por fold OOS (LODO 4→1):** `n`, IS_B, IS_A, B−A, em quartis de
  beta_CKS; dia a dia e pooled.
- **Controle:** mesma grade com sinal aleatório pareado por horário; e
  placebo de beta_CKS embaralhado por blocos (mesma distribuição, mesma
  média; se o efeito sobreviver ao embaralhamento, é artefato).

## Critério de aceite (pré-definido)

**Aceita se, e só se, TODOS:**
1. B−A(frágil) < B−A(grosso) em **≥ 4/5** folds (régua da casa; com 20–50
   pregões, usar ≥ 60% dos dias e IC95 bootstrap de blocos inteiramente < 0);
2. a diferença média ≥ 0,5 pts/ponta (economia adicional por ordem);
3. sobrevive ao placebo do beta embaralhado (efeito cai para < 20% do
   original);
4. n ≥ 200 ordens por fold (senão fica inconclusiva, não aceita).

**Refuta se:** a diferença troca de sinal em ≥ 40% dos folds, ou IC95 cruza
zero, ou o placebo reproduz o efeito. Nesse caso H1 morre e não se reabre.

## O que H1 NÃO testa

- Não testa direção (sinal) — só custo de execução condicionado a regime.
- Não usa os 5 dias de 08–14/12 para validação; eles são só o desenho.
- Não inclui `C` (microprice) nem outros filtros de timing — já refutados.
- Não altera `core/` nem o coletor.

## Regra de parada

Rodar **uma única vez** sobre o bloco novo, com o código como está. Se
**Aceita**, vira baseline de execução (passa a ser a régua para o próximo
estudo); se **Refuta**, fecha a família "execução condicionada a regime".
Sem re-tentativa com limiares diferentes.
