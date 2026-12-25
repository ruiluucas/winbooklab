# Relatório consolidado — Frentes independentes da auditoria v3 (2026-12-25)

Base: `main` @ `5d52821`. **Produção intocada** (`git diff` vazio; só `docs/SPEC_SHM.md` e
`docs/auditoria_v3/` são novos). **Sem commit** (aguarda revisão do usuário).
Ambiente: `.venv` Python 3.12.16, pytest 9.2.0, ruff 0.17.6, Node v26.15.0; hypothesis ausente.
Nada em `research/` (não existe no working tree) foi tocado; leituras de congelados só por `git show`.

## Tabela — Fase | WBL | Artefato | Status | Evidência (nº/saída real) | Bloqueio/Gate p/ integração

| Fase | WBL | Artefato | Status | Evidência real | Bloqueio/Gate |
|---|---|---|---|---|---|
| **0** | — | `docs/auditoria_v3/FASE0_TRIAGEM_LEGADO.md` | **feito** | 20 arquivos de teste/apoio de `821e5d4^`; **333 casos** (67 `def test_` py incl. 1 parametrize→41 casos; 266 `it/test` TS); 1 script manual (`smoke.js`) extra; classificação APROVEITÁVEL/OBSOLETO/SUSPEITO por arquivo; **nenhum cobre WBL-001,002,004,005,006,007,008,010**; WBL-003 só layout; WBL-009 reafirmado | Fase 0 é triagem; não é gate verde. Nada restaurado ao repo. Aprovar o que reaproveitar |
| **1** | 001..004 | `docs/SPEC_SHM.md` (252 l.) + `docs/auditoria_v3/fase1_shm/` (shm_model.py, shm_model.js, dois workers, `shm_model_test.js`, `test_fase1_shm.py`, `EVIDENCIA.txt`) | **feito** | pytest `12 passed, 2 xfailed strict` (xfail: WBL-003/WBL-004 no protocolo atual); node `shm_model_test.js` 9 checks OK; concorrência real Python-escreve/Node-lê e vice-versa; `EVIDENCIA.txt` 51 linhas | Gate p/ produção: spec aprovada pelo usuário; implementar revalidação pós-cópia + contador de saltos (fase 1 de produção) |
| **2** | 005 | `docs/auditoria_v3/fase2_relogios/FASE2_RELOGIOS.md` | **feito (spec)** | Tabela canônica de relógios verificada em código (`mt5.py:98/201` `datetime.now(BRT)`; `mt5.py:199-200` `perf_counter_ns`; `time_msc` venue; `server_time` só `coletor.py:225`; `recovery_time` **não existe**); matriz de 8 testes determinísticos | nenhum; sem código novo |
| **3** | 009 | `docs/auditoria_v3/fase3_lado/FASE3_LADO.md` | **feito (spec)** | `Lado.ASK=1/BID=2` (`lado.py:5-11`); `lado_das_flags` mascara `BUY|SELL`→0 (`lado.py:20-27`); numeração real do ladder = índice enum 0..N−1 (`banco.py:226-231`); **não existe** o 0..4/5..9 no código (só em research congelado); spec P-BOOK stateful (4 propriedades por deltas) | nenhum; sem código novo |
| **4** | 006..008 | `docs/auditoria_v3/fase4_ifr/oraculo_wilder.py` + `test_ifr_oraculo.py` + `EVIDENCIA.txt` | **feito, incompleto na origem** (subagente C interrompido; eu concluí) | pytest **15 passed, 4 xfailed strict** (WBL-006 ×2, 007, 008); V-A **28.40297256293212 = oráculo exato**; V-B repo **50.0 vs Wilder 34.419551934826885**; `_ganho_perda([Fechado(0,0,11), Fechado(1,10,10)],1) = (0.0,0.0)`; `ifr_atual()` 100.0 antes e depois do close cair (spec daria 35.135135135135144); `bloqueia_por_ifr(1,None) = False` (spec: True); `FILTRO_IFR` default False | Gate: confirma WBL-006/007/008 contra o código atual; implementar falha na fase 4 |
| **5** | 010 | `docs/auditoria_v3/fase5_persistencia/FASE5_PERSISTENCIA.md` | **feito (spec)** | `_TickParaGravador` lê `.sym` (`postgres.py:48-70`) vs `Tick.symbol` (`mercado.py:50`); chave de idempotência divergente 3 vs 4 colunas (`01-schema.sql:27-28` vs `banco.py:146-147`); `book_delta_v2` (`01-schema.sql:54-68`) **nunca escrito** | nenhum; sem código novo |
| **6** | — | `docs/auditoria_v3/fase6_replay/FASE6_REPLAY.md` | **feito (spec)** | Blueprint determinismo (clock injetável só em `publicar_estado.py:25`/`portas/saidas.py:23`; **fingerprint inexistente** = gap; custos reais `5.00+2.56+2.50+0.00 = 10.06`, `CUSTO_SEM_SPREAD=5.06` — sem dupla contagem) | nenhum; sem código novo |
| **8** | — | `docs/auditoria_v3/fase8_mutacao/FASE8_MUTACAO.md` | **feito (inventário)** | Contagem real: **17 testes**, **174 mutantes** (=177 spans − 3 `_orig`), **97 mortos / 77 sobreviventes**; artefato **fora do repo** em `~/.hermes/.../mutcheck/` (sujeito à poda de 24h); `risco.py` sha256 = `core/dominio/risco.py`; 77 sobreviventes seguem **não classificados** | **Bloqueio**: artefato fora do repo → preservar versionado antes das Fases 0-7 |
| **9** | — | `docs/auditoria_v3/fase9_estatistica/FASE9_LEDGER.md` | **feito (spec)** | Leitura somente-leitura de `4af135a` (`runs_manifest.jsonl` 610 linhas; 16 manifestos; `auditoria_pre_registro.json` com 2 achados abertos; inconsistências: `area` 3× "area_5" vs 18× "5"; `cost_pts` 3 valores; `placebo_val/p_val_raw` com NaN); spec Stage 0 ledger append-only; nota PBO computável ≠ informativo (N=15 exploratório) | nenhum; sem código novo |

