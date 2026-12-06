# DOCUMENTAÇÃO DE ESTRATÉGIA

**O que governa este diretório:** *o que foi testado, o que foi medido, o que
sobrou de pé.* Tudo aqui depende de uma tese específica e envelhece quando ela
muda.

**O que NÃO pertence aqui:** como o sistema é construído. Isso mora em
`docs/arquitetura/`.

## Estado da pesquisa, em uma linha

**A9 REPROVADA.** Nenhum gatilho testado paga o custo de 10,06 pts de round
trip. O melhor alpha medido (exaustão) é **+2,65 pts** contra **10,06** de
custo. Sete famílias de hipótese refutadas, uma não robusta.

**Isso não é fracasso — é conhecimento negativo com número.** O fracasso seria
esconder, reinterpretar como sucesso, ou mexer em parâmetro até aparecer lucro.

## Os documentos

| documento | responde |
|---|---|
| `HIPOTESES.md` | **A fonte do estado de hipótese.** Sete estados, de "não investigada" a "candidata operacional". Quando houver divergência com outro documento, este vence. |
| `RESEARCH.md` | Protocolo de pesquisa: os oito princípios invioláveis, como se evita otimizar até a curva ficar bonita, calibragem de custo. |
| `ETAPAS.md` | O que cada etapa investigou → o que mediu → veredito. Etapa sem conclusão = inconclusiva. |
| `HISTORICO-DE-RESULTADOS.md` | Tudo que foi medido, com **data e condição**. É registro: os números foram medidos contra o custo vigente **à época** e não se reescrevem. |
| `METODO-E-BECOS.md` | A doutrina de método: pareamento, controle, os becos que já custaram tempo. |
| `DOUTRINA.md` | Limites da fonte de dados e o que ela não permite concluir. |
| `ESTADO.md` | Snapshot de leitura rápida. **Deriva de `HIPOTESES.md`** — se divergirem, o HIPOTESES está certo. |
| `HARNESS.md` | O harness de pesquisa em `research/wbl_research/`. |

Código de pesquisa fica em `research/` (harness) e `scripts/` (medição).
Resultado medido de pesquisa encerrada fica em `docs/legado/`.

## A regra que evita o erro de hoje

**Número histórico não se reescreve.** Aquelas medições foram feitas contra o
custo vigente à época, menor que os 10,06 pts de hoje. Trocar o valor nos
textos antigos apagaria a base do resultado — o número pertence ao registro.

O que **não** pode existir é documento novo afirmando o valor antigo como se
fosse o de hoje. Essa é a diferença entre *registro* e *instrução*, e foi ela
que produziu os achados E1/E2.

## O que está aberto

- **A1** — o relatório que sustenta o veredito da A9 nunca foi republicado com
  o custo real. A reprovação **não cai** com 10,06 (a expectância é
  −0,2714 R/op), mas "não paga 7,5" é inferência, não medição.
- **A9 não é candidata operacional.** Está reprovada com o custo real.
