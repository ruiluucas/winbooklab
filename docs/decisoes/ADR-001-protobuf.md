# ADR-001 — Protobuf no canal core → app

**Data**: 09/12/2026 · **Status**: aceito

## Contexto

O canal WS leva o estado a 10 Hz. Debate: trocar JSON por Protobuf.

## Medição (antes de decidir)

Payload real de `montar_estado`, 5 amostras:

| | JSON | Protobuf |
|---|---:|---:|
| bytes por frame | 10.605 | 9.693 |
| serialize Python p50 | **209,65 µs** | 253,36 µs |
| parse Python p50 | 136,12 µs | **12,48 µs** |
| parse Node p50 | 0,0498 ms | 0,0512 ms |
| CPU de serialização | 0,22% de 1 core | — |

**A serialização em Python é 21% MAIS LENTA.** No Node, empate. O ganho de
parse (10,9×) só serve ao Python — não ao app.

## Decisão

**Adotado, mas não por performance.** O valor está no contrato:

- schema versionado; cliente recusa versão futura
- `optional` distingue `null` (não sei) de `0.0` (medido zero) — o JSON não distingue
- `Envelope.sequencia` torna gap de frame detectável; antes só `onclose`
- `oneof`: o tipo vai no wire, o leitor não adivinha

## Alternativas rejeitadas

| alternativa | por quê |
|---|---|
| continuar só com JSON | não tem contrato, nem versão, nem opcional-semântico |
| migrar por performance | a premissa é falsa: o produtor fica mais lento |
| trocar tudo de uma vez | cliente antigo quebraria; o codec é negociado por conexão (`?codec=`) |

## Consequências

- Dois codecs coexistem; `_distribui` separa por conexão.
- **Não otimizar isto por velocidade** — o eixo errado está documentado em
  `docs/arquitetura/PROTOBUF.md`.
- `volPorSegundo` em décimos: com `double` o Protobuf ficaria MAIOR que o JSON.
