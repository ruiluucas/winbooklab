# INVENTARIO-LEGADO — desintoxicação do winbooklab (09/12/2026)

HEAD de partida `fc6d1a1`; `main` limpa. Custo **10,06 pts** round trip, fonte
`dominio/parametros.py`.

> **Aviso que eu mesmo paguei:** a primeira passada do meu detector de import
> deu 9 “órfãos” no core. **Cinco eram falso positivo** — `main.py` importa
> `Watchdog` e `montar` *dentro* de função (`main.py:45`, `main.py:293`). Os
> números abaixo vêm da segunda passada, com AST visitando `Import` em qualquer
> nível e com busca textual fora de `docs/legado`. Regra para reauditar: **AST
> para módulos, texto para entry `python -m` e para alias de `Field`.**

---

## 1. Classificação, por certeza

### B1 — `contrato/winbook.proto` → **REMOVIDO** (`1ca0524`)

| campo | valor |
|---|---|
| responsabilidade | cópia do contrato binário core→app |
| evidência de ausência | `cmp` contra `proto/winbook.proto`: **diverge no byte 4 da linha 1**; **zero** referências em código, teste, compose, script; o app importa `proto/winbook.json` (gerado do outro) |
| dependências | nenhuma |
| risco | ~0 — o contrato vivo é `proto/` |
| ação | feito |

### A5 — `core/health_core.py` (0 bytes) → **REMOVIDO** (`9c027bd`)

| campo | valor |
|---|---|
| responsabilidade | nenhuma: blob vazio rastreado desde 02/12 |
| evidência | `git cat-file -s a8bc028:core/health_core.py` = **0**; o compose monta `scripts/health_core.py` em `/app/health_core.py` |
| risco | ~0; ninguém lê `core/health_core.py` |
| ação | feito |

### D — COMPATIBILIDADE (não remover, é o que sustenta a migração)

| item | por quê |
|---|---|
| `scripts/lock_ponte.py` (3,1 K) | docstring diz “compat”: delega para `winbookcore.mt5_unico`; anuncia `use python -m winbookcore.mt5_unico` |
| `servidor_ws.py` codec `?codec=` | dois codecs coexistem por ADR-001; remover o JSON quebra cliente antigo sem medição |
| `pub.estado` chave `microestrutura` `None` | chamadores antigos (testes, replay) — opcional de propósito |

### B2 — lógica duplicada entre teste e produção (dívida real, não legado)

| item | evidência | risco de mexer |
|---|---|---|
| `adaptadores/postgres.py::_tick_como_gravador` reimplementa a conversão Tick→dict de `banco.py` | o teste compara as duas; é **diferenciação** (acidental, não intencional) — se `banco.py` muda, postgres.py pode divergir | baixo em teste, mas toca o caminho de gravação |
| `pesquisa`: `limpeza_gap_polars.py` × `limpeza_gap.py` | **intencional** — `test_limpeza_gap_equiv` existe para comparar as duas | nenhum |
| `sessao.py::SessaoA9` × `research/wbl_research/estrategias/a9.py` | o research **importa** o core via `dominio_compat` e **não copia** — está certo (AGENTS §2) | nenhum |

---

## 2. A — MORTO (sem consumidor de produção), fila de decisão

Todos verificados com AST **prod-only** (fora `tests/`, `testes/`, `docs/legado`):

| caminho | L | consumidor em prod | só teste | valor de sinais | ação |
|---|---:|---|---|---|---|
| `dominio/correlacao.py` | 187 | **nenhum** | `test_parcial_ponta_a_ponta`, `test_correlacao_ordem`, `test_comment_alterado_reinicio` | função pura, teste sólido | **B**: remover (o `ADR-0013` já removeu a árvore uma vez; quem lê o diário é `infra/revisao_intencoes`) — **verificar `revisao_intencoes` antes** |
| `dominio/filtros_kalman.py` | 208 | **nenhum** (só `research/fluxo_vp.py`, `research/kalman_prediz`) | `test_kalman_filtros` | **ETAPAS/ESTADO**: R²=3e-5 → **família refutada** | **B**, mas registrado como EV da refutação: apagar a implementação apaga a reprodutibilidade do “não” — mover para `docs/legado/` com o número, não apagar em silêncio |
| `portas/adaptador_coletor.py` | 74 | **nenhum** | `test_adaptador_coletor` | 3 refs (todas de teste) | **A/B**: camada de compatibilidade de transição (o commit `98cdb33` criou `PortaDaEstrategia`); remover junto com o teste se a porta nova o substitui — **não é descartável sem cruzar** `wiring` |
| `cliente_ws.py` | 270 | **nenhum** import AST; **usado por string**: `scripts/health_core.py`, `scripts/auditar_coleta_ao_vivo.py`, `scripts/diag_entrada.py`, `core/tests/test_boot.py` | — | **vivo**: `health_core.py` roda dentro do container para o healthcheck | **F** — não é A; a suspeita de órfão é a armadilha do §“Aviso” |

