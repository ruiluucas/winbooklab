# aplicacao/ — os casos de uso

**O que é.** `SessaoA9` (estado da sessão: janelas, posição, trades, modo),
`ColetarSnapshot` (aplica book/tick no estado e na sessão), `DecidirEntrada`
(decide e aplica o efeito pela **porta** de ordem), `montar_estado` (o dict do
contrato do WS), `LigarPonta` (ligar/parar = abrir/fechar a leitura do MT5),
`TratarComando` (ligar/parar + **autorização** de modo real), `GuardiaoRisco`
(limites de perda) e `emergencia.py` (zeragem).

**PODE importar:** `dominio/`, `portas/`, `threading` (lock curto do estado) e
`time`.
**NÃO PODE importar:** `adaptadores/`, `infra/`, `psycopg2`, `rpyc`,
`websockets`, `asyncio`.

**Por quê.** É aqui que a regra fica testável sem infraestrutura. Se um caso de
uso precisar de `rpyc`, a fronteira está no lugar errado: a porta deveria
existir e o adaptador implementar.

**Ponto de atenção.** `SessaoA9` é o **dono único** do estado da sessão. Não
crie uma segunda cópia de `mids`/`ticks` em outro lugar (foi o bug da
auditoria §V3).
