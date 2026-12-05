# portas/ — as interfaces que a aplicação exige do mundo

**O que é.** `Protocol`s: `FonteDeMercado`, `RepositorioDeBook`,
`RepositorioDeTrades`, `LeitorDeHistorico`, `ExecutorDeOrdem`,
`PublicadorDeEstado`, e o tipo `Relogio` (relógio injetável para testar janelas
de 30 s sem dormir).

**PODE importar:** `dominio/` e stdlib de tipagem (`typing`, `datetime`).
**NÃO PODE importar:** `adaptadores/`, `aplicacao/`, `infra/`, nem `psycopg2`,
`rpyc`, `websockets`.

**Por quê.** A porta é o contrato que permite trocar MT5 por outra corretora, ou
Postgres por arquivo, **sem tocar na regra**. Um `import` de biblioteca concreta
aqui destruiria exatamente essa propriedade.

**Como saber se acertou.** Se o dublê em `core/tests/dubles.py` passa em
`isinstance(x, Porta)` e o adaptador real também, o contrato está honesto.

**Ponto de atenção (D2).** `PublicadorDeEstado` declara `iniciar()`/`parar()`
síncronos, mas `PublicadorWS` expõe `iniciar_async()`/`parar_async()`. É contrato
que mente — ou a porta vira async, ou o adaptador satisfaz o nome.
