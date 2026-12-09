# ESTADO — snapshot único do projeto (09/12/2026)

> Absorve `ESTADO_CONSOLIDADO` (20/11), `ESTADO_REAL_20261120` (20/11), `RESUMO_PARA_ANALISTA`
> (20/11). Números medidos: `docs/estrategia/HISTORICO-DE-RESULTADOS.md` · método: `METODO-E-BECOS.md`.
> Leitura para terceiro: este arquivo basta; os outros dois são para decisão.

## Série de 08–09/12/2026: cinco famílias de filtro, nenhuma paga

Testado em 08/12 (dia completo, 1,44 M ticks) e 09/12 (manhã, coleta limpa). Custo 5,06 pts/op.

| sensor / filtro | resultado | veredito |
|---|---|---|
| **gatilho de agressão 30 s (a base de tudo)** | +0,36/op, t=+0,05, bootstrap IC95 [−10,15; +15,66], **percentil 64** do controle aleatório | **não carrega informação** (`c4cd515`) |
| Kalman: resíduo do impacto do OFI (absorção) | R² = 3e-5, IM 0,0017 nats (7× o viés, mas 30× abaixo do necessário) | não prediz na escala do custo (`70c1263`) |
| as 3 camadas da `fluxo_vp` (estrutura, direção, Kalman) | 0 de 8 combinações melhoram o gatilho cru | nenhuma cria edge (`7d6422e`) |
| as 3 travas da A9 (direcional, 2 s, nível VP) | 0 de 7 combinações; ligadas pioram de −866 para −1.021 | desligadas por flag (`08c8f34`) |
| Hurst por DFA em volume bars | reversão (H<0,414) teve **n=3**; tendência **n=0** nos dois dias | sem amostra, não responde (`fefe48e`) |
| **cadeia de Markov do book L1** | estado 8: **+1,76 pts** treino → **+1,10 pts** no TESTE 09/12 (n=46.001, sem reestimar) | **sinal REAL e OOS estável** — mas 3,6 pts curto |
| fill passivo no topo do book | 91,8 % de fill (teto), corta 5 pts de custo: estado 8 sai de −8,62 para **−3,62** | ainda não paga (`ee3ea7e`) |

**Conclusão da série:** o único sinal que sobrevive fora da amostra é o **desequilíbrio do book
L1** (~1,5 pts em 15 s, ordenação idêntica nos dois dias). O custo de 5,06 pts não é coberto nem
com fill passivo. O problema deixou de ser "achar o filtro" e passou a ser **usar o único sinal
que existe** com custo compatível.

## Situação em cinco linhas

1. **Nenhum mecanismo testado tem edge líquido.** M1 é significativo e **negativo**, M2 perde
   do placebo, **M3 e M4 refutados** (`docs/estrategia/HIPOTESES.md`, que é a fonte do estado de
   hipótese: M3 +0,58 IC cruza zero e inverte entre dias; M4 inverte com o horizonte).
   Exaustão: `[PASS]` (alpha +2,65 não vence custo 10,06).
2. **Único achado a sobreviver a dado novo:** a A9 na ficha original (nível `B`, +1.595 e
   +914, acerto 53–54 %, robusta a custo até 12 pts) — mas **como roda** ela compra no topo
   do range de 60 s e perde dinheiro. O problema é execução, não o sinal.
3. **Conta de day trade encerrada em 06/11/2026** (zerada, −R$ 304 em 20 ops). Nada opera.
4. **A9 não fecha — RESOLVIDO EM PARTE (08/12/2026).** A discrepância de −1.693,5 pts entre a
   referência e o core era **preenchimento no mid**: `SessaoA9` sem `latencia_execucao_ms` abre a
   ordem no MID, e o mid não é preço tocável (numa venda o book oferece o bid). Medido no dia
   08/12: `167.497,5` registrado contra `bid 167.500 / ask 167.505` — 5 pts abaixo do mid.
   Corrigido no wiring, no adaptador de pesquisa e no backtest (`4deae2f`, `f8b58a5`).
   Com o bid, o dia 08/12 dá **65 trades, −1.194,0 pts, −18,37/op, 36,9 % de acerto**;
   com o mid dava −578,3 / 42,6 %. Reproduzido por duas implementações independentes.
   O registro −938,6 continua sem reproduzir.
5. **Gargalo é dado, não código:** 1 ativo, 3–4 dias de um único regime, dias corrompidos.
   Em 08/12 o banco tem **um único dia** de `tick`/`book`.

