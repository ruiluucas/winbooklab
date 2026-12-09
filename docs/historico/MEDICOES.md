# Medições datadas

Registro. Números aqui foram medidos **na data indicada, com a premissa da data**.
Não se reescrevem: se a premissa mudou, o número antigo continua válido como
registro do que se sabia. O documento vivo correspondente fica em
`docs/estrategia/` ou `docs/arquitetura/`.

## O que a medição dizia em 05/12/2026

- Custo round trip medido: **10,06 pts** (01/12/2026).
- Melhor gatilho sobrevivente (exaustão v2): **+2,65 pts**; lacuna **−7,41**.
- Refutados: os 4 mecanismos M1–M4, as etapas 7–13, absorção, sweep e
  meta-labeling. Sobreviveu **um** gatilho — e ele não paga o custo.
- "7 etapas refutadas" ≠ 7 hipóteses independentes: são 7 **mecanismos**
  distintos, vários rodados sobre o **mesmo dado e o mesmo desenho**.
- M1 (fade de agressão) passou no Holm com p=0,004 e **mesmo assim não é edge**:
  com 4 dias-cluster o IC95 encosta em zero (`[−6,72; −0,07]`); sem 19/11 vira
  `[−5,33; +0,01]` — cruza zero.

## Regra de método da trilha B (não é medição, mas nasceu de uma)

Testar muitas combinações **sempre** acha algo. Obrigatório antes de chamar algo
de achado: (1) definição congelada antes de olhar retorno; (2) contagem de testes
feitos; (3) correção Holm sabendo que passar nela não basta; (4) controle pareado
por horário + drift aleatório; (5) fora-da-amostra **por dia**, nunca por fração
do relógio (o vazamento de V1 custou uma rodada inteira).

## Custo de leitura (07/12/2026)

O recálculo do A9 é quadrático: `SessaoA9._recalcula()` refaz `zonas_de` +
`zigzag` + `_desvio` sobre `mids_dia` a cada mid novo — ~10 ms no fim da sessão,
165 s/sessão (dia 18). `zonas_de` custa 5,9× o zigzag. Versão incremental
equivalente: `dominio/a9_incremental.py`, 38× mais rápida no research. Otimizar?
meça o **fim** do dia.

## Tamanho de módulo (referência, não limite)

`coletor.py` tem ~1.193 linhas e só ~489 de código: os outros ~700 são
documentação de decisão, que é ativo. Alvo de leitura: 200–300 linhas por módulo,
40–50 por função; os limites **mecânicos** (`PLR0915`/`PLR0913`/`PLR0912`) estão
no `pyproject.toml` e o Ruff recusa acima deles.
