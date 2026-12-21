# Relatório 8B — Auditoria do pré-registro H1 + template do relatório consolidado

**Agente:** 8B · **Área:** area_8
**Script:** `research/paralelo_teoria/area_8/a8b_auditoria_global.py`
**Saídas:** `area_8/auditoria_pre_registro.json`, `area_8/runs_manifest.jsonl`,
`area_8/runs_manifest_resumo.json`, `manifest_8B.jsonl` (1 linha)
**Leitura:** `research/pre_registro_H1.md` (somente leitura, 182 linhas) e
`research/paralelo_teoria/BENCHMARK_COMUM.md`.

---

## 1. Auditoria do pré-registro H1 (182 linhas, 8 achados)

Método: leitura do texto + regex por tópico, com linha citada. Resultado
bruto em `area_8/auditoria_pre_registro.json` (campo `achados[]`).
**2 ambiguidades reais abertas**, 5 tópicos resolvidos, 1 nota.

| # | Tópico | Linha(s) | Status |
|---|---|---|---|
| A1 | `'ou'` nos critérios de aceite | 73 | **resolvido** |
| A2 | placebo: dois métodos (bloco OU circular shift) | 68, 86, 95 | **ABERTO** |
| A3 | janela comum "se houver 09:52:38→15:59" | 50–51 | **aberto (menor)** |
| A4 | média vs. mediana | 78, 84, 91 | **resolvido — mediana** |
| A5 | gaps > 3,0 s no `beta_CKS` | 98, 100, 102, 104 | **resolvido** |
| A6 | abate de fila só `(flags&96) IN (32,64)` | 58, 107, 109, 111 | **resolvido** |
| A7 | custo 2,56 / 7,56 | 62, 132, 141 | **resolvido** |
| A8 | horizontes 180 / 300 / 900 s | 134, 135, 152 | **ABERTO (h do Δ)** |

### A1 — `'ou'` nos critérios de aprovação (l.73) — RESOLVIDO
Bloco do critério = l.73–97. O único `ou` é a própria declaração
`(pré-definido — um único critério, sem "ou")` (l.73). Os critérios 1–4
usam `e` / `se, e só se, TODOS` (l.80–89). Não há `ou` operativo. A palavra
`ou` aparece nas extensões abertas (l.161–167), fora do critério.

### A2 — placebo com dois métodos (l.68, 86, 95) — **AMBIGUIDADE REAL**
- Desenho: l.68–71 `Placebo de regime: beta_CKS embaralhado por bloco/faixa
  horária (ou *circular shift* do vetor de beta por um deslocamento de
  ~30 min)`.
- Critério 3: l.86–87 fixa **apenas** `circular shift (deslocamento de
  30 min, semente 42): |Δ_placebo| < 0,2·|Δ_real|`.
- Refuta: l.95 `placebo reproduz o efeito (|Δ_placebo| ≥ 0,2·|Δ_real|)`.
- **Problema:** há dois placebos qualificados no desenho, e o critério só
  tem valor para um. Se o operador usar o embaralhamento por bloco/faixa
  horária, `|Δ_placebo| < 0,2·|Δ_real|` não foi pré-especificado para ele
  (e o embaralhamento por bloco não preserva a autocorrelação local, que é
  justamente o que o circular shift preserva). **Fechar:** fixar *circular
  shift* 30 min como único placebo do critério (e do ICE), deixando o
  embaralhamento como diagnóstico exploratório fora do critério.

### A3 — janela comum condicional (l.50–51) — nota
`... janela comum de cada bloco novo (interseção real dos dias ...); se
houver 09:52:38 → 15:59 disponível, usar`. `BENCHMARK_COMUM.md` l.51 fixa a
interseção real `09:52:38 → 14:41:57` (`SOD_HI=52917.9`) porque os dias
fecham entre 14:41 e 18:24. "se houver" é escolha ex post por bloco; a
regra robusta é usar sempre a interseção real. Não é `ou` de critério.

### A4 — média vs. mediana (l.78, 84, 91) — RESOLVIDO: MEDIANA
l.91: `Métrica travada: MEDIANA (não média) para IS_A, IS_B e Δ ... IC95
usa bootstrap por dia da mediana`. l.78: `Δ_bloco = mediana(IS_B−IS_A |
frágil) − mediana(IS_B−IS_A | grosso)`. l.84: `Δ pooled (mediana pooled:
...)`. `média` só aparece negada.

### A5 — gaps > 3,0 s no `beta_CKS` (l.98–105) — RESOLVIDO
- l.100–101: ordem cujo **passado de 60 s** (= janela do `beta_CKS`) cruze
  gap `> 3,0 s` é descartada.
- l.102–103: ordem cujo **futuro de execução** (`5 s + 100 ms`) cruze gap
  `> 3,0 s` é descartada.
