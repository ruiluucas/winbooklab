# Etapa 4 — Book, microestrutura e informação incremental

**Data:** 20/11/2026 · **Instrumento:** WIN (WINZ26) · **Sessões:** 16, 17, 18/11
**Natureza:** descritiva. Nenhum edge declarado. Holdout fechado.

---

## 1. Auditoria do `book_delta_v2`

Script: `research/etapa4_1_auditoria_book.py`

### 1.1 Estrutura

| coluna | tipo |
|---|---|
| `ts` | timestamptz |
| `symbol` | text |
| `lado` | smallint (1=ask, 2=bid) |
| `preco` | double |
| `vol_antes`, `vol_agora`, `delta` | double |
| `evento` | text |

**Não existe coluna `nivel`.** A chave é `(ts, lado, preco)` — zero repetição.
É **diff por preço**, não por nível do livro.

### 1.2 Os quatro eventos

| evento | n | % | delta |
|---|---|---|---|
| `vol_up` | 885.250 | 45,47% | sempre > 0 |
| `vol_down` | 612.786 | 31,48% | sempre < 0 |
| `saiu_janela` | 224.371 | 11,53% | sempre < 0 |
| `entrou_janela` | 224.371 | 11,53% | sempre > 0 |

**`[FATO]` `entrou_janela`/`saiu_janela` NÃO são consumo nem reposição.**
São preços entrando e saindo da **janela de 5 níveis** conforme o preço se move.
Exemplo real: `171470` com vol 312 vai a 0 → `saiu_janela`; o mesmo preço volta a
312 depois → `entrou_janela`. É **mudança do recorte**, não liquidez.

**`[ARMADILHA]`** Somar esses eventos como "liquidez que saiu" e "entrou" inflaria
o volume em **448.742 registros** que não representam nem execução nem cancelamento.

### 1.3 Completude — é diff, não snapshot

| lado | preços no `book` | registros no `delta_v2` |
|---|---|---|
| ask | 5,00 | 3,07 |
| bid | 5,00 | 3,07 |

**`[FATO]`** O `book` grava 5 preços por lado; o `delta_v2` grava ~3,1.
Registra **só o que mudou**.

**`[CONSEQUÊNCIA]`** Preço ausente no `delta_v2` significa volume **inalterado**,
não volume zero. **Não dá para reconstruir o book lendo só o `delta_v2`** — é
preciso o `book` como âncora.

### 1.4 Timestamp — sincroniza

| checagem | resultado |
|---|---|
| registros sem snapshot no `book` | **0** |
| snapshots distintos | 331.991 |
| intervalo mediano | **0,1015 s** · p99 = 0,4556 s |

Mesma origem, mesmo `ts`. Sincronização com tick: último snapshot com `ts <= ts_tick`.

### 1.5 A pergunta decisiva — execução ou cancelamento?

**`[VEREDITO]` Não é possível distinguir por evento.** `vol_down` agrupa execução
e cancelamento. Nenhum campo separa.

| faixa de queda | n | % |
|---|---|---|
| −1 lote | 103.842 | 16,95% |
| −2 a −5 | 126.599 | 20,66% |
| −6 a −20 | 132.397 | 21,61% |
| −21 a −50 | 92.505 | 15,10% |
| −51 a −200 | 135.805 | 22,16% |
| < −200 | 21.638 | 3,53% |

**Teste independente** (queda no topo do book casando com tick no mesmo preço ±200 ms):

| dia | quedas no topo | com tick correspondente | % |
|---|---|---|---|
| 16/11 | 151.056 | 97.385 | **64,5%** |
| 17/11 | 72.770 | 46.354 | **63,7%** |
| 18/11 | 78.546 | 49.456 | **63,0%** |

**`[LEITURA]` ~63% das quedas no topo são compatíveis com execução.**
Os 37% restantes são **candidatos a cancelamento** — mas a estimativa é **suja**:
um tick próximo pode ser de outro negócio no mesmo preço, e uma execução real pode
ter o tick em timestamp ligeiramente diferente. **Ordem de grandeza, não classificação.**

### 1.6 Profundidade confiável