## 3. E — HISTÓRICO VÁLIDO (preservar, alguns com cuidado)

| item | número | por que fica |
|---|---|---|
| `docs/estrategia/HISTORICO-DE-RESULTADOS.md` | 18 K | registra **o que foi medido e quando**; o custo vigente-à-época está declarado como tal. **Não carrega em contexto de todo agente** |
| `docs/estrategia/ETAPAS.md` | 20 K | as 7 etapas com veredito e arquivo de origem |
| `docs/legado/` | 26,5 MB | ADR-0013/0015: resultado publicado é imutável; errata em documento novo |
| `research/experimentos/journal.jsonl` | 11 linhas | append-only; é o **denominador** da deflação (`REJEITADAS` → limiar 2,19) |
| `core/tests/fixtures/mids_dia_completo.json` | 811 K | trava a referência 18/11 (340 pernas / p60 100 / p30 70) |
| `app/trades/` + `app/mecanismo/` + `app/bm_*/` | **80 MB** de PNG | artefatos das sessões de 16–19/11. **Versionados, imutáveis desde `dee67de` (21/11)**. Ficam como registro **fora de git**: mover para `docs/legado/` (ou LFS). `git` segura 80 MB que nunca mais é lido |

## 4. F — INCERTO: precisa decisão do dono (não é faxina automática)

| item | fato medido | por que não é A |
|---|---|---|
| `app/a9book.html` (202 K), `a9candles.html` (94 K), `bookmap_a9.html` **7,6 MB**, `c16.html`, `zzig.html`, 20 PNGs na raiz do `app/` | estáticos; o Vite serve `dist/`; nenhuma referência | o próprio `AGENTS` cita `app/trades`, não os HTMLs. Se são análise → E; se não → git |
| `app/{bm_final,bm_mpl,bm_zoom,bookmap_entradas,bookmap_grad,bookmap_pngs}` (≈33 MB) | **0 referências** em código/doc/teste | resultado de pesquisa visual → E, fora de git |
| `app/teste-ui/` (2 arquivos, 200 K) | 1 referência: `app/scripts/smoke.js` | vivo enquanto o smoke rodar |
| `tools/{ddl_probe,bench_indices_tick,dedup_chave_tick}.py` | rodam contra o banco aberto (`ddl_probe` abre `.env` e o DSN) | one-off de auditoria — E; **não são entrypoint** do stack |
| `research/` com `wbl_research` sem consumidor prod | rede de segurança do harness; o **research importa o core**, não o contrário (AGENTS §2) | manter |

## 5. Contexto de agente (o §4 do pedido) — o que está errado hoje

| # | arquivo | defeito | severidade |
|---|---|---|---|
| G1 | `AGENTS.md` (468 L / 28 KB) | é o **único contexto carregado em toda sessão** e mistura 4 camadas: mapa (§1-2), invariantes (§3), armadilhas já pagas (§6), dívida (§7) e o **histórico de medição** (§0 “o que a medição diz hoje”, com data de 05/12) | **alto** — o histórico que envelhece é o que faz o agente tratar 10,06 como novidade/erro e cita `GUIA-RAPIDO.md` (arquivo inexistente) |
| G2 | `docs/INDICE.md` | apontava 3 arquivos inexistentes (`VISAO.md`, `CAPTURA.md`, `PROTOCOLO.md`) | **alto** — é o primeiro arquivo lido pelo agente; corrigido (`b020984`) |
| G3 | `docs/arquitetura/README.md` × `docs/estrategia/README.md` × `ESTADO.md` | “**sete** famílias”, “**cinco** famílias” (ESTADO) e **12** linhas em `REJEITADAS` — três números para o mesmo denominador | **médio** — é o tipo de divergência que o `HISTORICO` já custou caro (E1) |
| G4 | contagens de teste em 4 documentos | AGENTS “108 test_*.py”, INDICE “1.327 passando”, ESTADO “107 arquivos / 1050 casos”; **medido hoje: 145 arquivos, 1.177 passed + 21 skipped** | **médio** — nenhum dos 4 números é reproduzível sem o comando |
| G5 | `docs/operacao/ROTINA.md` | diagnóstico aponta `indice.json` → hoje só existe em `docs/legado/visual_v3/replay/...`; `teste-ui` está em `app/teste-ui/` | **baixo** |
| G6 | `docs/reestruturacao/PLANO-MESTRE.md` | “1.327 passando”, “130 passam” no harness | **baixo** — mesmo defeito de número estático que ele mesmo denuncia em outra passagem |

