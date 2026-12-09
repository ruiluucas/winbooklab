# PLANO-MESTRE — Reestruturação do WinBookLab

**Fase 0 concluída em 09/12/2026.** HEAD `c2db1b6`. Branch `main`.

Documentos desta fase:
- `BASELINE-FASE0.md` — inventário e números medidos antes da investigação
- `CORRECOES-FASE0.md` — o que os subagentes erraram e foi rejeitado
- este plano

**Regra de leitura:** todo número abaixo é MEDIDO ou declarado como
HIPÓTESE. Onde não há medição, está escrito que não há.

---

## 1. DIAGNÓSTICO

### 1.1 O problema não é falta de arquitetura. É falta de dado.

O sistema tem arquitetura suficiente para o que ele consegue provar hoje. O
que ele **não tem** é dado para provar qualquer coisa:

| | quantidade | suficiente para |
|---|---:|---|
| pregões medidos | **2** (08/12, 09/12) | nada estatisticamente |
| trades por dia | 4 a 40 | nada |
| regimes | 2 (lateral +50, alta +610) | nada |

Para detectar +0,10R com sd de sessão ≈ 1R são necessárias **~64 sessões**
(aritmética de poder). O portão exige `MIN_SESSOES = 20` e a métrica pedida
exige mais que isso. **Nenhuma estratégia pode ser aprovada hoje, nem uma
boa.** Esse é o teto real do projeto.

### 1.2 O segundo problema é de dinheiro, não de código

Três P0 verificados, em ordem de gravidade:

**P0-1 — Posição real órfã invisível no boot.** Provado com teste que falha:
`revisao_intencoes.py:38` faz `if not pendentes: return []` **antes** de
consultar `positions_get`. Se o processo cai depois do retcode 10009 e antes
de gravar no diário, existe posição aberta na corretora, o diário está limpo,
e o core sobe achando que está zerado → a próxima entrada **dobra a exposição**.
Dois testes em `core/tests/test_p0_reconciliacao_boot.py` falham hoje.
Este é o único achado que pode gerar perda financeira imediata.

**P0-2 — O coletor grava 24 h/dia.** `adaptadores/coletor.py` tem **zero**
ocorrências de feriado/pregão/weekday. O único filtro de sessão do projeto
está em `research/cache_parquet.py:63-65`, **depois** do banco. Todo tick de
lapso da corretora entra no dataset bruto.

**P0-3 — Custo divergente.** Corrigido nesta rodada: `fluxo_estrutural.py`
definia `C_PASSIVO = 2.56`, que é só o emolumento (falta corretagem 2,50).
Agora importa do core. Isso muda os resultados da sessão:

| dia | n | líquido com o custo errado | **líquido correto** |
|---|---:|---:|---:|
| 08/12 | 40 | +5,39 | **+2,89** |
| 09/12 | 20 | −14,56 | **−17,06** |

### 1.3 O terceiro problema é o erro estatístico

O projeto trata trades do mesmo pregão como amostras independentes
(`portao.py:73-76`, `relatorio.py:114-116`). Numa sessão com 65 trades, o t
pode estar inflado ~8×. A correção (bootstrap de blocos) **já existe** em
`research/edge_gatilho_cru.py:55-70` — mas é arquivo órfão, não está no
caminho oficial.

Consequência prática: o "alpha +0,65" que a sessão calculou com controle
pareado de n grande usou o controle **errado** (sorteio no dia todo,
`fluxo_estrutural.py:563-579`), não o pareado por horário que existe em
`motor_v2_microestrutura.py:566-581`.

### 1.4 O quarto: nada foi testado no que decide o resultado

Os testes cobrem o harness (130 passam). Não cobrem o que produz o número:
controle pareado, `relatorio.py`, `_separa_holdout`, consistência de custo.
O código que decide não é testado; o que não decide é.

---

## 2. ARQUITETURA-ALVO

A direção do documento está certa, mas **o gargalo não é microsserviço** —
é contrato. A proposta consolidada:

