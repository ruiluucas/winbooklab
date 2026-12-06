# HIPÓTESES — o que está em que estado, e por quê

Um resultado estatístico favorável **não** é uma descoberta de alpha. Este arquivo
existe para que ninguém confunda as duas coisas — nem o humano, nem o agente de IA
que retomar o projeto depois de uma pausa.

## Os sete estados

| estado | significa | quem decide |
|---|---|---|
| **não investigada** | hipótese escrita, nenhum experimento | — |
| **em investigação** | experimento em andamento | — |
| **refutada** | evidência contrária, com número | `HISTORICO` seção correspondente |
| **promissora** | evidência inicial favorável, **sem** os controles completos | exige nº de testes feitos |
| **não robusta** | resultado sensível a período, parâmetro ou amostra | IC/t por cluster; sem um dia |
| **validada fora da amostra** | sobreviveu aos critérios definidos ANTES | fora-da-amostra por dia |
| **candidata operacional** | venceu custo e condições reais de execução | custo medido + slippage |

**Só o último estado autoriza falar em estratégia.** Os anteriores são etapas.
Um item pode **cair** de estado (validada → não robusta) quando um controle novo
o derruba; nunca sobe sem teste novo.

## Onde tudo está hoje (05/12/2026)

| hipótese | estado | evidência | o que a derrubaria / derrubou |
|---|---|---|---|
| **M1** fade de agressão | **não robusta** | passou no Holm (p=0,004 < 0,0071), mas sinal **negativo** (−3,61) e IC95 `[−6,72;−0,07]` com só **4 dias-cluster**; sem 19/11 vira `[−5,33;+0,01]` — cruza zero | mais dias. 4 clusters não sustentam inferência |
| **M2** absorção | **refutada** | −0,75, p=0,133; **pior que placebo** (−4,38 dif); perde em 3 de 4 dias | — |
| **M3** continuação de fluxo | **refutada** | +0,58, IC `[−0,71;+1,91]` cruza zero; inverte entre dias (+2,41/−1,18) | — |
| **M4** reposição de book | **refutada** | sinal **inverte** com o horizonte: +3,79 → −8,50 → +2,89 (300t) | — |
| **exaustão (v2)** | **promissora, não operacional** | +2,65 pts, mas **t por cluster 1,32** contra crítico 3,18; por dia 6,73 · 0,22 · 10,17 · **−2,14**. Descontando o **meio spread por lado**, sobra **+0,15** (t 0,44) — **menos que o drift aleatório (+0,62)** | custo 10,06 → lacuna **−7,41**. E: **não dispara em produção** (0 de 3.711 avaliadas) |
| etapas 7–13 | **refutadas** | ver `HISTORICO §C.5` | — |
| absorção/sweep pareado | **refutada** | `METODO-E-BECOS §R1` | — |
| meta-labeling (V1) | **refutada** | precisão igual à taxa base em todas as configurações | — |

**Nenhuma hipótese chegou a "candidata operacional".** Não há alpha hoje.

## Por que "passou no Holm" não promove de estado

O Holm controla o erro **dentro da família de testes considerada**. Ele não corrige:

- **dependência entre observações** (39,2 % de acerto em 59 trades não é N
  independente; o correto é por cluster de dia);
- **fragilidade a um dia** (M1 sem 19/11 cruza zero; exaustão tem −2,14 num dia);
- **estabilidade temporal**;
- **viés de seleção** de experimentação repetida;
- **ausência de fora-da-amostra**.

M1 é o exemplo canônico: passou no Holm **e** não é edge. Os dois fatos coexistem.

## Regra para quem for experimentar

Antes de abrir um experimento novo:

1. Leia esta tabela inteira. **Não repita** o que está refutado com o mesmo
   desenho — se quiser reabrir, diga o que muda na configuração e por quê.
2. Congele a definição **antes** de olhar retorno (`HISTORICO §C.1` é o modelo).
3. Registre **quantos testes** foram feitos, não só o melhor resultado.
4. Controle pareado por horário + drift aleatório + recorte por dia.
5. Fora-da-amostra **por dia**, nunca por fração do relógio (vazamento de V1).

**Conhecimento negativo é resultado.** O fracasso não é "sete mecanismos sem
alpha" — é esconder isso, reinterpretar como sucesso, ou continuar mexendo em
parâmetro até aparecer lucro.
