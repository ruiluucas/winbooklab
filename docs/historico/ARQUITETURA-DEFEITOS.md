# Arquitetura — defeitos pagos e o que segue aberto

Extraído de `AGENTS.md` em 09/12 para tirar o bug log do contexto de todo agente.
Cada item aqui **já aconteceu** — não é conjectura.

## Dono de recurso (thread, conexão, processo, timer, cache)

Todo recurso que vive além da chamada que o criou precisa de **um dono nomeado** e
um `parar()` que **não minta**.

> `join(prazo)` é **espera**, não garantia. Quem desiste de esperar **mantém a
> referência** — senão ninguém mais consegue esperar de novo.

`Gravador.parar()` fazia `join(5)` e logo `self._thread = None`. Com a thread
travada em I/O, a referência desaparecia: ninguém mais fazia `join`, e como é
`daemon=False` o container só morria no SIGKILL, **perdendo o drain do buffer**.
`Watchdog.parar()` tinha a mesma forma.

| recurso | dono | encerra | teste |
|---|---|---|---|
| thread `gravador` | `banco.Gravador` | `parar(prazo)` — drain final | `test_lifecycle_recursos.py` |
| thread `watchdog` | `infra.Watchdog` | `parar(prazo)` | idem |
| threads book/tick | `adaptadores.Coletor` | `parar()` — recusa órfã | `test_reassinar_*`, `test_ciclo_vida*` |
| conexão Postgres | `banco.Gravador._conecta` | `_derruba()` | `test_shutdown.py` |
| conexão RPyC | `mt5_cliente.ClienteMT5` | `fechar()` | `test_ciclo_vida_conexao.py` |
| conexão WS | `cliente_ws` (picows) | `with` / `close()` | `app/src/nucleo/__tests__` |
| cobertura de fita | `dominio/CursorDeRecuperacao` | `cobertura` (tabela) | `test_recuperacao_no_boot.py` |

**Singletons: não.** Propriedade explícita (objeto que recebe as dependências em
`infra/wiring.py`) é mais fácil de testar e de encerrar.

## Aberto — contador de descarte por teto é único

`Gravador.descartados` soma os dois caminhos: descarte no `_empurra_arquivo` (coleta
mais rápida que o banco) e no `_devolve_arquivo` (banco fora por muito tempo).
Diagnósticos diferentes ("escrita lenta" × "indisponibilidade longa") que hoje se
parecem. Separar é barato (dois contadores); **não foi feito** porque nenhuma
medição mostrou o caso.

## Aberto — fronteira de cobertura não está provada

`ts` do tick é `datetime.now(BRT)`, relógio LOCAL de recebimento
(`adaptadores/mt5.py`); `cursor.agora_s` vem de `_relogio_servidor()`
(`time.time() + _offset_srv_s`), offset medido, não presumido zero. **Não há campo
do tick que seja, ao mesmo tempo, relógio de origem do MT5, em segundos e
contíguo** — `time_msc` é sintético. Logo `max(ts)` como fronteira de cobertura é
uma garantia **falsa**; a garantia real é só o furo visível.

## `+101 ms` regular: pista, NÃO diagnóstico

O padrão (`...014, ...115, ...216`) é regular demais para jitter de rede, mas não
prova origem aritmética. Candidatos abertos: `time_msc` sintético,
arredondamento, cadência de polling, transformação na ponte, ou combinação.
Localizar exige comparar o bruto em cada fronteira — MT5, Python, core, banco —
**sem transformar o dado antes de registrá-lo**.

## Risco diário: verificado × não verificado

**1. `negocios()` indisponível é fail-closed em todos os caminhos.** `FonteMT5.negocios()`
devolve `None` quando a chamada levanta, quando a ponte devolve `dict` de erro, ou
quando não é lista. O guardião monta retrato com `FONTE_INDISPONIVEL` e
`resultado_dia_pts=None`, que **bloqueia** entrada. Nenhum caminho devolve `[]`.

**2. "Dia" é dia civil local e o fuso do servidor nunca é passado.**
`janela_do_dia(agora, fuso_servidor=None)` usa o fuso do processo. `guardiao_risco`
nunca passa `fuso_servidor` → `dia_confiavel` é **sempre False** e o motivo sai em
`motivo_janela`. Honesto, mas a janela pode estar errada. **Aberto.**

**3. Ordem risco-antes-da-entrada só existe por posição no código.** `wiring` chama
`talvez_avaliar()` antes de `decidir.executar()`, mas **não existe teste** que
observe "com o limite atingido, nenhuma ordem chega ao executor". Refatorar a ordem
não seria pego. **Aberto.**

Não validado por dublê: o kill switch contra o MT5 real — negócio de verdade,
`history_deals_get` com o fuso do servidor, conta reconciliada. Exige sessão real.

## Recuperação de fita entre processos

`ultimo_coberto_s` vive no módulo do coletor — sobrevive a `fechar()/reabrir()`, não
ao processo. Um SIGKILL (OOM, reboot, `docker kill`) zerava, e `planejar()` lê 0 como
"começo de sessão": o furo ficava órfão, embora o MT5 o reenviasse de graça.

Desde 05/12 a cobertura é gravada na tabela `cobertura` (~1 write/s) e **semeada no
boot**, antes do laço de tick. Janela exposta a SIGKILL: **até 0,3 s**. Três guardas
no `semear_cobertura`: `None` (primeira sessão) não semeia; valor no **futuro** é
ignorado; valor mais velho que `janela_cobertura_s` não é buscado sozinho.

## Dívida conhecida

- **Código antigo na raiz do pacote**: `banco.py`, `servidor_ws.py`,
  `mt5_cliente.py`, `politica_ws.py`, `cliente_ws.py`. Os `adaptadores/` delegam
  para eles; remoção depois (ADR-0007). `estrategia.py` e `compat/` já saíram.
- **D1 — `trade` tem duas autorias** (`banco.py` DDL e `core/sql/01-schema.sql`),
  alinhadas e travadas por `test_gravador.py`.
- **D2 — `PublicadorDeEstado` mente**: a porta declara `iniciar()`/`parar()`
  síncronos, `PublicadorWS` expõe `iniciar_async()`/`parar_async()`.
- **Healthcheck do compose** prova que o core responde, não que há dado chegando.
- **`research/` não abre fonte**: `SessaoA9(...).ligar("paper")` direto, sobre
  replay — de propósito.
