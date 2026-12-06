# DOCUMENTAÇÃO DE ARQUITETURA

**O que governa este diretório:** *como o sistema é construído e opera.*
Nenhum documento aqui depende de uma estratégia específica. Se a A9 for
jogada no lixo amanhã, tudo neste diretório continua verdadeiro.

**O que NÃO pertence aqui:** resultado de estratégia, alpha, tese de pesquisa,
número de retorno. Isso mora em `docs/estrategia/`.

## Os documentos

| documento | responde |
|---|---|
| `ARQUITETURA.md` | Fluxo de dados, deployment, camadas, latência, contrato com o app. |
| `GLOSSARIO.md` | Vocabulário do domínio **com definição numérica** — dado de mercado, estrutura de preço, infraestrutura. |
| `BOOKMAP.md` | Como ler o bookmap: resolução, agressão estimada, D−1. |
| `AUDITORIAS.md` | O que foi auditado, o que continua aberto, o que já fechou. |
| `AUDITORIA-DADOS-04DEZ.md` | Auditoria datada de um dia de captura. Registro com adendo autocorretivo — **não** é estado atual. |

## Fora deste diretório, mas também de arquitetura

| onde | o quê |
|---|---|
| `AGENTS.md` (raiz) | Mapa do repo, invariantes inegociáveis, onde fica o quê, como rodar e testar. |
| `README.md` (raiz) | O que é o projeto e como subir o stack. |
| `core/README.md` | O `core`: Docker, testes, contrato do WebSocket, cadeados de ordem real. |
| `core/python/winbookcore/*/README.md` | O papel de cada camada hexagonal. |
| `docs/DECISOES.md` | ADRs. Mistura arquitetura e estratégia por natureza — cada ADR diz qual é. |
| `bridge/`, `scripts/` | Código operacional; a documentação está no próprio arquivo. |

## A regra que evita o erro de hoje

Um fato que pode **mudar quando a estratégia muda** é de estratégia, mesmo
que pareça técnico. Exemplos medidos nesta base:

- **custo do round trip** — 10,06 pts. Parece constante de infraestrutura,
  mas é premissa de execução da estratégia: mudou de 7,5 para 10,06 e
  invalidou comparações. Vive em `docs/estrategia/RESEARCH.md`, e a **fonte
  do código** é `dominio/parametros.py` (uma só).
- **zigzag com ou sem o defeito do JS** — parece detalhe de implementação, mas
  define qual estratégia foi medida. Vive em `docs/estrategia/`.
- **lote de gravação (`LOTE_SEG`)** — este **é** de arquitetura: a decisão é
  sobre durabilidade do dado, não sobre alpha. Fica aqui e em `AGENTS.md`.

O teste que decide: **"se a estratégia mudar, esta frase deixa de ser
verdade?"** Se sim, é estratégia.