| item | status |
|---|---|
| exaustão (v2 e produção) | `[PASS]` — não dispara em produção, alpha zero na série nova |
| absorção | `[REFUTADO]` — o +43,5 (t=3,00) cai a +25,5 e cruza zero sem 3 eventos |
| A5b — resposta de fluxo | `[REFUTADO]` 02/12 — look-ahead de 100 %; com entrada correta, ruído |
| A9 ficha original | `B` — único candidato de reteste |
| A9 como roda | `[REFUTADO]` — 08/12 com fill correto: −18,37/op, 36,9 % de acerto (t = −1,78) |
| A9 — mecanismo | **adverse selection**: aposta em reversão na borda da zona; o preço rompe em **63 %** dos casos (36,9 % a favor) |
| 20+ hipóteses secundárias | refutadas (HISTÓRICO §C.5–C.7) |

## Instrumento e infraestrutura

WIN (mini-índice B3) intraday, tape reading. Coletor Python → TimescaleDB (porta **5435**) →
app Electron/React; MT5 via Wine + ponte RPyC (**18812**). Book de 5 níveis/lado, agressor
**inferido** (`flags_tick = 0`). Container `wbl-core` porta **8765**; testes core 107
arquivos `test_*.py` (1050 casos passando com DSN); app 38 arquivos `.test.ts`.
Limites da fonte: 5 níveis (BTG retail), polling não evento,
sem cancelamento vs execução, ts local — ver `docs/estrategia/DOUTRINA.md`.

**O que existe hoje (`research/`):** harness que reusa o A9 do core (`wbl_research/`), 17
arquivos de teste, `SessaoA9` (não `MotorA9`), `RastreadorMicroestrutura`, e os scripts operacionais em `scripts/`:
`controle_pareado_microestrutura.py`, `calibrar_microestrutura.py`. (Os antigos
`remedida_exaustao.py` e `rastreador_na_serie.py` **não existem mais** — saíram
com a limpeza de legado.) Código morto saiu da árvore
(DECISOES ADR-0013); **resultado de pesquisa é a exceção** e ficou em `docs/legado/`.

## Dados

- **Variedade é o gargalo:** 36.601 s de 3 dias seguidos = **um regime**. Mais segundos dos
  mesmos dias não resolve; rede neural com 59 exemplos decora (LSTM refutado por isso).
- **Perdido:** 23–26/11 (volume do TimescaleDB apagado, 01/12). v2/v3 não reproduzem do bruto.
- **Corrompido:** 19/11 (4.882 snapshots, 4.882 sem topo). **Nunca usar.**
- **Falhas:** 24/11 (bateria, 09:47–10:31) · 26/11 (5 lacunas, maior 09:27–09:35).
- **Contagem divergente:** 13,3 h/4 dias (20/11) vs **10,8 h de pregão real** vs 14,1 h com
  blocos ≥10 min — as três datas ficam em HISTÓRICO §E.
- Critério de elegibilidade (do operador, não do analista): bloco contínuo ≥ **10 min** com
  tick **e** book; evento inteiro dentro do bloco; janela **10h–17h**; ausência de dado
  exclui, **lacuna de preço não**. Não existe critério "90 % de cobertura" (foi inventado).

## O que falta — em ordem

1. **Coletar variedade:** ≥6 dias válidos de regimes diferentes com blocos ≥10 min (tick e
   book). A meta de 28 h em 6 dias foi calibrada para um efeito que não existe: a exaustão
   exige **~58 pregões** (2.730 eventos) e 7,6 pts exige **~21 dias**; menos horas por dia,
   mais dias. 15 pts ≈ 5,3 dias (n=125).
2. **Reancorar o A9** (`SessaoA9`, `abre = self._ts`) e retestar p60/p30 **fixo** em 5+ sessões
   novas com custo **10,06**.
3. **Teste honesto da absorção:** "absorção fora da VA em **rompimento**", ≥10 dias,
   `flags_tick` medido, split por dia.
4. **Congelar a Fase 1** (hash + data) — bloqueada enquanto o custo tinha 3 cenários; agora
   há um número corrigido (10,06) e o histórico preserva os antigos.
5. **Só então** holdout/walk-forward. Nunca antes de 6 dias.

## O que NÃO fazer

Não citar −938,6 nem +621 como resultado · não tratar segundos como observações
independentes · não reportar a melhor célula de varredura · não escolher threshold olhando o
resultado · não abrir holdout com 3 dias · não confundir significância com rentabilidade ·
não tratar o Holm de 4 clusters como robustez · não usar 19/11 em nada.

## Artefatos

HISTÓRICO §A–E (números) · `METODO-E-BECOS.md` (doutrina + pareado) · `RESEARCH.md` (portão
do harness: 20 sessões, 100 trades, deflação) · `docs/estrategia/DOUTRINA.md` (limites da fonte; absorveu o antigo `DOUTRINA-HERDADA.md`) ·
`DECISOES.md` (ADRs) · `docs/legado/ETAPA*.md` (relatórios de etapa) · `docs/legado/base/`
(dados medidos de 20/11). Rodar gráficos com `env -u PYTHONPATH` e o venv do quant-lab.