```
┌─ CAPTURA (processo wbl-core) ────────────────────────────┐
│  FonteMT5 → CalendarioDeSessao → Coletor → Gravador      │
│  · calendário puro, testável, bloqueia fora de sessão    │
│  · duas barreiras: pré-processador + Gravador.aceita()   │
│  · NÃO importa estratégia. NÃO sabe que existe pesquisa. │
└──────────────────────────────────────────────────────────┘
                      │ TimescaleDB (fonte de verdade)
┌─ PESQUISA (processo separado) ───────────────────────────┐
│  Banco → Sessao → RunnerDeExecucao → EstrategiaCanonica  │
│  → Portão estatístico → Journal imutável                 │
│  · sem MT5. sem captura. roda com banco ligado.          │
│  · UMA estratégia; hipóteses rejeitadas no journal       │
└──────────────────────────────────────────────────────────┘
┌─ DESKTOP (Electron) ─────────────────────────────────────┐
│  WS → store → Bookmap (Canvas 2D) + replay               │
│  · não calcula quant. consome resultado pronto.          │
└──────────────────────────────────────────────────────────┘
```

**A separação captura×estratégia já existe** — `WBL_ESTRATEGIA=nenhuma`
permite coleta pura. Mas foi feita **por dentro do mesmo processo**, e a
`EstrategiaNula` derrubou o core 3× no boot por violar o contrato do
consumidor. O que falta não é mover de processo: é **definir o contrato**.

### Alternativas rejeitadas

| alternativa | por quê não |
|---|---|
| Protobuf no WebSocket | **medido**: 0,22% de 1 core de CPU, payload 10,6 KB, 10 Hz. PB economiza 9% de bytes e serializa **21% mais lento** em Python. Não se paga. |
| WebGL no Bookmap | gargalo é CPU (sorts, `toLocaleTimeString` 7×/quadro, cópia O(2000) do ring a 10 Hz), não fill-rate. WebGL não remove nenhum desses. |
| Graphify | útil como mapa cross-language, mas é ferramenta externa que muda o sistema e gera `graphify-out/`. Adiado; o AST próprio resolveu. |
| Microsserviços | dois processos com contrato claro bastam. Mais que isso é custo operacional sem retorno. |
| Reescrever o harness | 130 testes verdes. O problema são 4 lacunas pontuais, não o desenho. |

---

## 3. DECISÕES RECOMENDADAS

| # | decisão | base |
|---|---|---|
| D1 | **Coletar antes de programar.** Nenhuma fase de estratégia antes de N ≥ 20 pregões. | poder estatístico: 64 sessões para +0,10R |
| D2 | **Corrigir o P0-1 antes de qualquer go-live.** | pode dobrar exposição |
| D3 | **Custo: fonte única no core**, 5,06 passivo / 10,06 mercado. Proibido literal em research. | achado desta sessão |
| D4 | **t por sessão**, não por trade. Bootstrap de blocos, integrado ao portão. | `portao.py:73-76` |
| D5 | **Controle pareado por horário**, extraído para biblioteca e testado. | hoje `fluxo_estrutural.py:563-579` sorteia no dia |
| D6 | **Journal em disco desde a 1ª tentativa.** Hoje `k=1` sempre → deflação desligada. | `relatorio.py:123-126` |
| D7 | **Uma estratégia canônica: nenhuma, declaradamente.** A reestruturação começa do zero, e o documento registra as 7 famílias rejeitadas como ponto de partida. | decisão do mantenedor |
| D8 | **Protobuf: NÃO.** Cortar `volPorSegundo` em 30% (1 h) entrega mais que a migração inteira. | benchmark medido |
| D9 | **TradingView: apagar `app/renderer/`** (5.100 linhas mortas). O React já não usa. | `main.js:84-85` é o único consumidor, como fallback |

---

## 4. PLANO DE IMPLEMENTAÇÃO

Ordem por dependência real, não por número de fase do documento.

