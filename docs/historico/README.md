# HISTÓRICO — o que foi aprendido, com data

Carregue este diretório **só quando a tarefa exige**. Nada aqui é instrução
operacional: é registro. Se divergir de `docs/arquitetura/` ou
`docs/estrategia/`, o documento vivo vence.

| arquivo | o quê |
|---|---|
| `ARQUITETURA-DEFEITOS.md` | bug log do core: dono de recurso, cobertura, risco diário, dívida de contrato |
| `MEDICOES.md` | números medidos em data, incluindo os que já mudaram (custo 7,5 → componentes atuais) |

## Os números que você precisa saber sem ler nada

- **Custo round trip atual: `dominio/parametros.py`** (spread + emol + corretagem +
  slippage). Escrever o total como literal é proibido; cite os componentes.
- Melhor gatilho sobrevivente: exaustão v2, **abaixo** do custo. Nenhuma
  hipótese chegou a "candidata operacional" (`docs/estrategia/HIPOTESES.md`).