### Hierarquia proposta (não implementada — é decisão sua)

```
AGENTS.md                mapa + invariantes + como rodar/testar   (≤150 linhas)
docs/arquitetura/        como é feito, README indexando
docs/estrategia/         HIPOTESES (estado) + REJEITADAS (contagem) + RESEARCH
docs/ESTADO-ATUAL.md     só contagens medidas, com o comando ao lado
docs/historico/          = docs/legado (imutável, nunca carregado em todo contexto)
```

Regra de ouro para não reincidir: **qualquer número em documento operacional
carrega o comando que o produz** ou é marcado `(registro — não vigente)`.

## 6. Saiu da dependência, ficou no repo

| item | estado |
|---|---|
| `numpy` | saiu do `requirements.txt` (com comentário e medição), **mas** `core/tests/test_escala_posicao_unica.py` e ~28 outros testes importam `numpy`/`pandas` |
| `pandas` | idem |
| `protobuf` | não está no requirements; `proto_gerado/winbook_pb2.py` explode sem ele — 3 testes de contrato não collection |
| `polars` + `pyarrow` | só research; 4 arquivos de teste de equivalência exigem `polars` (e `pyarrow` para o conversor) |

**Consequência prática:** `AGENTS.md §4` promete “`pytest tests -q` sem Docker,
MT5, Windows ou banco”. Falso: sem `numpy`, `pandas` e `protobuf` **não há
collection**. O comando que realmente funciona está no §7 abaixo.

## 7. Reprodução (o que eu rodei)

```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r core/requirements.txt pytest ruff numpy pandas protobuf polars
.venv/bin/ruff check core/python research core/tests   # All checks passed!
.venv/bin/python -m pytest core/tests -q               # 1177 passed, 21 skipped  (74 s)
.venv/bin/python -m pytest research/testes -q          # 150 passed, 5 skipped   (13 s)  ← com pyarrow
```

Medido nesta rodada (venv criado do zero em `/home/rui/Projetos/winbooklab/.venv`,
Python 3.12.16): `requirements.txt` sozinho **não collection**; com as quatro
bibliotecas de teste instaladas, tudo verde.

Custo de ambiente medido: com o `requirements.txt` sozinho, a suíte **não
collection** — o `README` e o `AGENTS` precisam citar essas 4 bibliotecas como
pré-requisito de teste.

## 8. O que NÃO foi tocado, de propósito

- `research/` inteiro (85 arquivos): é o laboratório; “morto para produção” é
  o normal ali e é o lugar onde o experimento negativo vive.
- `core/tests/` (145 arquivos, 24.410 linhas): há teste de família **refutada**
  (`test_kalman_filtros`, `test_ofi_normalizado`, `test_e5_ofi_ancora`,
  `test_e2_spread_duplo`, `test_exaustao_rastreador`). Remover em lote apaga
  a reprodutibilidade do “não”, que é o resultado do projeto. Decisão caso a caso.
- `docs/legado/`, `journal.jsonl`, fixture de 811 K: E por regra.
- `app/` (80 MB de PNG/trades): decisão de onde mora o histórico é sua — se for
  `docs/legado`, é um `git mv` de 80 MB; se não, é LFS.

## 9. Fila priorizada (o que eu faria em seguida)

| p | ação | ganho | risco |
|---|---|---|---|
| 1 | `app/`: tirar 80 MB de PNG de git (LFS ou `docs/legado/`) | clone de ~5 s deixa de ser ~2 min | **0** |
| 2 | `AGENTS.md`: cortar §0 (histórico com data) para `docs/historico/`; deixar ≤150 linhas | menos contexto velho | **0** (só doc) |
| 3 | unificar a contagem de famílias em `REJEITADAS` (12) e corrigir os 4 docs ambíguos | remove contradição de contexto | 0 |
| 4 | `correlacao.py` + `adaptador_coletor.py`: cruzar `revisao_intencoes`/`wiring` e remover com teste | −260 L | **médio** — portas tocadas por `98cdb33`; PR próprio com teste que morde |
| 5 | `filtros_kalman.py`: mover para `docs/legado` com o número (R²=3e-5) | −208 L, mantém E | **baixo** |
| 6 | fixar as 4 bibliotecas de teste num `requirements-dev.txt` | AGENTS §4 passa a ser verdade | 0 |