### Bloco A — Dinheiro (antes de tudo)
| # | tarefa | dep | esforço |
|---|---|---|---|
| A1 | Corrigir P0-1: boot consulta `positions_get` sempre | — | 2 h |
| A2 | Teste de órfã sem pendente (já escrito, falhando) | A1 | feito |
| A3 | Gate `alvo > CUSTO` na entrada | — | 1 h |

### Bloco B — Dado (paralelo ao A)
| # | tarefa | dep | esforço |
|---|---|---|---|
| B1 | `dominio/calendario_sessao.py` puro + feriados B3 versionados | — | 1 d |
| B2 | `PreProcessadorSessao` no coletor | B1 | 4 h |
| B3 | `Gravador.aceita()` como 2ª barreira idempotente | B1 | 3 h |
| B4 | Timestamps: `t_recv_ns` real, `t_ponte_ns` da ponte | — | 4 h |
| B5 | Retirar filtro de pregão do `cache_parquet` (o banco já vem limpo) | B2,B3 | 1 h |

### Bloco C — Estatística (depois de A e B)
| # | tarefa | dep | esforço |
|---|---|---|---|
| C1 | `avaliacao/inferencia.py`: t por sessão + bootstrap de blocos | — | 4 h |
| C2 | Extrair controle pareado para biblioteca + teste | — | 3 h |
| C3 | Journal obrigatório; falhar se ausente | — | 2 h |
| C4 | Selo `selar()/verificar()` do pré-registro | C3 | 3 h |
| C5 | Custo unificado: remover constantes locais de research | — | 2 h |

### Bloco D — Contrato captura×estratégia
| # | tarefa | dep | esforço |
|---|---|---|---|
| D1 | `portas/estrategia.py` (Protocol + ContextoDaEstrategia) | — | 4 h |
| D2 | `ColetarSnapshot` chama o Protocol, não a interface legada | D1 | 6 h |
| D3 | Fábrica de estratégias substitui `if/elif` do wiring | D1 | 2 h |
| D4 | Remover `_CURSOR_RECUPERACAO` global | — | 2 h |

### Bloco E — Desktop
| # | tarefa | dep | esforço |
|---|---|---|---|
| E1 | Apagar `app/renderer/` + vendor TradingView | — | 1 h |
| E2 | `volPorSegundo` como inteiro ×10 (30% menos payload) | — | 1 h |
| E3 | `contrato.estado` passa a consumir microestrutura | — | 3 h |
| E4 | Guarda de ordem no `useReplay` (`seq` monotônico) | — | 2 h |
| E5 | Bookmap: P95/teto incremental, labels cacheados | — | 1 d |

### Bloco F — Depois de N ≥ 20 pregões
| # | tarefa | dep |
|---|---|---|
| F1 | Deflação de Sharpe, walk-forward, análise por regime | ≥ 20 sessões |
| F2 | Escolher a estratégia canônica | ≥ 20 sessões |
| F3 | Protobuf — **só se** a cadência subir para 100 Hz | medição nova |

**Total estimado até F: ~10 dias de trabalho.** Mas F não depende de código:
depende de tempo de pregão. 20 pregões são ~4 semanas de coleta.

---

## 5. MATRIZ DE TAREFAS

| # | bloco | prioridade | responsável | dep | status |
|---|---|---|---|---|---|
| A1 | Dinheiro | **P0** | eu | — | **aberto** |
| A2 | Dinheiro | P0 | eu | A1 | teste escrito, falhando |
| A3 | Dinheiro | P1 | eu | — | aberto |
| B1 | Dado | **P0** | eu | — | aberto |
| B2 | Dado | P0 | eu | B1 | aberto |
| B3 | Dado | P0 | eu | B1 | aberto |
| B4 | Dado | P1 | eu | — | aberto |
| B5 | Dado | P1 | eu | B2,B3 | aberto |
| C1 | Estatística | P1 | eu | — | aberto |
| C2 | Estatística | P1 | eu | — | aberto |
| C3 | Estatística | P1 | eu | — | aberto |
| C4 | Estatística | P2 | eu | C3 | aberto |
| C5 | Estatística | **P0** | eu | — | feito nesta rodada |
| D1 | Contrato | P1 | eu | — | aberto |
| D2 | Contrato | P1 | eu | D1 | aberto |
| D3 | Contrato | P2 | eu | D1 | aberto |
| D4 | Contrato | P1 | eu | — | aberto |
| E1 | Desktop | P2 | eu | — | aberto |
| E2 | Desktop | P2 | eu | — | aberto |
| E3 | Desktop | P2 | eu | — | aberto |
| E4 | Desktop | P1 | eu | — | aberto |
| E5 | Desktop | P2 | eu | — | aberto |
| F1-F3 | Futuro | P3 | eu | N≥20 | bloqueado por dado |

