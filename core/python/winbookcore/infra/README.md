# infra/ — configuração e montagem

**O que é.** `config.py` (`Config.do_ambiente()`, lido **uma vez** e passado
adiante, via pydantic-settings), `wiring.py` (`montar()` — o *composition root*),
`diario_intencoes.py`, `revisao_intencoes.py` e `watchdog.py`.

**PODE importar:** qualquer coisa. É a camada mais externa.
**NÃO PODE ser importado por:** `dominio/`, `portas/`, `aplicacao/`,
`adaptadores/`. Só `main.py` (e os testes) conhecem `infra/`.

**Por quê.** É o único lugar que sabe "MT5", "Postgres" e "WebSocket" ao mesmo
tempo. Concentrar essa decisão em **um** arquivo é o que permite trocar uma peça
sem tocar na regra — e o que mantém `main.py` com ~170 linhas legíveis.

**Cuidado.** Não volte a ler `os.getenv` no topo dos módulos: isso esconde a
dependência e impede dois processos com portas diferentes (auditoria §V9).
`Config` é `frozen`; teste passa valores explícitos, sem `monkeypatch.setenv`.
