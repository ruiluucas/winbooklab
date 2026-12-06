# dominio/ — a regra de mercado, pura

**O que é.** Entidades (`Snapshot`, `Tick`, `AgregadoSegundo`, `Lado`) e a
matemática do A9 (`zigzag`, `zonas_de`, `pct`, `decisao_entrada`,
`arredonda_tick`). `a9.py` é função livre de propósito: é conta sobre dados.
Também: `a9_incremental.py` (versões O(1) provadas equivalentes), `parametros.py`,
`risco.py`, `realizado.py`, `intencao.py`, `execucao.py`, `microestrutura.py`,
`perfil_volume.py`, `cursor_fita.py`, `recuperacao_fita.py`, `correlacao.py`,
`rastreador.py`, `porta_diario.py`.

**PODE importar:** `dataclasses`, `enum`, `typing`, `math` (stdlib pura).
**NÃO PODE importar:** nada que toque I/O — `psycopg2`, `rpyc`, `websockets`,
`asyncio`, `socket`, `threading`, `time`, `os`, `numpy`. E nada de
`aplicacao/`, `portas/`, `adaptadores/`, `infra/`.

**Por quê.** Se a regra precisar de relógio, rede ou disco para ser escrita
aqui, ela não é regra: é caso de uso. O teste `../../tests/test_arquitetura.py`
falha se alguém furar isso.

**Cuidado.** O zigzag do `estrategia.js` tinha defeito (`tend = 0`); foi
**corrigido** (`tend = 1`, 340 pernadas em 18/11) e `test_referencia_a9.py` trava
isso. Os defeitos que continuam preservados de propósito — `zonas_de()` sem teto
de largura e a ordem do `if/else` em zona estreita — estão em
`docs/arquitetura/GLOSSARIO.md` §B. Números medidos antes da correção vivem em
`docs/legado/`.