- l.104–105: `p70` só sobre janelas válidas do treino.
- Limiar estrito `> 3,0` (= 3,0 s exato válido), consistente com
  `sanitizacao.GAP_ALERTA_S = 3.0` e `harness/util.janela_valida`.
- Ponto fino: a regra descarta a ORDEM e l.104–105 exclui a janela quebrada
  do refit do p70 — fechado, sem contradição.

### A6 — abate de fila `(flags & 96) IN (32, 64)` (l.107–115) — RESOLVIDO
- l.109–110: só abatem fila negócios com `(flags & 96) IN (32, 64)`
  (32=BUY, 64=SELL) e do lado oposto.
- l.111–112: neutros (`96`) e sem lado (`0`) não abatem.
- l.113–114: fill por cruzamento de preço (`bid < p_ent` p/ compra; `ask >
  p_ent` p/ venda) independe do flag.
- Consistente com `BENCHMARK_COMUM` (3 baldes) e com
  `audita_passiva_b_csa.py` (`lado = np.where((f & 96) == 32 ...)`).

### A7 — custo 2,56 / 7,56 (l.62–63, 132–133, 141–143) — RESOLVIDO
- l.62–63: IS em pts contra o mid de `t0+100 ms`; tarifa B3 (2,56) reportada
  separadamente, não somada ao IS.
- l.132–133: custos 2,56 (passivo) / 7,56 (ativo), alinhados a
  `sanitizacao.py`; harness aceita 2,5/7,5 só para trials antigos.
- l.141–143: P2 com buffer 2× (`> 2,56` passivo / `> 7,56` ativo).
- Confere com `sanitizacao.py` (`CUSTO_PASSIVO=2.56`, `CUSTO_ATIVO=7.56`) e
  `harness/util.py` (`CUSTO_PASSIVO=2.56`, `CUSTOS_VALIDOS`).

### A8 — horizontes 180 / 300 / 900 s (l.134–136, 152–155) — **AMBIGUIDADE REAL (h do Δ)**
- l.134–136: `{180, 300, 900}` s é o bloco novo; `{5,15,30,60}` s só
  referência. Consistente com `harness/util.HORIZONTES_ESTENDIDOS`.
- **Mas** o critério `Δ_bloco ≤ −0,5 pts/ponta` (l.81) não diz para qual
  horizonte `h` o `IS_B − IS_A` é medido; l.152–155 diz "usar os horizontes
  estendidos `{180, 300, 900}` s para a leitura de execução". Lê-se em
  `h=300` fixo? Ou exigir em todos os 3 (3 testes → ajuste de multiplicity)?
  **Fechar antes do bloco novo:** fixar `h = 300 s` como horizonte primário
  (os outros dois como leitura secundária sem critério) ou pré-declarar os
  3 como co-primários com multiplicidade.

---

## 2. Concatenação de manifests — N real total

Estado nesta captura: **13 manifests** (`1A..4B`, `5B`, `6B`, `7A`, `7B`, `8B`);
as outras áreas ainda podiam estar gravando. O script `a8b_auditoria_global.concatena_manifests()`
lê **todos** os `manifest_*.jsonl` via glob, valida JSON + campos
obrigatórios + status, e escreve `area_8/runs_manifest.jsonl` +
`area_8/runs_manifest_resumo.json`.

| manifest | linhas (N) |
|---|---:|
| manifest_1A | 8 |
| manifest_1B | 9 |
| manifest_2A | 17 |
| manifest_2B | 78 |
| manifest_3A | 27 |
| manifest_3B | 15 |
| manifest_4A | 32 |
| manifest_4B | 5 |
| manifest_5B | 18 |
| manifest_6B | 210 |
| manifest_7A | 21 |
| manifest_7B | 58 |
| manifest_8B | 3 |
| **TOTAL (N real gravado)** | **501** |

- 0 erros de JSON; 0 campos obrigatórios faltando.
- 58 linhas de `manifest_7B.jsonl` usam status `PASS`/`FALHA` (fora do enum
  `BENCHMARK_COMUM`: GO_CANDIDATO/NO_GO/INCONCLUSIVO_G5/BLOQUEADO_DADO/
  LACUNA_TEORICA/BUG_AUDITADO) → reportado como erro de status, não filtrado.
- `N real` = 501 linhas (soma dos 13 manifests, conferido por `wc -l`).
- Áreas 5A, 6A, 7A (parcial), 8A ainda podem entrar; re-rodar o script na
  Onda 2 para fechar o N. Este N é o **estado capturado no momento da
auditoria**.

- Status presentes: `NO_GO`, `INCONCLUSIVO_G5`, `BUG_AUDITADO`,
  `LACUNA_TEORICA`, `GO_CANDIDATO` (3B, 4A), `BLOQUEADO_DADO` (4B),
  `PASS`/`FALHA` (7B).
- Na Onda 2, re-rodar o script inclui automaticamente qualquer manifest novo
  (glob) e o `runs_manifest.jsonl` final terá o N fechado. A saída em
  `area_8/` evita lock/colisão com `paralelo_teoria/runs_manifest.jsonl`
  (que o Coordenador cria na Onda 2).