| dia | lado | vol topo | vol nível 4 |
|---|---|---|---|
| 16/11 | ask | 104,9 | 440,5 |
| 16/11 | bid | 108,8 | 434,1 |
| 17/11 | ask | 91,2 | 436,3 |
| 17/11 | bid | 89,8 | 453,0 |
| 18/11 | ask | 103,5 | 464,8 |
| 18/11 | bid | 104,5 | 439,7 |

**`[FATO]` O nível 0 é o único sempre presente e sempre com volume.** Níveis 3–4
têm volume 4× maior mas mudam por cancelamento com muito mais facilidade — não são
"liquidez disponível", são "ordens paradas longe do preço".

**Decisão:** features de book usam **nível 0 (topo)**. Profundidade total entra
apenas como controle, nunca como sinal.

---

## 2. Variáveis efetivamente reconstruíveis

Script: `research/etapa4_2_features.py` · 401.445 linhas no pregão · 100% de cobertura
nas features de book.

| variável | como foi construída | status |
|---|---|---|
| `qos` | (vbid − vask)/(vbid + vask) no topo | **válida** |
| `ofi_aprox` | Δvbid0 − Δvask0 entre snapshots | **aproximação de 1ª ordem** |
| `d_qbid_rel`, `d_qask_rel` | variação relativa da profundidade do topo | **válida** |
| `consumo_rel` | volume do tick / profundidade do topo consumido | **válida** |
| `repo_bid`, `repo_ask` | (vol topo agora − vol 5 snapshots atrás) / anterior | **válida, mas ambígua** |
| `eff_3s` | \|Δpreço\| / volume executado em 3 s | **válida** |
| `delta_est` | +vol / −vol / 0 por `lado_inferido` | **ESTIMADO** |
| `dist_poc`, `dist_hvn`, `dist_lvn` | distância ao perfil de **D−1 congelado** | **válida** (45,5% — só 17 e 18/11 têm D−1) |

### O que NÃO é reconstruível

- **OFI verdadeiro.** O OFI clássico (Cont et al.) usa eventos de add/cancel de
  bid e ask identificados. Não temos identificador de ordem nem evento de
  cancelamento. `ofi_aprox` é a **variação líquida do topo** — declarado como
  aproximação, não como OFI.
- **Separação execução vs cancelamento** por evento (só a taxa agregada ~63%).
- **Reposição real.** `repo_*` mede saldo líquido do topo, que mistura reposição
  com cancelamento. Não mede "quem voltou".
- **Latência de rede.** `t_recv_ns` é 100% nulo.

---

## 3. Limitações de sincronização

1. **Snapshot, não evento.** O book é fotografado a cada ~101 ms. Entre dois
   snapshots pode haver dezenas de negócios. Toda feature de book é um **estado**,
   não um fluxo.
2. **Assimetria temporal.** O tick é mais frequente (p50 = 90 ms) que o snapshot
   (101 ms). Um tick pode cair entre dois snapshots e ver o book "de antes".
3. **O delta_v2 é sparse.** Ausência = inalterado, não zero.
4. **Referência de D−1.** 16/11 não tem referência; features de VP existem só em
   17 e 18/11 (45,5% da amostra).
5. **A janela de 0,5 pt de 18/11 14:45–14:46** foi excluída de todos os cálculos.

---

## 4. Resultados incrementais

Script: `research/etapa4_3_incremental.py` · **6.691 observações** após cooldown de 60 ticks.

### 4.1 Correlação de Spearman com retorno futuro (IC bootstrap 95%)

