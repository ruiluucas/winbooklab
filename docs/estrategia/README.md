# DOCUMENTAÇÃO DE ESTRATÉGIA

**O que governa este diretório:** *o que foi testado, o que foi medido, o que
sobrou de pé.* Tudo aqui depende de uma tese e envelhece quando ela muda.

**O que NÃO pertence aqui:** como o sistema é construído (`docs/arquitetura/`) nem
o registro datado (`docs/historico/` — só consultar quando a tarefa pedir).

## Estado, em uma linha

**A9 REPROVADA.** Nenhum gatilho testado paga o custo do round trip (fonte única:
`dominio/parametros.py`). O melhor alpha medido (exaustão) fica **abaixo** do custo.
**Conhecimento negativo com número** — o fracasso seria esconder isso.

O estado por hipótese, e o que a derrubaria, está em `HIPOTESES.md`. A contagem de
famílias testadas está em `REJEITADAS.md` — **é ela que vale**, não uma frase de
resumo.

## Os documentos

| documento | responde |
|---|---|
| `HIPOTESES.md` | **A fonte do estado de hipótese.** Sete estados, de "não investigada" a "candidata operacional". Divergiu de outro documento: este vence. |
| `REJEITADAS.md` | O que foi refutado, quantas tentativas, e o limiar deflacionado. Append-only. |
| `RESEARCH.md` | Protocolo: os princípios invioláveis e como se evita otimizar até a curva ficar bonita. |
| `METODO-E-BECOS.md` | A doutrina de método: pareamento, controle, os becos que já custaram tempo. |
| `DOUTRINA.md` | Limites da fonte de dados e o que ela não permite concluir. |
| `ESTADO.md` | Snapshot de leitura rápida. **Deriva de `HIPOTESES.md`.** |
| `HARNESS.md` | O harness de pesquisa em `research/wbl_research/`. |
| `MECANICA-EXAUSTAO.md` | Como o mecanismo de exaustão foi definido (definição que não se reescreve). |

## Onde foi parar o registro

| antes | agora |
|---|---|
| `ETAPAS.md` | `docs/historico/ETAPAS.md` |
| `HISTORICO-DE-RESULTADOS.md` | `docs/historico/HISTORICO-DE-RESULTADOS.md` |
| `PLANO-DEMO-EXAUSTAO.md` | `docs/historico/PLANO-DEMO-EXAUSTAO.md` |

Movidos em 09/12 porque são **registro**, não instrução: números medidos contra o
custo vigente à época, que não se reescrevem. O que **não** pode existir é documento
novo afirmando o valor antigo como se fosse o de hoje — foi essa diferença entre
*registro* e *instrução* que produziu os achados E1/E2.

Código de pesquisa fica em `research/` (harness) e `scripts/` (medição). Resultado
de pesquisa encerrada fica em `docs/legado/`.

## O que está aberto

- **A1** — o relatório que sustenta o veredito da A9 nunca foi republicado com o
  custo real. A reprovação **não cai** com o custo de hoje (expectância
  −0,2714 R/op), mas "não paga 7,5" é inferência, não medição.
- **A9 não é candidata operacional.**
