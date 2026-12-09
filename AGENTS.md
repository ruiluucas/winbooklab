# AGENTS.md — mapa e regras do winbooklab

Laboratório de microestrutura do **WIN** (mini-índice B3): transforma book e fita do
MT5 em sinal no instante em que o dado chega e arquiva depois, fora do caminho.

**O projeto não tem alpha.** Infra parcial, pesquisa empírica negativa. Antes de
abrir experimento, leia `docs/estrategia/HIPOTESES.md` — várias famílias já foram
refutadas com número, e repetir com o mesmo desenho não é rigor.

## Documentação: dois lados vivos, um histórico

| lado | pasta | governa | envelhece quando |
|---|---|---|---|
| arquitetura | `docs/arquitetura/` | como é construído e opera | o sistema muda |
| estratégia | `docs/estrategia/` | o que foi testado, medido e sobrou | a tese muda |
| histórico | `docs/historico/` | bug log e medições datadas — **só quando a tarefa pedir** | nunca se reescreve |

Teste para saber onde um fato mora: *"se a estratégia mudar, a frase deixa de ser
verdade?"* Se sim, é estratégia — mesmo que pareça técnica.

```
custo do round trip      -> estratégia (premissa de execução, muda com a corretora)
zigzag com/sem defeito   -> estratégia (define QUAL estratégia foi medida)
LOTE_SEG = 0,1 s         -> arquitetura (durabilidade do dado)
camadas hexagonais       -> arquitetura
```

## Por que existe / as duas trilhas

Gerar alpha a partir da microestrutura, em segundos a poucos minutos. **Não é HFT.**
Nenhuma estratégia é confiável se a integridade do dado não está demonstrada, e
nenhuma é alpha só porque deu lucro histórico.

| trilha | pergunta | estado |
|---|---|---|
| **A — confiabilidade do dado** | o que o MT5 entregou chegou íntegro ao banco? | em andamento; pré-requisito da B |
| **B — descoberta de alpha** | o experimento mostra edge, ou ruído e overfitting? | parada até A fechar |

Toda sessão de engenharia deve aproximar o projeto da pesquisa de alpha. Sessão que
só adiciona teste e refactor é manutenção — e a manutenção é mais confortável que a
pesquisa, que dá "não" ao fim de uma semana.

## O desenho

```
[host] MT5 (Wine) ──RPyC :18812──▶ [core] ColetarSnapshot → SessaoA9 → decisão
                                        │                          │
                                        ├── publicar_estado ──▶ WS :8765 ──▶ app
                                        └── Gravador (lote 0,1 s) ──▶ TimescaleDB (arquivo)
```

Memória é a fonte de verdade na sessão; o banco é o registro — a decisão nunca
espera I/O. Estratégia e coletor são o **mesmo** processo.

## Onde fica o quê

```
core/main.py                   entrypoint (PID 1 no container): orquestra o ciclo
core/python/winbookcore/
  dominio/                     regra PURA: a9 (+a9_incremental), parametros, mercado,
                               lado, risco, realizado, microestrutura, rastreador
                               NÃO importa nada de fora (nem numpy)
  portas/                      Protocol: FonteDeMercado, ExecutorDeOrdem, Estrategia…
  aplicacao/                   casos de uso: sessao, decidir_entrada, ligar_ponta,
                               publicar_estado, tratar_comando, guardiao_risco
  adaptadores/                 mt5, coletor (2 threads), postgres, websocket, historico
  infra/                       config (pydantic-settings) + wiring (composition root)
  banco.py · servidor_ws.py · mt5_cliente.py · politica_ws.py · cliente_ws.py
                               código original na raiz do pacote (dívida D1)
core/tests/ · core/sql/01-schema.sql
research/                      harness que REUSA o core (dominio_compat), nunca copia
scripts/                       start.sh, stop.sh, health_core.py, rotina pós-pregão
app/src/                       Electron+React: nucleo/ (TS puro), componentes/, hooks/
bridge/server.py               ponte RPyC no Wine (:18812)
proto/winbook.proto            ÚNICO contrato do canal core→app (app lê o .json gerado)
```

Dependência aponta só para dentro: `infra → adaptadores → aplicacao → portas → dominio`.
Exceção conhecida: `adaptadores/*` importa o código original da raiz (`..banco`, `..servidor_ws`).

## Invariantes (o teste morde; não "conserte o teste")

