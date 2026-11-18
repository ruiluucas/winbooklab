# dominio/ — a regra de mercado, pura

**O que é.** Entidades (`Snapshot`, `Tick`, `AgregadoSegundo`, `Lado`) e a
matemática do A9 (`zigzag`, `zonas_de`, `pct`, `decisao_entrada`,
`arredonda_tick`). `a9.py` é função livre de propósito: é conta sobre dados.

**PODE importar:** `dataclasses`, `enum`, `typing`, `math` (stdlib pura).
**NÃO PODE importar:** nada que toque I/O — `psycopg2`, `rpyc`, `websockets`,
`asyncio`, `socket`, `threading`, `time`, `os`, `numpy`. E nada de
`aplicacao/`, `portas/`, `adaptadores/`, `infra/`.

**Por quê.** Se a regra precisar de relógio, rede ou disco para ser escrita
aqui, ela não é regra: é caso de uso. O teste `../tests/test_arquitetura.py`
falha se alguém furar isso.

**Cuidado.** Três comportamentos aqui são **defeitos preservados** do
`estrategia.js`, fixados por teste. Ler `docs/GLOSSARIO.md` §B antes de mexer.
