# adaptadores/ — onde o mundo real entra

**O que é.** `FonteMT5`/`ExecutorMT5` (RPyC), `GravadorPostgres`/`LeitorPostgres`
(batch em TimescaleDB) e `PublicadorWS` (servidor WebSocket). Cada um
**implementa uma porta** e traduz formato de fora ↔ entidade de domínio.

**PODE importar:** `portas/`, `dominio/` e as bibliotecas concretas
(`rpyc`, `psycopg2`, `websockets`).
**NÃO PODE importar:** `infra/` (quem monta é o wiring) nem ser importado pelo
domínio ou pela aplicação.

**Por quê.** Todo detalhe sujo — nome de coluna, `tk.sym` vs `Tick.symbol`,
retcode do MT5, envelope JSON — mora aqui. O domínio não deve saber que o banco
chama o campo de `sym`.

**Cuidado.** Estes adaptadores vestem o código original (provado em produção) —
não o reescrevem. O transporte RPyC e o gravador em lote **não foram
reimplementados** de propósito; ver `docs/DECISOES.md` (ADRs 0001–0011).