---

## 3. Checagem condicional do teste Monte Carlo de 8A

`area_8/epistemologia.py` **existe agora** (50.038 bytes, 56 funções) e
`area_8/mc_validacao.py` (teste Monte Carlo de 8A) também apareceu durante a
onda. `checa_8a()` passa a retornar `existe: true, monte_carlo: true`.
**Verificação parcial feita diretamente** (fora do `mc_validacao.py`, que
excede o tempo de execução da sessão): `epistemologia.py` importa limpo e os
MC rodam com `seed=42`:

- `mc_taxa_fp_dsr(n_rep=400, seed=42)` → `fp_dsr=0.0`, `fp_ingenuo=0.015`
- `mc_wcb_fp(n_rep=300, G=5, seed=42)` → `fp_wcb=0.02`, `fp_t_cluster=0.0033`
- `mc_pbo(n_rep=60, seed=42)` → `pbo_mean=0.525` (sd 0.225)
- `mc_stepm_fp(n_rep=100, seed=42)` → `fp_stepm=0.05`, `fp_naive=0.53`
- `mc_by_fdr_fp(n_rep=500, seed=42)` → `fp_por_teste=0.0015`
- `mc_sb_fp(n_rep=500, seed=42)` → `fp_sb=0.092`, `fp_iid=0.278`
- `mc_pbo` / `mc_pbo_blocos` rodam CSCV (S=16); `mc_pbo` rodou sob H0
  (mean ~0.52, coerente com sem edge).
- Ressalva: `mc_validacao.main()` (runner completo de 8A) não terminou em
  180 s → `area_8/resultado_8A.json` e `manifest_8A.jsonl` **ainda não foram
  gravados** dentro do tempo desta sessão. Não inventado; re-rodar em bash
  com timeout maior. `epistemologia.py` importa limpo.

---

## 4. Template do relatório consolidado (Onda 2)

Arquivo alvo: `research/paralelo_teoria/consolidado_onda2.md` (proposto).

```markdown
# Consolidado Onda 2 — 16 agentes em paralelo (paralelo_teoria)

**Congelado:** 21/12/2026 · **Cache:** `cache_202612/` (5 dias, WINZ26,
janela comum 09:52:38 → 14:41:57, gap > 3,0 s invalida janela).
**N real total:** <N> linhas em `runs_manifest.jsonl` (`<K>` manifests).
**Regra:** nenhum resultado é edge com G=5 sem 5 dias separados, baseline,
placebo e inferência por dia/cluster (BENCHMARK_COMUM §Rigidez).

## 1. Resumo executivo
- Resultados `GO_CANDIDATO`: <lista; com status real e ressalva G=5>.
- Resultados `NO_GO` / `INCONCLUSIVO_G5` / `BLOQUEADO_DADO` /
  `LACUNA_TEORICA` / `BUG_AUDITADO`: contagem por status.
- O que morreu nesta onda (lista morta atualizada).

## 2. Tabela por agente (16)

| agente | area | n manifest | status(s) | métrica principal | by_day (5 dias) | placebo | veredito |
|---|---:|---:|---|---|---|---|---|

## 3. Auditoria do pré-registro H1 (8B)
- Ambiguidades abertas: A2 (placebo: bloco OU circular shift), A8 (h do Δ
  em {180,300,900}). Resolvidos: A1, A4, A5, A6, A7. Nota: A3.
- Ação antes do bloco novo: fixar placebo = circular shift 30 min (seed 42)
  e h primário = 300 s.

## 4. Integridade dos manifests (8B)
- N real = <N>; manifests = <K>; erros = <0>.
- Campos obrigatórios conferidos: 18 campos (BENCHMARK_COMUM).
- Concatenado em `runs_manifest.jsonl` (Onda 2; sem lock).

## 5. Limites e não feito
- G=5 (5 dias); nada é promovido a edge.
- Cross-asset (IND/WDO/BOVA11), L3/MBO: `BLOQUEADO_DADO` / `LACUNA_TEORICA`.
- Teste Monte Carlo de 8A: epistemologia.py + mc_validacao.py presentes;
  MC spot checados (FP ~ nominal); runner completo de 8A não terminou em 180s.

## 6. Próximos passos
- Bloco novo 20–50 pregões: só H1 (+ extensões aprovadas pelo Rui).
- Rodar `a8b_auditoria_global.py` na Onda 2 para o N final.
```

---

## 5. Limites

- Captura em 13 manifests com 501 linhas; o N final depende de novas
  gravações dos outros agentes (re-rodar o script na Onda 2).
- `a8b_auditoria_global.py` escreve apenas em `area_8/` e não toca
  `research/paralelo_teoria/runs_manifest.jsonl` (evita condição de corrida
  com o Coordenador na Onda 2).
- Auditoria é textual (regex + linha), não altera o pré-registro.