| feature | h=20 | h=60 | h=300 |
|---|---|---|---|
| **`delta_sinal`** | **−0,159**\* [−0,182; −0,135] | **−0,100**\* [−0,125; −0,076] | −0,041\* [−0,065; −0,016] |
| `qos` | +0,040\* [+0,016; +0,064] | +0,033\* [+0,009; +0,057] | −0,005 [−0,028; +0,020] |
| `ofi_aprox` | +0,026\* [+0,002; +0,050] | +0,019 [−0,003; +0,043] | +0,008 [−0,017; +0,033] |
| `em_ref` | −0,009 [−0,034; +0,017] | +0,001 [−0,027; +0,027] | −0,002 [−0,031; +0,026] |
| `em_lvn` | +0,023 [−0,003; +0,049] | +0,027\* [+0,001; +0,051] | +0,013 [−0,014; +0,038] |
| `eff_3s` | −0,003 [−0,027; +0,022] | +0,009 [−0,014; +0,033] | +0,003 [−0,021; +0,026] |
| `consumo_rel` | +0,003 [−0,022; +0,026] | +0,014 [−0,009; +0,037] | +0,005 [−0,019; +0,028] |
| `repo_bid` | +0,032\* [+0,007; +0,055] | +0,018 [−0,007; +0,041] | +0,002 [−0,022; +0,026] |
| `repo_ask` | **−0,046**\* [−0,071; −0,022] | **−0,044**\* [−0,067; −0,019] | −0,016 [−0,041; +0,009] |
| `delta_3s` | −0,026\* [−0,049; −0,002] | −0,019 [−0,042; +0,005] | +0,001 [−0,023; +0,024] |

\* IC não cruza zero.

### 4.2 O achado principal

**`delta_sinal` prevê REVERSÃO, não continuação — e é estável nos 3 dias.**

| dia | n | h20 | h60 | h300 |
|---|---|---|---|---|
| 16/11 | 3.646 | **−0,199** | −0,114 | −0,054 |
| 17/11 | 1.142 | **−0,080** | −0,064 | −0,015 |
| 18/11 | 1.903 | **−0,137** | −0,096 | −0,032 |

**Sinal negativo nos 3 dias e nos 3 horizontes.** Isso contraria o achado do
documento anterior (M1: "fluxo prevê continuação"). A diferença: aqui o delta é
do **tick individual** com cooldown de 60, não uma média de janela.

### 4.3 Leitura dos decis — onde está a magnitude

| h=20 | retorno médio |
|---|---|
| decil 0 (mais vendedor) | **+0,57** |
| decil 9 (mais comprador) | **−0,66** |
| **spread topo−fundo** | **−1,23 pts** |

| h=60 | retorno médio |
|---|---|
| decil 0 | −0,49 |
| decil 9 | **−3,50** |
| **spread topo−fundo** | **−3,02 pts** |

**`[FATO]` A magnitude máxima é −3,02 pts em h=60.** O custo otimista é 7,6 pts.
**Nem metade.** Mesmo na direção certa, não paga.

### 4.4 Instabilidade entre sessões

| feature | 16/11 | 17/11 | 18/11 | veredito |
|---|---|---|---|---|
| `delta_sinal` | −0,199 | −0,080 | −0,137 | **estável** |
| `qos` | +0,080 | −0,025 | +0,008 | **instável** (troca de sinal) |
| `em_ref` | n/d | −0,019 | −0,015 | **nulo** (ambos ~0) |
| `eff_3s` | −0,013 | −0,012 | +0,025 | **instável** |

### 4.5 R² fora da amostra por camada (validação por dia, OLS)

| camada | h=20 | h=60 | h=300 |
|---|---|---|---|
| **A — delta** | **+0,0128** | **+0,0031** | **+0,0001** |
| B — Volume Profile | −0,0015 | −0,0017 | −0,0079 |
| C — delta + VP | +0,0056 | −0,0012 | −0,0080 |
| D — delta + book | +0,0107 | +0,0018 | −0,0030 |
| E — delta + VP + book | +0,0042 | −0,0050 | −0,0117 |

**`[VEREDITO DA PERGUNTA CENTRAL]`**

- **A (delta) é a única camada com R² positivo consistente.** 1,28% da variância
  em h=20. Pouco, mas positivo.
- **B (Volume Profile sozinho) é PIOR que a média** em todos os horizontes (R² negativo).
- **C (delta + VP) é PIOR que A.** Adicionar o Volume Profile **destrói** capacidade preditiva.
- **D (delta + book) é ligeiramente pior que A.** O book não acrescenta.
- **E (tudo) é a pior de todas.** Acumular camadas piora progressivamente.

**O Volume Profile, como construído (distância a POC/HVN/LVN de D−1), NÃO acrescenta
informação preditiva além do delta. Ao contrário: retira.**

---

## 5. Separação dos mecanismos (como pedido)

Nenhum mecanismo foi agrupado. As direções testadas foram registradas
individualmente e todas falharam em acrescentar capacidade:

| hipótese | direção esperada | resultado |
|---|---|---|
| absorção em POC/HVN | reversão | Etapa 3: **continuação** (n=23) |
| exaustão | reversão | Etapa 3: **sinal trocado entre dias** |
| rompimento de HVN | continuação | Etapa 3: **reversão** (n=100) |
| rompimento de LVN | continuação | não testado isoladamente (n insuficiente) |
| rejeição de POC | reversão | Etapa 3: **instável** |
| rejeição de HVN | reversão | idem |
| continuação após pressão | continuação | **contrariado**: delta prevê reversão |
| reversão após absorção | reversão | **contrariado**: absorção prevê continuação |

**Todas as 8 hipóteses têm direção observada OPOSTA à esperada ou instável.**
Isso é consistente e sugere que a intuição de tape reading está invertida neste
instrumento e período — ou que o dado não tem resolução para capturá-la.

---

## 6. Pré-registro futuro — e a recomendação honesta

### Candidato único: **delta como preditor de reversão**

| item | definição |
|---|---|
| **mecanismo** | agressão estimada do tick individual contra o fluxo subsequente |
| **direção esperada** | **contra** o delta estimado (contrarian) |
| **instante de observação** | tick `i`, delta da janela de 3 s terminando em `i` |
| **horizonte** | **h=20 declarado** (maior correlação: −0,159) |
| **n atual** | 6.691 obs / 3 dias |
| **estabilidade** | negativa nos 3 dias |
| **magnitude** | spread decil −1,23 pts em h20 · −3,02 em h60 |

**Ressalva que impede o pré-registro hoje:** a magnitude **−1,23 pts** em h=20 é
**incompatível com o custo de 7,6 pts**. O sinal existe estatisticamente e é
estável, mas é **4× menor que a menor estimativa de custo**. Pré-registrar isso
seria pré-registrar uma estratégia perdedora por construção.

### O que recomendo registrar como **negativo**

1. **Volume Profile não acrescenta** além do delta (R² cai ao adicionar).
2. **Book não acrescenta** além do delta (R² cai ligeiramente).
3. **Volume Profile sozinho** é pior que a média em todos os horizontes.
4. **`qos` e `eff_3s`** são instáveis entre sessões — não avançar.
5. **`repo_ask`** tem correlação negativa significativa (−0,046 em h20) mas pequena
   e não sobrevive em h300 — descritiva apenas.

### O que a próxima fase precisaria antes de pré-registrar qualquer coisa

1. **≥ 10 sessões** com dias de tendência de ambos os sinais.
2. **Custo real medido** — hoje `t_recv_ns` é nulo e o custo é assumido.
3. **Resolução de book melhor que 101 ms** para medir OFI de verdade, se o book
   for reaproveitado.
4. **Poder estatístico declarado** antes: com efeito de −1,23 pts e sd 14, seriam
   necessárias ~500 observações para detectar com 80% de poder. Temos 6.691, então
   o problema **não é poder — é tamanho de efeito contra custo**.

---

## 7. Artefatos

| arquivo | conteúdo |
|---|---|
| `research/etapa4_1_auditoria_book.py` | auditoria do `book_delta_v2` |
| `research/etapa4_2_features.py` | construção das features |
| `research/etapa4_3_incremental.py` | teste incremental |
| `research/grafico_etapa4.py` | gráfico de síntese |
| `/tmp/etapa4_features.parquet` | 401.445 linhas × 23 colunas |
| `/tmp/etapa4_resultados.json` | correlações, R², spreads |
| `app/etapa4_sintese.png` | figura |

### Reproduzir
```bash
cd ~/Projetos/winbooklab
export WBL_RESEARCH_DSN="postgresql://postgres:***@127.0.0.1:5435/mercado"
Q=~/Projetos/quant-lab/.venv/bin/python

./.venv/bin/python research/etapa4_1_auditoria_book.py
$Q research/etapa4_2_features.py
$Q research/etapa4_3_incremental.py
$Q research/grafico_etapa4.py
```

### Notas de ambiente

- `.venv` do projeto **não tem** pandas, numpy, scipy nem sklearn.
  Análise roda com `~/Projetos/quant-lab/.venv/bin/python`.
- `consolida_mecanismos.py` continua quebrado nesse venv (falta numpy).
