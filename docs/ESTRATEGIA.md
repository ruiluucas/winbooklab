# ESTRATEGIA A9 — definição formal, números de referência e auditoria do porte

> **Data da auditoria:** 18/11/2026 · **Auditor:** `dados` (perfil de análise)
> **Escopo:** `core/python/winbookcore/` (commit `3034efb`), contra a definição
> validada em `/home/rui/Projetos/win-estrategia/docs/04-HIPOTESES.md` §A9.

---

## VEREDITO (leia antes de qualquer coisa)

> ## ⚠️ A ESTRATÉGIA NÃO SOBREVIVEU AO PORTE.
>
> Os **parâmetros** sobreviveram: `ALVO_PCT=60`, `STOP_PCT=30`, `CUSTO=7.5`,
> `CAMPO=10`, `FILTRO_ZIG=50`, `FATOR_AGRESSAO=1.5`, `AGRESSAO_MIN=50`,
> `PERNAS_MIN=8` — todos batem com a referência.
>
> O que se perdeu foi a **semântica de entrada e a janela de zonas** — os dois
> componentes que produzem o sinal. Medido no banco migrado, rodando o `MotorA9`
> real:
>
> | sessão | referência (Python) | core novo (`MotorA9`) | diff |
> |---|---:|---:|---:|
> | 2026-11-16 | **+1.595** pts · n=91 · 53% | **−98,5** pts · n=13 · 38% | **−1.693,5 pts** · **−78 trades** |
> | 2026-11-18 | **+914** pts · n=48 · 54% | **+155,5** pts · n=3 · 67% | **−758,5 pts** · **−45 trades** |
>
> O número que o core produz **não é o número que foi validado, nem o mesmo sinal
> com menos amostra**: é outro estimador. Não use `stats.total` do app como
> evidência de que o A9 funciona.

**A estratégia medida não é a que roda.** Duas causas independentes, ambas
medidas abaixo (§4): a janela de zonas e a regra de entrada.

### Escopo auditado — atenção, o repo mudou no meio da auditoria

A auditoria começou em `3034efb` (código achatado) e terminou em **`6b725ae`**,
depois de dois commits de refatoração e de **dois commits concorrentes que se
anularam** sobre o zigzag (`a494010` corrigiu; `6b725ae` reverteu para "porte
literal"). Verificações feitas:

| ponto | checagem |
|---|---|
| constantes | idênticas em `dominio/parametros.py` e na fachada achatada — nenhuma mudou |
| `decisao_entrada` | idêntica (`dominio/a9.py:163-183` ≡ achatado `:163-183`) |
| janela de zonas | `SessaoA9._recalcula()` L141 usa `a9.zonas_de(list(self.mids))` — mesma janela curta |
| agressão | `SessaoA9.agressao()` L130-137 conta **1 por tick** — mesma unidade |
| resultado | `SessaoA9` (produção) = `MotorA9` (fachada): **n=3 / +155,5** em 18/11, idêntico |

**A refatoração foi comportamentalmente neutra.** O que diverge da referência já
divergia antes dela. Dois defeitos de *processo* apareceram no caminho e ficam
registrados em §4.6: **split-brain de módulo** e **zigzag revertido**.


---

## 1. Definição formal (a que foi validada)

Fonte: `win-estrategia/docs/04-HIPOTESES.md` §A9 + `scripts/grade_frequencia.py`
+ `scripts/analise_a7.py`. Números de referência: §2.

```
DADOS
  book: um snapshot por ts.  lado 2 = BID (preço decrescente),
                             lado 1 = ASK (preço crescente)
  melhor_bid = max(preco) do lado 2
  melhor_ask = min(preco) do lado 1
  mid = (melhor_bid + melhor_ask) / 2
  tick: lado_inferido ∈ {+1 compra, −1 venda, 0 indefinido}

1. ZIGZAG no mid, filtro = 50 pts   → amplitudes |pivô − pivô anterior|
2. ALVO = percentil 60 dessas amplitudes   (causal: só pernadas já concluídas)
3. STOP = percentil 30 dessas amplitudes
4. ZONA = faixa de preços onde o mid passou tempo > 1,5× o esperado
5. ENTRADA = um episódio A7:
      • mid dentro de ±2 ticks (10 pts) de uma borda de zona
      • o episódio dura 20–120 s e tem ≥ 8 snapshots
      • direção = lado que MAIS agrediu na fita durante o episódio
        (comp > vend → +1; vend > comp → −1)
6. SAÍDA por alvo ou stop. Sem tempo fixo. Uma posição por vez.
7. CUSTO 7,5 pts por round trip, descontado de cada trade.
```

### 1.1 Dois pontos que a definição escrita em 04-HIPOTESES omite

O texto de §A9 diz *"Entrada: episódio A7 (mid na beirada de zona + lado
agressor medido pela fita)"*. Isso está **incompleto** em dois pontos que mudam
o resultado, e que o código de referência de fato executa:

| o que a doc omite | o que o código faz | efeito medido (16/11) |
|---|---|---|
| **Zona é EXPANSIVA** — recalculada a cada 60 s usando só `snapshots ≤ t` | `a7.zonas_expansivas()`, 119 instantes, 713 registros lo/hi | muda quais bordas existem em cada instante |
| **Agressão NÃO exige 1,5×** | `ataque = 1 if comp > vend else -1` (só o sinal) | só **8,5 %** dos episódios teriam 1,5× — exigir 1,5× mata 91 % das entradas |
| **Direção NÃO depende da borda** | `ataque` vem da fita; `alinhado` (ataque == lado da borda) é só **45,1 %** | a regra do core (compra só na borda de cima) descarta **55 %** dos episódios |

O `1.5×` aparece em §A9 como parte da *intuição* da hipótese, mas **não entrou na
medição que produziu +1.595 / +914**. Este é o achado mais importante da
auditoria: o porte herdou o `1.5×` da descrição, não do código que mediu.

---

## 2. Números de referência — reproduzidos

Antes de auditar o porte, verifiquei que a referência **reproduz no banco
migrado** (`127.0.0.1:5435`, db `mercado`). Scripts originais, **sem
alteração**, apenas apontados para a porta nova:

```bash
cd /home/rui/Projetos/win-estrategia/scripts
WIN_DB_PORT=5435 WIN_DB_PASS=SENHA_LOCAL_REMOVIDA \
  /home/rui/Projetos/quant-lab/.venv/bin/python grade_frequencia.py 2026-11-16
WIN_DB_PORT=5435 WIN_DB_PASS=SENHA_LOCAL_REMOVIDA \
  /home/rui/Projetos/quant-lab/.venv/bin/python grade_frequencia.py 2026-11-18
```

| sessão | célula | n | total | mediana | acerto | bate com 04-HIPOTESES? |
|---|---|---:|---:|---:|---:|---|
| 2026-11-16 | alvo p60 / stop p30 | 91 | **+1.595** | +52,5 | 53 % | **sim, exato** |
| 2026-11-18 | alvo p60 / stop p30 | 48 | **+914** | +45,0 | 54 % | **sim, exato** |

Grade de 16/11 (linhas stop, colunas alvo) — confere com o pico em p60/p30:

```
        alvo_p40  alvo_p50  alvo_p60  alvo_p70  alvo_p80
stop 10     +337     +761     +1531     +1362     +1152
stop 20     +296     +880     +1595     +1484     +1291
stop 30     +219     +619     +1454      +964      +364
```

**Conclusão da etapa 2:** o dado migrado está íntegro e a referência é
reprodutível. Qualquer divergência adiante é do **código novo**, não do banco.

---

## 3. Tabela de correspondência — parâmetro por parâmetro

Arquivo auditado: `core/python/winbookcore/dominio/parametros.py` (ponto único de
verdade após o refactor; a fachada achatada `estrategia.py:22-36` tem os mesmos
valores, literalmente).