| # | regra | onde |
|---|---|---|
| 1 | lado 2 = BID, lado 1 = ASK (convenção MT5) — inverter troca compra por venda em silêncio | `dominio/lado.py`, `test_arquitetura.py`, `nucleo/contrato.ts` |
| 2 | `vol_down` **não** distingue execução de cancelamento — limitação do dado, não bug | `core/sql/01-schema.sql` |
| 3 | `paper` não gera ordem em caminho nenhum; `real` exige `CONFIRMO` **e** `MT5_ALLOW_TRADING=1` | `decidir_entrada.py`, `test_cadeados_de_dinheiro.py` |
| 4 | custo vem **só** de `dominio/parametros.py` (`SPREAD+EMOL+CORRETAGEM+SLIPPAGE`); nunca escrever o total literal | `parametros.py`, `test_e1_custo_real.py` |
| 5 | uma posição por vez | `aplicacao/sessao.py` |
| 6 | zigzag causal, defeito do JS corrigido (`tend=1`); 18/11 = **340** pernas, p60/p30 **100/70** | `dominio/a9.py`, `test_referencia_a9.py` |
| 7 | `arredonda_tick` é half-up (97,1 % dos mids terminam em .5) | `dominio/a9.py` |
| 8 | a decisão nunca lê o banco (o boot funciona com DSN morto) | `test_boot.py` |
| 9 | contrato WS: `ts` em segundos, `pernadas` é contagem, `ladder` bid primeiro | `publicar_estado.py`, `nucleo/contrato.ts` |
| 9b | "ligado" só com `ponte=ligada` **e** `ativo=true` | `ligar_ponta.py`, `nucleo/operacao.ts` |
| 10 | domínio não importa de fora; aplicação não importa adaptador | `tests/test_arquitetura.py` (AST) |

## Rodar e testar

```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r core/requirements-dev.txt

.venv/bin/ruff check core/python research core/tests
.venv/bin/python -m pytest core/tests -q        # 1124 passed, 21 skipped (~75 s)
.venv/bin/python -m pytest research/testes -q   # 150 passed, 5 skipped
cd app && bun run test:ts && bun test tests/ && bun run smoke
```

`core/requirements.txt` **não basta**: `numpy`, `pandas` e `protobuf` (e `polars`,
`pyarrow` para o research) não estão nele e sem eles a suíte não coleta —
`requirements-dev.txt` existe para isso.

`test_paridade_js.py` é **SKIPPED** neste checkout (`node` e `estrategia.js`
ausentes): verde ali não significa nada. O JS vive em `docs/legado/referencia/`.

Teste novo: regra → `test_estrategia.py`; caso de uso → `test_aplicacao.py` (dublês
de `tests/dubles.py`); costura → `test_boot.py` ou `test_pipeline.py`.

## Antes de mudar código

**Nenhuma segunda fonte de verdade.** Se já existe algo que "faz quase o mesmo",
use o existente — ou apague o antigo no mesmo commit.

| antes de… | procure em |
|---|---|
| função/script | `rg 'def nome'`; veja se é entry `python -m` (o `grep` de import não acha) |
| configuração | `infra/config.py` é a única leitura de env (por alias de `Field`) |
| contrato | `app/src/nucleo/contrato.ts` é o dono |
| documento | `docs/`; se repetir, apague o outro no mesmo commit |

`docs/reestruturacao/_audita.py` e `_audita_simbolos.py` listam módulo e símbolo
sem consumidor de produção. Rode antes de afirmar que algo está morto: import
**dentro de função** e entry `python -m` são os dois falsos positivos clássicos.

Duplicação **acidental** elimine; **intencional** preserve (`postgres.py` delega
para `banco.py` de propósito). DRY cego no caminho de captura custa tick.

**Alteração cirúrgica:** edite o que a tarefa pede; sem abstração antes da segunda
ocorrência; prefira apagar a adicionar. Antes de encerrar: `ruff check` passa,
`pytest -q` passa sem pipe, e todo `# noqa: PLR...` tem justificativa no comentário.

## Armadilhas já pagas (detalhe em `docs/historico/`)

- `mt5linux.MetaTrader5` **sobe container**; o transporte é `rpyc.classic` direto.
- RPyC serializa por conexão → duas conexões/threads (book e tick).
- MT5 emite ticks fora do pregão: descartar fora de 09:00–18:25. Não é bug do coletor.
- **O fuso está certo: não investigue.** (`TZ=America/Sao_Paulo` no compose.)
- `join(prazo)` é espera, não garantia: quem desiste mantém a referência.
- Book, tick, agregado e decisões na MESMA transação, cada decisão em `SAVEPOINT`.
- Banco fora no start não impede subir; o drain final não pode re-enfileirar.
- Leilão é mantido: book com um lado vazio não é descartado a priori.
- `book_1s` já foi nome de VIEW no banco antigo: aqui é `book_seg`.

## Comandos que não se inventa

```bash
ss -lnt | grep -E ':(3000|8001|8765|5435)$'   # quem está usando a porta
docker compose logs -f --tail=100 core        # log vivo do core
psql "$DSN" -c "select count(*) from book"    # arquivo morto
scripts/start.sh --status                     # o que está de pé
```
