# Auditoria dos testes

Medido com `_audita_testes.py` (read-only). Números de 09/12/2026.

## O retrato

| | |
|---|---|
| arquivos de teste | **164 .py + 31 .ts/.js** |
| testes | **1.138 (`test_` no core) + 269 (vitest app)** |
| linhas de teste | **26.682** contra **16.308** de código de produção (1,64×) |
| mais antigos | 21 arquivos de 18–23/11 (antes do front-end React e das remoções) |
| mais recentes | 24 arquivos de 09/12 |

## 1. Sobreposição real (3 casos)

Só 3 nomes de teste aparecem em 2 arquivos, e **todos são duplicação de propósito**:
`test_exposicao_acima_do_limite_zera` (risco puro × guardião integrado),
`test_e_mais_rapido` e `test_igualdade_aceita_deque_com_maxlen` (as duas versões
incrementais, que existem para provar equivalência). **Não mexer.**

Nos 1.138 testes do core, dois blocos grandes cobrem o mesmo assunto por ângulos
diferentes e não são sobreposição acidental:

| área | testes | veredito |
|---|---:|---|
| microestrutura + perfil de volume + integração | 69 | núcleo vivo (alimenta o WS), mas cobre **família refutada** — 36 testes são de `microestrutura.py` isolado |
| OFI (normalizado, âncora, sem alocação) | 25 | **família refutada** (`REJEITADAS`: correlação +0,29) |
| travas do A9 (desligadas por medição) | 17 | mantém a família reabrível — é o argumento a favor da permanência |
| exaustão / absorção | 8 | refutado, mas é o mecanismo mais documentado |
| paridade JS | 3 | **todos SKIPPED** neste checkout |

## 2. Testes que citam coisa que não existe mais

**2 arquivos**, e ambos são o mesmo caso: `test_estrategia.py` e `test_paridade_js.py`
citam `estrategia.js`, que vive em `docs/legado/referencia/`. O `test_paridade_js.py`
pula inteiro (não há `node` + JS no checkout). **Não quebram** — mas o
`AGENTS.md` já diz que verde ali não significa nada.

Nenhum teste importa módulo removido (verificado por AST contra os 61 módulos vivos).

## 3. Arquivos que não são teste (helpers/fixtures)

| arquivo | linhas | status |
|---|---:|---|
| `test_mt5_unico.py` | 548 | **nome engana**: 0 funções `test_` — é fixture/ponte usada por outros 3 arquivos |
| `test_queda_fluxo.py` | 171 | idem, 0 `test_`, helper |
| `_mordida/_cursor_antigo.py` | 329 | **cópia congelada** do cursor antigo, usada por `test_mordida_cursor_volume.py` para provar que o novo morde — isso é **intencional**, é o teste da mordida |
| `ponte_falsa.py` / `ponte_falsa_ticks.py` / `relogio_falso.py` / `dubles.py` | 772 | helpers legítimos |
| `ponte_standalone.py` | 19 | entry manual documentado no `core/README.md` — não é coletado |

**Ação:** renomear `test_mt5_unico.py` e `test_queda_fluxo.py` para `_mt5_unico.py`
/ `_queda_fluxo.py` é barato, mas quebra imports em 3 arquivos. Deixado como dívida
documentada — não é bugs, é nomenclatura.

## 4. Testes velhos que auditam algo que já não existe — o caso `e*`

Os 6 arquivos com prefixo `e` são **auditorias de achados** (E1 custo, E2 spread,
E3 stop, E4 latência, E5 OFI, E6 holdout). Cada um foi escrito para provar que um
defeito foi corrigido:

| arquivo | o achado ainda existe? | ação |
|---|---|---|
| `test_e1_custo_real.py` | **sim**: custo continua com fonte única; é invariante 4 | manter |
| `test_e2_spread_duplo.py` | não (corrigido em 09/12) | manter — é o teste que impede a regressão |
| `test_e3_stop_por_ciclo.py` | não (corrigido) | manter |
| `test_e4_latencia_livro.py` | não (corrigido) | manter |
| `test_e5_ofi_ancora.py` | não, e a **família é refutada** | candidato a mover para histórico |
| `test_e6_holdout.py` | não, e o **holdout já foi substituído por split por dia** | candidato a revisar |

