# FASE 0 — Baseline medido

Registro do que foi **medido** antes dos subagentes, para o plano-mestre poder
contrastar. Tudo aqui é MEDIDO nesta máquina, em 09/12/2026, HEAD `c2db1b6`.

## Inventário de código (429 arquivos .py/.ts/.tsx, sem venv/node_modules)

| área | arquivos | linhas |
|---|---:|---:|
| `core/python/winbookcore` | 54 | 15.281 |
| `research` | 80 | 16.102 |
| `app/src` | 128 | 12.087 |
| `scripts` | 17 | 4.138 |
| **produtivo total** | **279** | **47.608** |

Peso de infraestrutura (não é código do projeto):
`.venv-audit` 741 MB · `node_modules` 482 MB · `app/node_modules` 284 MB.

O `research/` tem mais linhas que o core. Numa fase que quer **uma** estratégia,
esse é o número que importa: 16 mil linhas de pesquisa para produzir zero alpha.

## Documentação

- `AGENTS.md`: 468 linhas
- `docs/`: 10.489 linhas em markdown
- Estrutura atual: `arquitetura/`, `estrategia/`, `legado/`, `DECISOES.md`
- **Ausente** vs alvo do documento: `docs/operacao/`, `docs/decisoes/` (ADRs separados)

## Estado de testes

- `1252 passed, 20 skipped, 0 failed` (medido hoje após `c2db1b6`)
- Suíte em `core/tests/`, `research/testes/`, `app/tests/`
- `core/tests/test_trava_tamanho_ruff.py` (9 testes) é trava legítima de dívida

## Estado dos dados

| dia | ticks | linhas de book | parquet |
|---|---:|---:|---:|
| 2026-12-08 | 1.438.634 | 4.628.880 | 11,9 MB |
| 2026-12-09 | 1.028.420 | 3.656.920 | 8,6 MB |

**Dois dias.** Novembro não existe no banco (verificado por `SELECT ts::date`).
Walk-forward e OOS estatisticamente válidos são **impossíveis** com N=2.

## Custos (fonte única: `core/python/winbookcore/dominio/parametros.py`)

| régua | pontos por round trip |
|---|---:|
| passivo (BTG + RLP) | **2,56** |
| a mercado | **7,56** |

O documento do mantenedor citava 10,06. Está **desatualizado** — decisão do
mantenedor nesta sessão: usar o medido.

## Estado de estratégia

**Nenhuma canônica.** Decisão do mantenedor: a reestruturação começa do zero.

Famílias testadas e reprovadas (todas medidas, todas registradas):

1. fila do topo L1
2. OFI multinível
3. Markov L1
4. Hurst / DFA
5. Fluxo + Volume Profile
6. trailing ATR
7. estrutura (queda/LVN) + parede L2 + absorção — caiu para 4 e 2 trades,
   acerto 0,0%, grade de 12 células sem nenhuma candidata

A9: reprovada (melhor gatilho +2,65 contra custo). Mantida como referência
histórica, **não** como base de desenho.

## Estado da captura

`wbl-core` roda com `WBL_ESTRATEGIA=nenhuma` (`EstrategiaNula`) — coleta pura,
`ativo=False`, nenhuma ordem. `MT5_ALLOW_TRADING` default `0`.

A separação captura×estratégia **existe**, mas foi feita por dentro do mesmo
processo, não por desenho. A `EstrategiaNula` derrubou o core 3× no boot por
violar o contrato do consumidor — o que prova que o acoplamento é real.

## Auditoria de integridade 09/12 (janela 09:00–13:00)

- 884.885 ticks, 100% com `flags`
- 94% de cobertura book/tick
- RTT p50 5,43 ms · p95 98,93 ms · p99 150,33 ms
- 147.781 snapshots · **5 lacunas, 29,2 s** (0,02% da janela)
- 2 das 5 lacunas foram causadas por restarts do core durante a sessão