| parâmetro | valor de referência | valor no código novo | bate? | linha |
|---|---|---|---|---|
| percentil do ALVO | 60 | `ALVO_PCT = 60` | ✅ | `parametros.py:19` |
| percentil do STOP | 30 | `STOP_PCT = 30` | ✅ | `parametros.py:20` |
| custo round trip | 7,5 pts | `CUSTO = 7.5` | ✅ | `parametros.py:22` |
| filtro do zigzag | 50 pts | `FILTRO_ZIG = 50` (o backtest usa **48**; medido: 48 e 50 dão p60/p30 idênticos) | ✅ | `parametros.py:16` |
| campo da borda (CAMPO) | ±2 ticks = 10 pts | `CAMPO = 2 * TICK` = 10 | ✅ | `parametros.py:15` |
| multiplicador de agressão | **nenhum** (só `comp > vend`) | `FATOR_AGRESSAO = 1.5` | ❌ **DIVERGE** | `parametros.py:27` |
| piso de agressão | `comp + vend < 50` (em CONTRATOS) | `AGRESSAO_MIN = 50` comparado a **contagem de ticks** | ⚠️ **unidade trocada** | `parametros.py:26` + `sessao.py:130` |
| tamanho da memória (zonas) | **dia inteiro, expansível** | `JAN_MEMORIA = 6000` (≈ últimos 14 min) | ❌ **DIVERGE** | `parametros.py:30` + `sessao.py:141` |
| janela do zigzag (pernadas) | dia inteiro, causal | `JAN_DIA_MAX = 200 000` sobre o deque do dia | ✅ | `parametros.py:32` + `sessao.py:142` |
| mínimo de pernadas | 8 | `PERNADAS_MIN = 8` | ✅ | `parametros.py:21` |
| janela de agressão | duração do episódio (20–120 s) | `JANELA_AGRESSAO = 30.0` fixa | ⚠️ **DIVERGE** | `parametros.py:25` |
| direção da entrada | lado que agrediu (independe da borda) | compra **só** na borda de cima, venda **só** na de baixo | ❌ **DIVERGE** | `dominio/a9.py:179-182` |
| unidade da posição | uma por vez | uma por vez | ✅ | `sessao.py:161` |
| pct() | interpolação linear | interpolação linear | ✅ | `dominio/a9.py:30-40` |
| zigzag devolve | amplitudes \|pivô−pivô\| | amplitudes \|pivô−pivô\| | ✅ | `dominio/a9.py:96-101` |
| zigzag: `tend` inicial | literal do JS (`tend = 0`, defeito preservado) | `tend = 0` (revertido em `6b725ae`) | ✅ | `dominio/a9.py:69` |

### 3.1 Armadilhas específicas — checadas

| armadilha | resultado | evidência |
|---|---|---|
| `lado_inferido` 1/−1 (não 2/−2, não bool) | ✅ **ok** | `coletor.py:74-84` devolve 1/−1/0; banco tem 224.270 × `1`, 212.441 × `−1`, 7.023 × `0` |
| book: lado 2 = bid DECRESCENTE, lado 1 = ask CRESCENTE | ✅ **ok** | `mt5_cliente.py:232-237` (`bids.sort(-preço)`, `asks.sort(preço)`); SQL de aquecimento usa `max(lado 2)` / `min(lado 1)` |
| `mid = (melhor_bid + melhor_ask)/2` | ✅ **ok** | `coletor.py:53`, `banco.py:381` |
| zigzag devolve amplitudes, não preços | ✅ **ok** | `estrategia.py:96-101` calcula `abs(pivos[i]−pivos[i-1])` |
| percentis sobre o dia, não sobre a memória curta | ✅ **ok** | `mids_dia` (teto 200 k) → `zigzag` → `pct`; prova em `test_paridade_js.py` |
| `round()` do JS é half-up, não banker's | ✅ **ok, e documentado** | `arredonda_tick()` L104-113 |
| book cruzado descartado | ✅ **ok** | `mt5_cliente.py:242` |