**Não removi nenhum**: cada `e*` é a trava que impede o defeito de voltar. O que está
errado não é o teste, é o nome `e5`/`e6` não dizerem que a família foi refutada —
e o teste continuar verde dá a impressão de que aquele mecanismo ainda importa.

## 5. Mais velhos (18–23/11) — o que olhar

| arquivo | data | por que revisar |
|---|---|---|
| `test_shutdown.py` | 18/11 | o SIGTERM mudou em 05/12 (drain do gravador); conferir se cobre o caso novo |
| `test_schema_insert.py` (280 L) | 21/11 | D1: `trade` tem duas autorias — o teste compara DDL × schema |
| `test_virada_dia.py` | 21/11 | virada de dia no coletor mudou com `CursorDeRecuperacao` |
| `test_fila_snapshots.py` | 23/11 | fila com teto; removida a compat, vale reler |
| `test_reassinar_ponta.py` | 23/11 | reabertura/backoff mudou em 07/12 |

Nenhum foi tocado desde então e **todos passam** — o que os torna candidatos ao
buraco que mais custa: teste verde que não morde mais porque o código ao redor
mudou. A pergunta não é "ainda passa?", é "se eu reverter a correção de 05/12,
ele fica vermelho?". Só isso prova.

## 7. Mordida medida (`_mordida.py`)

Injetar o defeito e exigir vermelho — o critério do dono ("teste de correção
provado por mordida"). Só estes dois foram provados agora:

| teste | hoje | com defeito injetado | veredito |
|---|---|---|---|
| `test_e1_custo_real.py` | 4 passed | `SPREAD_PTS 5.00 -> 3.00` → **2 failed** | **MORDE** |
| `test_e4_latencia_livro.py` | 4 passed | `getattr(..., "latencia_livro_idx")` renomeado → **2 failed** | **MORDE** |

Achado de brinde, e é o mais útil da rodada: **`test_n2_tick_fora_de_ordem.py`
dá 6 passed sozinho e 4 failed dentro do processo do harness.** É dependência de
**ordem de import** — o teste passa ou falha conforme o que já foi importado antes
dele. Um teste com essa propriedade não pode ser usado como evidência num
`pytest -n` (é exatamente o que o `addopts` do repo usa). Fica registrado, não
corrigido: corrigir exige achar o estado global que ele toca.

### Armadilha de ferramenta — custou 4 rodadas e quase corrompeu o repo

O `_mordida.py` escrevia o defeito no arquivo real e restaurava. Consequências
medidas: `parametros.py` ficou com `SPREAD_PTS = 3.00` **e o `git status` limpo**,
porque o `.pyc` velho continuou servindo o valor errado depois do restore —
`test_e1` acusou 2 failed em três rodadas seguidas e eu quase reportei "o teste
está quebrado". Duas tentativas seguintes com `shutil.copytree/symlinks=False`
escreveram por cima da origem de novo: copytree **segue** o symlink.

Desenho final (o único que passou): `copytree` de `core/`, `research/` e do
`pytest.ini` para um `mkdtemp`, checagem `realpath(alvo) == abspath(alvo)` antes
de escrever, pytest com `PYTHONPATH` da cópia, e `git status` de `core/`/`research/`
como asserção no fim. Passou: os dois casos MORDE, md5 das fontes idêntico antes
e depois.

Regra que fica: **teste de mordida nunca escreve no repo** — cópia real, e a prova
de que não escreveu é o `git status` no final do próprio script.

## 6. Recomendação

1. **Mover `test_e5_ofi_ancora.py`** para junto da família refutada (ou marcar no
   docstring "OFI refutado — este teste protege a âncora, não a tese").
2. **Injetar defeito** nos 5 arquivos de nov/23 para provar que ainda mordem — é o
   que o dono já pediu uma vez ("teste de correção provado por mordida").
3. **Renomear** `test_mt5_unico.py`/`test_queda_fluxo.py` (nome engana: 0 testes).
4. **Não remover** os testes de família refutada sem antes decidir se a família
   continua documentada como código. Hoje ela continua.