---

## 6. CRITÉRIOS DE ACEITAÇÃO

Uma fase só fecha quando o critério passa **medido**:

**Bloco A**
- [ ] teste de órfã sem pendente passa (hoje falha)
- [ ] nenhum caminho de entrada com `alvo ≤ CUSTO`

**Bloco B**
- [ ] `SELECT count(*) FROM tick WHERE ts fora de 09:00-18:25` = 0
- [ ] feriado simulado não grava uma linha
- [ ] reconexão não duplica (`count = count distinct`)
- [ ] `t_recv_ns ≠ t_ponte_ns` em pelo menos 99% das linhas

**Bloco C**
- [ ] t por sessão < t por trade quando ρ > 0 (teste com dados sintéticos)
- [ ] journal ausente ⇒ relatório **falha**, não usa `max(1, ...)`
- [ ] `rg 'C_PASSIVO|C_MERCADO' research/` retorna só imports do core
- [ ] controle pareado tem teste e pareia por horário

**Bloco D**
- [ ] `ColetarSnapshot` não referencia `empurra_tick`/`empurra_snapshot`
- [ ] adicionar estratégia = registrar, não editar wiring
- [ ] nenhum `global` mutável no coletor

**Bloco E**
- [ ] `rg -i tradingview` no repo = 0
- [ ] payload do frame < 8 KB
- [ ] troca rápida de bloco no replay nunca mostra o anterior

**Global**
- [ ] suíte 100% verde
- [ ] nenhuma regressão financeira (custo, P&L, reconciliação)

---

## 7. RISCOS

| risco | prob | impacto | mitigação |
|---|---|---|---|
| **Coletar 20 pregões leva 4+ semanas** | certa | alto | começar hoje; é o caminho crítico |
| Interrupção da coleta (queda de máquina, MT5, ponte) | média | alto | lacunas medidas; alerta de sessão perdida |
| Corrigir o P0-1 e introduzir ordem duplicada | baixa | catastrófico | teste com executor falso antes de real |
| O calendário B3 estar errado em feriado móvel | média | médio | tabela versionada + hash + teste de feriado 2026 |
| Retrabalho por "estratégia canônica" sem dado | alta | médio | D7: começar do zero, declarado |
| Subagentes alucinarem achados | **confirmado (2 de 6)** | médio | toda afirmação verificada contra o código antes de virar tarefa |

O último risco não é hipotético: **dois subagentes erraram e os dois erros
foram pegos por verificação**. O P0 do custo paper era falso (o código tem
razão, documentada); a premissa de 2,56 que **eu** passei a eles era falsa.
Sem checagem, os dois teriam virado trabalho.

---

## 8. O QUE ESTE PLANO NÃO FAZ

- Não trata a reestruturação como condição para ter alpha. **A restrição é
  dado, não código.** Corrigir tudo acima não cria edge nenhum.
- Não promete aprovar uma estratégia em 30 dias.
- Não migra para Protobuf, WebGL, Graphify ou microsserviços.
- Não reescreve o harness. Corrige quatro pontos.
- Não recupera a A9. Ela fica como referência histórica.

**O resultado válido já obtido nesta série é `[PASS]`.** Sete famílias
medidas, todas rejeitadas, agora com o custo certo e mais negativas do que
se pensava. Isso é informação, não fracasso.