**As armadilhas que já mordemos estão todas corrigidas.** O que se perdeu não é
erro de porta; é **regra de negócio trocada**.

---

## 4. Reprodução com o código novo

### 4.1 Método

`scripts/auditoria/audita_a9_core.py` importa **o `MotorA9` real** do core e o
alimenta com o banco, na mesma ordem que `main.py` faz em produção:

- `empurra(mid, ts)` com o `ts` do snapshot (relógio = tempo do dado);
- `empurra_tick(ts, lado)` para cada tick da fita;
- `passo()` a cada snapshot (produção chama a 10 Hz por `PASSO_S=0.1`).

```bash
/home/rui/Projetos/quant-lab/.venv/bin/python scripts/auditoria/audita_a9_core.py 2026-11-16
/home/rui/Projetos/quant-lab/.venv/bin/python scripts/auditoria/audita_a9_core.py 2026-11-18
```

### 4.2 Resultado

| sessão | referência | core novo | diff |
|---|---:|---:|---:|
| 2026-11-16 | +1.595 · n=91 · 53 % · med +52,5 | **−98,5** · n=13 · 38 % · med −70,0 | −1.693,5 · −78 trades |
| 2026-11-18 | +914 · n=48 · 54 % · med +45,0 | **+155,5** · n=3 · 67 % · med +124,0 | −758,5 · −45 trades |

Saídas em 16/11 no core: `{alvo: 5, stop: 8}`. Saídas em 18/11: `{alvo: 2, stop: 1}`.

### 4.3 Decomposição — qual componente explica

`scripts/auditoria/decompoe.py` roda a **mesma** simulação (alvo p60 / stop p30 /
custo 7,5 / 1 posição por vez / entrada pela agressão) trocando **só** a
definição de zona:

| zona usada | 16/11 n | 16/11 total | 18/11 n | 18/11 total |
|---|---:|---:|---:|---:|
| Z1 EXPANSIVA (referência) | 13 | +496,5 | 7 | +198,2 |
| Z2 CORE 6000 (rolling, o que roda) | 23 | +249,8 | 7 | +198,2 |
| Z3 CORE dia (estática) | 24 | +16,8 | 8 | −284,5 |

**Leitura:** nenhuma combinação de zona chega a 91 trades. A zona **não é** a
causa principal — é a segunda causa. A causa principal é a **regra de entrada**.

Contagem direta dos snapshots de 16/11 que satisfazem a condição do core:

| estágio | snapshots | % |
|---|---:|---:|
| total | 60.311 | 100 % |
| fora do campo de zona | 46.596 | 77,3 % |
| na borda, mas sem agressão dominante | 12.960 | 21,5 % |
| **passa `decisao_entrada()`** | **755** | 1,3 % |

755 candidatos → só 26 entradas efetivas (o resto foi bloqueado por posição
aberta: mediana de **410 snapshots ≈ 40 s** dentro do trade). O gargalo real é o
`FATOR_AGRESSAO=1.5` combinado com a exigência de lado da borda:

| filtro da entrada | episódios de referência que sobrevivem (16/11) |
|---|---:|
| episódios A7 | 235 |
| … com agressão ≥ 1,5× o oposto | **8,5 %** |
| … com ataque alinhado à borda da zona | **45,1 %** |
| … passando pelos dois (o que o core faz) | ≈ 4 % |

Ou seja: o core exige que a agressão seja simultaneamente **1,5× dominante** e
**do lado da borda**. A referência não exige nem uma coisa nem outra — apostava
só **para onde a fita empurrou**.

### 4.4 Segundo defeito: a janela de zonas

`JAN_MEMORIA = 6000` sobre um dia de 60.311 snapshots cobre **os últimos 14
minutos (10 % do dia)**. No fim da sessão de 16/11 o mid circulou em
171.458–171.678, mas o dia negociou de 170.100 a 173.545. As zonas do core, no
fim do dia, são **todas de baixo** (170.100–170.495) enquanto o preço está em
171.4xx — regiões que não contêm o preço corrente.