## Verificação cruzada (Onda 2)

- `env -u PYTHONPATH .venv/bin/python -m pytest docs/auditoria_v3 -q` → **27 passed, 6 xfailed** (1.09 s)
- `node docs/auditoria_v3/fase1_shm/shm_model_test.js` → 9 checks OK ("todos os checks node OK")
- `.venv/bin/ruff check docs/auditoria_v3/` → All checks passed
- `git status --short` → só `?? docs/SPEC_SHM.md` e `?? docs/auditoria_v3/`; `git diff --stat` **vazio**
- `research/` não existe; congelados (`pre_registro_H1.md`, `runs_manifest.jsonl`, `paralelo_10`) não existem no working tree e não foram restaurados (só lidos via `git show 4af135a`)

## (a) Achados críticos — reproduzidos vs não reproduzidos

Reproduzidos contra o código atual (testes `xfail(strict=True)` + evidência):
- **WBL-006** — V-B: repo 50.0 vs Wilder 34.419551934826885; `_ganho_perda` (0,0) com delta close −1.0
- **WBL-007** — `ifr_atual()` 100.0 antes/depois do close corrente cair de 117→90 (spec: 35.135135)
- **WBL-008** — `bloqueia_por_ifr(1, None) == False` (spec: True); `FILTRO_IFR=False` default
- **WBL-003** — corrida demonstrada por simulação de interleaving; leitor atual aceita corpo novo sob etiqueta velha
- **WBL-004** — leitor atual salta de seq 1 para 6 sem contador de saltos (`descartados==0`)
- **WBL-001/002** — `CursorDeRecuperacao.confirmar()` avança sem `tem_dado` (repro direta, já no doc v3)

Não reproduzidos / somente spec (nohum teste de execução):
- WBL-005 (relógios) — divergência confirmada por leitura de código, não por execução
- WBL-009 (lado) — colisão numérica confirmada por leitura; sem teste de round-trip ainda
- WBL-010 (wrapper `.sym`) — fragilidade de contrato (não é falha comprovada; sem repro de persistência errada)

## (b) Divergências reais encontradas no repo (paths, níveis, flags, 17/174)

1. **Doc v3 tem a série do V-A errada**: escrita "15 descidas 114..100 (114−k, k=1..15)" produz **37.695238**, não 28.40297. A série real (do `numerical-validation-qr.md`) é `[100+i for i in range(15)] + [114-(i-14) for i in range(15)] + [100]*15` = 100..114 depois **128..114** depois 100×15 → 28.40297256293212. (Corrigido só no `oraculo_wilder.py`; o doc v3 aprovado não foi editado.)
2. **`server_time` e `recovery_time` não existem** como campo no domínio/schema; `server_time` só como função `agora_servidor` (`coletor.py:225`). `t_recv_ns = perf_counter_ns()` é monotônico local (não comparável entre processos/reinícios).
3. **Ladder**: o código usa índice enum 0..N−1 (`banco.py:226-231`); a numeração 0..9/10..19 existe só em `research/` congelado (`4af135a`), não no código.
4. **Chave de idempotência do tick diverge**: `01-schema.sql:27-28` (symbol,time_msc,t_recv_ns) vs `banco.py:146-147` (symbol,time_msc,t_recv_ns,ts).
5. **`book_delta_v2`** (`01-schema.sql:54-68`) nunca escrito por Python.
6. **Fingerprint de replay não existe**; `gerar.py` não aceita relógio injetável.
7. **`pytest.ini` do legado** usa `[rpytest]` (typo) e `workers=4` — config inválida.
8. **17 testes / 174 mutantes / 97 mortos / 77 sobreviventes** — contagem real confirma o doc v3; porém o artefato está **fora do repo** (`~/.hermes/profiles/quant/cache/scratch/mutcheck/`, poda de 24h).
9. **Inconsistências nos manifestos de `4af135a`**: `area` 3× "area_5" vs 18× "5"; `cost_pts` 3 valores distintos (0.0/2.56/7.56); `placebo_val/p_val_raw` com NaN; 2 achados abertos em `auditoria_pre_registro.json`.

