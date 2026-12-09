# WinBookLab — índice

Laboratório quantitativo para pesquisa de estratégias no mini-índice (WIN, B3).

**Este arquivo é curto de propósito.** Ele aponta; não explica. Explicação
mora no documento certo, e só se carrega o que a tarefa precisa.

## Regras que valem sempre

Estão em `AGENTS.md` — contrato de custo, travas de execução, convenções de
teste e o que nunca se faz. Leia antes de mexer em qualquer coisa.

## Por onde começar

| Se você vai… | Leia |
|---|---|
| entender o sistema | `docs/arquitetura/ARQUITETURA.md` |
| mexer na captura | `docs/arquitetura/ARQUITETURA.md` §captura e `docs/reestruturacao/PLANO-MESTRE.md` |
| mexer no canal WS | `docs/arquitetura/PROTOBUF.md` |
| rodar/pesquisar estratégia | `docs/estrategia/HARNESS.md` |
| saber o que foi testado e rejeitado | `docs/estrategia/REJEITADAS.md` |
| declarar um resultado | `docs/estrategia/RESEARCH.md` (protocolo e limiar deflacionado) |
| operar/capturar no dia a dia | `docs/operacao/ROTINA.md` |
| entender uma decisão passada | `docs/decisoes/` |
| bug log e medições datadas | `docs/historico/` (só quando a tarefa pedir) |
| contexto histórico | `docs/legado/` (imutável) |

## Estado atual (09/12/2026)

- **Coleta**: `wbl-core` em modo puro (`WBL_ESTRATEGIA=nenhuma`), com
  política de sessão B3 aplicada.
- **Estratégia**: nenhuma aprovada. 11 famílias medidas e rejeitadas,
  registradas em `research/experimentos/journal.jsonl`.
- **Dado**: 2 pregões no banco. O mínimo para inferência é 20; para
  detectar +0,10R são ~400.
- **Testes**: 1.327 passando.

## Estrutura

```
AGENTS.md              regras fundamentais e índice
docs/arquitetura/      como o sistema é feito (e por quê)
docs/estrategia/       hipóteses, harness, protocolo, rejeições
docs/operacao/         rotina diária, manutenção
docs/decisoes/         ADRs — decisão, alternativas, por quê
docs/historico/        bug log e medições datadas — fora do contexto do dia a dia
docs/legado/           histórico imutável, não se edita
docs/reestruturacao/   plano-mestre da reestruturação de 09/12/2026
```