| sessão | janela 6000 cobre | faixa da janela | amplitude do dia |
|---|---:|---|---|
| 2026-11-16 | 14 min / 10 % | 171.458–171.678 | 170.100–173.545 |
| 2026-11-18 | 14 min / 17 % | 170.072–170.912 | 170.072–171.432 |

O docstring do `MotorA9` já registra a armadilha oposta (*"com 6000 snaps o
zigzag dava ZERO pernadas"*) e por isso mandou o **zigzag** para o dia inteiro.
**A zona ficou na janela curta** — a correção foi aplicada pela metade.

### 4.5 Custo computacional (não é bug, mas é limite)

`passo()` → `_recalcula()` → `zonas_de(list(self.mids))` refaz a densidade sobre
6.000 mids **a cada snapshot**; `zigzag` refaz o dia inteiro.

| snaps do dia | `passo()` ms | % do ciclo de 100 ms | só `zigzag` |
|---:|---:|---:|---:|
| 6.000 | 2,7 | 3 % | 0,6 ms |
| 40.000 | 7,8 | 8 % | 3,9 ms |
| 83.000 | 15,9 | 16 % | 9,3 ms |
| 120.000 | 28,9 | 29 % | 15,7 ms |

Cabe em 100 ms hoje. A 10 Hz por ~2,3 h o custo acumulado ainda é folgado, mas
não há cache: o mesmo zigzag é refeito 10×/s. Não causa divergência; anotado
para quando o dia inteiro passar de ~300 k snaps.

### 4.6 Dois defeitos de processo encontrados no caminho

**P1 — Split-brain de módulo.** O repo tem **duas** implementações do A9 ao
mesmo tempo, e o `import` decide qual roda:

| arquivo | estado | quem usa |
|---|---|---|
| `winbookcore/estrategia.py` (achatado, 15,9 KB) | porte literal | `import winbookcore.estrategia` → **ganha**, porque módulo vence pacote |
| `winbookcore/compat/estrategia.py` (2,6 KB) | fachada para `SessaoA9` | nunca alcançado por esse nome |
| `winbookcore/aplicacao/sessao.py` | `SessaoA9` (refatorado) | `main.py` via `infra/wiring.py` |

Medido: `MotorA9.__mro__ == ['MotorA9', 'object']` — **não** herda de `SessaoA9`,
ou seja o `compat/` está morto. `main.py` roda `SessaoA9`; qualquer um que
escreva `from winbookcore.estrategia import MotorA9` roda o achatado. Hoje os
dois dão o mesmo resultado (verificado: n=3 / +155,5 idêntico em 18/11), mas é
duas cópias da regra esperando divergir. **O comentário de `AUDITORIA.md` §4
passo 6 — "a fachada mantém os nomes para os 58 testes rodarem contra o código
novo" — não se sustenta: o nome é resolvido pelo arquivo antigo.**

**P2 — O zigzag foi "corrigido" e revertido, e a reversão está certa por
motivo errado.** Dois commits disputaram:

- `a494010` "corrige zigzag" (`tend = 1`, `>`/`<`): docstring afirma *"p60/p30/mediana
  IDÊNTICOS (100/70/90)"* — verdade **só sobre o fixture de dia inteiro**
  (83.114 mids, 10:17–14:46);
- `6b725ae` reverte para `tend = 0` ("porte literal") alegando que corrigir
  tira o A9 do que foi medido.

Medi o efeito nos dois recortes que importam:

| janela | pernadas (literal → corrigido) | p60 | p30 | p50 |
|---|---|---|---|---|
| fixture 18/11 completo (10:17–14:46) | 245 → 339 | 100 → **100** | 70 → **70** | 90 → **90** |
| **backtest 18/11** (09:00–12:15) | 88 → 182 | 121 → **115** | 77,75 → **75** | 105 → **95** |
| backtest 16/11 (09:00–12:15) | 218 → 248 | 95 → **95** | 65,25 → **65** | 85 → 85 |

E rodando a referência inteira com o zigzag corrigido:

| sessão | referência original | mesma referência, zigzag corrigido |
|---|---:|---:|
| 2026-11-16 | +1.595 · n=91 · 53 % | **+1.415** · n=92 · 52 % · med +46,9 |
| 2026-11-18 | +914 · n=48 · 54 % | **+1.089** · n=53 · 57 % · med +82,5 |

**Conclusão:** a reversão (`6b725ae`) é a decisão correta — o A9 medido usa o
zigzag literal, e trocar o estimador exige **re-medir**, não presumir
equivalência. Mas a justificativa registrada ("p60/p30 não mudam") é
**falsa no recorte do backtest**: muda 6 pts no p60 de 18/11. Quem for corrigir o
zigzag depois tem de re-rodar `grade_frequencia.py` e aceitar que os números de
referência passam a ser +1.415 / +1.089.


---

## 5. O que a auditoria NÃO afirma

- **Não** afirma que o A9 é falso. A referência (+1.595 e +914, n=91 e n=48)
  continua sendo a medição válida — ela reproduz no banco migrado.
- **Não** afirma que corrigir o core recupera +1.595. Corrigir a entrada e a
  janela de zona deixa o core **mais perto da definição medidas**; se ele
  reproduz exatamente os números de referência é a próxima verificação
  (§7). Diferenças de grade de snapshot, arredondamento e fuso ainda podem
  desviar alguns pontos.
- **Não** afirma que os +1.595 se sustentam fora das 2 sessões. `04-HIPOTESES`
  já registra: concentração de 58 % nos 5 maiores trades em 18/11, filtro de
  zigzag instável por hora, e nenhum teste em regime lateral. O efeito é
  **nível B**: direção sólida, magnitude desconhecida.
- **Não** afirma que `+155,5 em 3 trades` do core em 18/11 seja algo. n=3 não
  sustenta nada — nem positivo nem negativo.

---

## 6. Divergências — lista acionável

| # | o que | onde | severidade |
|---|---|---|---|
| D1 | entrada exige `comp >= vend * 1.5` **e** lado da borda; referência usa só `comp > vend` | `dominio/a9.py:179-182` + `FATOR_AGRESSAO` `parametros.py:27` | **crítica** — explica ~4 % das entradas vs 100 % |
| D2 | zonas em janela de 6.000 mids (≈14 min) em vez de expansiva do dia | `parametros.py:30` + `sessao.py:141` | **crítica** — zonas fora da faixa do preço corrente |
| D3 | `AGRESSAO_MIN=50` compara com **contagem de ticks**, não com contratos | `parametros.py:26` + `sessao.py:130`; `main.py` conta 1 por tick | média — piso muito mais frouxo que o medido (toda janela de 30 s passa) |
| D4 | janela de agressão fixa de 30 s em vez da duração do episódio | `parametros.py:25` | média |
| D5 | não existe conceito de **episódio** (entrada por snapshot, não por evento) | `SessaoA9.passo()` | alta — muda a amostra (755 candidatos vs 235 episódios) |
| D6 | duas implementações do A9 vivas (`estrategia.py` achatado e `aplicacao/sessao.py`); o `compat/` é código morto | ver §4.6 P1 | alta (processo) |
| D7 | justificativa da reversão do zigzag ("p60/p30 não mudam") é falsa no recorte do backtest | ver §4.6 P2 | média (documentação) |

**D1 e D2 são independentes.** Corrigir só uma não volta ao número de referência:
a decomposição (§4.3) mostra que com zona de referência e entrada do core saem
13 trades, e com entrada de referência e zona do core saem 23–24.

---

## 7. Como reproduzir tudo

```bash
# 1. referência (já validada neste banco)
cd /home/rui/Projetos/win-estrategia/scripts
WIN_DB_PORT=5435 WIN_DB_PASS=SENHA_LOCAL_REMOVIDA \
  /home/rui/Projetos/quant-lab/.venv/bin/python grade_frequencia.py 2026-11-16
# esperado: alvo p60 / stop p30 → +1595 pts | acerto 53% | n=91 | mediana +52.5

# 2. core novo contra o banco
cd /home/rui/Projetos/winbooklab
/home/rui/Projetos/quant-lab/.venv/bin/python scripts/auditoria/audita_a9_core.py 2026-11-16
# esperado hoje: TRADES 13 | total -98.5   (divergente — é o achado)

# 3. decomposição por componente
/home/rui/Projetos/quant-lab/.venv/bin/python scripts/auditoria/decompoe.py 2026-11-16

# 4. custo de passo()
/home/rui/Projetos/quant-lab/.venv/bin/python scripts/auditoria/bench_passo.py
```

Banco: `127.0.0.1:5435`, db `mercado`, user `postgres`
(senha em `winbooklab/.env` → `DB_PASSWORD`).
Janela: `09:00–12:15` local, igual a `win-estrategia/scripts/db.py`.

### Artefatos desta auditoria

| arquivo | o que contém |
|---|---|
| `scripts/auditoria/audita_a9_core.py` | roda o `MotorA9` real contra o banco |
| `scripts/auditoria/decompoe.py` | isola zona (expansiva / 6000 / dia) com entrada fixa |
| `scripts/auditoria/diag_divergencia.py` | compara as três definições de zona e percentis |
| `scripts/auditoria/bench_passo.py` | custo de `passo()` por tamanho de dia |

> `scripts/auditoria/backtest_a9.py` **não é desta auditoria** — apareceu no repo
> durante o trabalho (autor concorrente). Não foi revisado aqui.

---

## 8. Próximo passo (não é meu domínio decidir, é o dado que aponta)

Para o core voltar a rodar **o que foi medido**, D1 e D2 têm de mudar juntos, e
D5 (episódio) é pré-requisito de D1 — sem episódio não há "agressão do episódio".
A verificação de aceitação é objetiva e já está pronta:

> rodar `audita_a9_core.py` em 16/11 e 18/11 e obter **n≈91 / +1.595** e
> **n≈48 / +914** (tolerância a definir: divergência de grade pode deslocar
> alguns pontos; a ordem de grandeza e o n têm de voltar).

Enquanto isso não acontece, **o `stats.total` do app não é evidência sobre o
A9**. Ele mede uma variante mais restritiva que nunca foi testada.

### 8.1 O buraco de teste que deixou isso passar

`pytest core/tests` dá **103 passed, 9 skipped**. Nenhum desses testes compara o
motor com os **números de referência**. `test_paridade_js.py` prova paridade com
o `estrategia.js` — e o `estrategia.js` **não é** o A9 medido: ele já tinha o
`1.5×` e a regra da borda (a referência medida é o Python de
`win-estrategia/scripts/`). Ou seja:

> a suíte prova que o porte é fiel ao **JS**, e o JS não é a especificação
> validada. Paridade com o artefato errado passa verde com a estratégia errada.

O teste que falta é o de aceitação abaixo, e ele não pode ser escrito sem antes
resolver D1/D2/D5 — hoje ele falharia, e é exatamente por isso que ele precisa
existir.

```python
# esboço do teste que falta (não implementado — é do dono do core)
@pytest.mark.parametrize("dia,n_ref,total_ref", [
    ("2026-11-16", 91, 1595),
    ("2026-11-18", 48, 914),
])
def test_a9_reproduz_a_referencia_medida(dia, n_ref, total_ref):
    trades = roda_contra_banco(dia)          # scripts/auditoria/audita_a9_core.py
    assert abs(len(trades) - n_ref) <= 2
    assert abs(sum(t["pnl"] for t in trades) - total_ref) <= 50
```