## (c) Proposta de ordem de commit e gate da Fase 1 em produção

Ordem sugerida de commit (docs/artefatos primeiro, sem produção):
1. `docs/SPEC_SHM.md` + `docs/auditoria_v3/` (este relatório incluído) — um commit só de documentação/evidências.
2. (depois, à parte) Fase 1 de produção: implementar no protocolo SHM a **revalidação pós-cópia do `seq`** e o **contador de saltos**; gate = os 2 `xfail` (WBL-003/004) virarem **pass** e o teste concorrente Python+Node rodar contra o modelo real; `SPEC_SHM.md` aprovada.
3. Fase 4 de produção: corrigir o sinal do IFR (close-to-close) e `ifr_atual`; gate = V-B repo = 34.41955 e `ifr_atual` = 35.135 (xfail → pass), `bloqueia_por_ifr(None)` = True com `FILTRO_IFR=True`.

Sem commit automático; aguardando revisão do usuário. Nenhuma produção alterada nesta rodada.

---
*Nota: o item WBL-009 do doc v3 diz "Lado.ASK=1, BID=2" (confirmado); a docs v3 "WBL-009" continua
como estava; o número do nível do ladder (0..N−1) é a numeração que existe em código.*

## Errata V-A (após revisão do usuário) e confirmação do V-B

- **V-B bate literalmente texto × oráculo** (conferido): doc v3 `[100,101,…,113, 113, 90]` = 14
  subidas `100..113` + `113` + `90` → `[100..113, 113, 90]` (len 16) = `V_B_CLOSES` em
  `oraculo_wilder.py:86`; oráculo 34.419551934826885, repo 50.0, n=14, ticks `ag.empurra(m*60+1,p)`
  para cada + `ag.empurra(16*60+1, 90)`. **Sem divergência texto×código no V-B.**
- **ERRATA V-A (no texto do doc v3 aprovado):** a tabela do Entregável 7 envoca V-A como
  "15 descidas 114..100 (`114−k`, k=1..15)". Essa série produz **37.695238483242946**, não
  28.40297. A série real (repro do `docs/research/numerical-validation-qr.md` e que dá
  28.40297256293212, batendo exato com o repo) é:
  `[100+i for i in range(15)] + [114-(i-14) for i in range(15)] + [100]*15` = 100..114, depois
  **128..114** (não 114..100), depois 15×100. Corrigido no `oraculo_wilder.py` (comentário e
  `_closes_v_a`) e mantido no doc v3 por estar aprovado/congelado; a errata fica aqui.
- **Fase 6 — origem do `+2.50`:** é `CORRETAGEM_PTS=2.50` (`parametros.py:14`), não resíduo;
  `SLIPPAGE_PTS=0.00`. A régua `2.56/7.56` do pré-registro congelado (`4af135a:...:62,132`) é
  **B3 passivo/ativo** (2.56 emol; 7.56 passivo+spread) — omite spread/corretagem retail;
  descrever em `FASE6_REPLAY.md §6`; não somar 10.06 com 7.56 (dupla contagem).
- **Fase 3 — `0..N−1` × schema:** o produtor (`banco.py:222-231`) grava `nivel = enumerate(ladder)`
  (índex concatenado 0..N−1, `lado∈{1,2}`); **não existe** "lado=2 BID 0..9 / lado=1 ASK 10..19" no
  código — só no pré-registro congelado (`pre_registro_H1.md:28-30`). Ver `FASE3_LADO.md §4`; o
  contrato de tipos deve fixar `nivel_por_lado = 0..n−1` (recomendado, opção b) ou documentar a
  chave `(lado, nivel)` (opção a = atual). O schema (`01-schema.sql`) não tem CHECK de faixa.
- **Fase 0/8/9:** `821e5d4^` porque `821e5d4` é o commit que apaga os testes (parent `fba84f9` os
  contém); backup externo do artefato de mutação em `fase8_mutacao/backup_mutcheck/` (cópia,
  sem rodar mutação; sha256 de `risco.py` = `a4ec4a3f…` = `core/dominio/risco.py`); **`runs_manifest_10.jsonl`
  (+452, N_global=1.062) NÃO existe neste repo** — nenhum commit/objeto/disco tem `paralelo_10`;
  fica como **débito histórico declarado** do Stage 0 ledger (a rodada terminou sem commit;
  `N_global` válido hoje é 610; só somar 452 após contagem verificada).
