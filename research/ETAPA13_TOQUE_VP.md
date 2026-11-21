# ETAPA 13 — Toque no VP móvel

**Data:** 20/11/2026 · **Hipótese:** Rui · **Dados:** 3 dias, 77 toques

---

## A hipótese

> "O preço está respeitando muito essas marcas. Focar só em operações que
> estejam batendo nessas linhas, principalmente no VP. Verificar a média móvel,
> se está muito inclinada, e o book se está muito cheio naquela região."

Essa é a primeira hipótese da sessão que vem de **observação do gráfico novo**
(perfil desenvolvido), e não de intuição sobre fluxo.

---

## O que foi medido antes de qualquer filtro

**O toque é evento raro, não o dia inteiro.** Isso surpreendeu:

| dia | distância média ao POC | ≤15 pts | ≤30 pts |
|---|---|---|---|
| 16/11 | 447 pts | **3%** do dia | 6% |
| 17/11 | 757 pts | **3%** | 6% |
| 18/11 | 406 pts | **5%** | 8% |

O POC fica parado 20-29 min no mesmo nível, mas o **preço passa longe dele** quase
sempre. O encontro é o evento. A leitura do Rui de "está respeitando" é compatível
com isso: ele está vendo os encontros, que são raros.

---

## Resultado

Toques detectados com histerese (≤15 pts vindo de >40 pts): **77** (29/19/29).

| variante | n | h60 | **h120** | h180 |
|---|---|---|---|---|
| **V0 toque puro** | 77 | +5,33 | **+20,67** | +1,26 |
| V1 + inclinação alinhada | 17 | −7,69 | **−19,20** | −35,40 |
| V2 + book oposto ≤1,0 | 6 | −52,47 | **−78,78** | −77,99 |
| V3 + book oposto ≤0,8 | 4 | −62,05 | −74,00 | −60,10 |
| V4 + agressão ≥1,5× | 5 | +16,37 | −21,32 | −73,10 |

**Todo filtro de contexto piorou o resultado.**

### Por que — e não é ruído simples

Duas explicações, ambas concretas:

1. **n colapsa.** 77 → 17 → 6 → 4. Com n=4, "−78,78" é a média de quatro casos.
   Não mede efeito, mede quatro eventos.

2. **O filtro de inclinação seleciona o oposto do pretendido.** Se o preço bate no
   POC vindo de cima **com inclinação de alta**, ele rompeu a linha — não a
   respeitou. A condição "inclinação alinhada ao lado do sinal" captura
   rompimento, não rejeição.

---

## Por dia: o toque puro não sobrevive

| dia | h120 | h180 | h300 |
|---|---|---|---|
| 16/11 | **−13,65** | −8,39 | −4,34 |
| 17/11 | +32,58 | −2,83 | −5,57 |
| 18/11 | **+47,91** | +26,73 | +30,91 |
| **agregado** | **+20,30** | +5,45 | +7,38 |

**O dia 16 inverte o sinal.** O +20,30 agregado é o dia 18 puxando a média.

---

## Veredito

`NÃO CONCLUSIVO — a hipótese não foi testada, a amostra não permitiu.`

77 toques em 3 dias, com um dia invertendo, não sustenta nem confirma nem refuta.
O que se pode dizer:

- O toque no POC é **raro** (3-5% do dia) e mensurável — a detecção funciona.
- O retorno agregado em h120 é positivo e de magnitude interessante (+20,67).
- **Não sobrevive por dia** e os filtros de contexto não ajudam com este n.

---

## O que seria necessário

| requisito | valor | temos |
|---|---|---|
| toques para interpretar | ≥200 | 77 |
| dias para IC por cluster | ≥6 | 3 |
| filtros testáveis | n≥30 por variante | 4-17 |

**Coleta com VP móvel ativo** e recontagem. O detector já está implementado e
roda em segundos sobre o JSON exportado.

---

## Como reproduzir

```bash
cd ~/Projetos/winbooklab
env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python research/etapa13_toque_vp.py
```
