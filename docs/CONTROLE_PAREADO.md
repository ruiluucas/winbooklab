# Controle pareado — absorção/exaustão vs acaso

**Data:** 21/11/2026 · **Semente:** 20261121 · **N=50** controles por evento
**Script:** `scripts/controle_pareado_microestrutura.py`

---

## O que este teste faz

Para cada disparo, sorteia 50 instantes do **mesmo dia e mesmo bucket de 30
min**, fora de ±180 s do evento, e mede o mesmo retorno direcional.

`alpha = media(evento) − media(controle)`. Se alpha > 0, o detector bateu o acaso.

Sem este controle, num dia que cai 2.891 pts, "vender depois de qualquer coisa"
rende 10 pts. Foi exatamente o que a calibração mediu e não sabia distinguir.

---

## Resultado consolidado

### ABSORÇÃO DE COMPRA (n=66)

| horizonte | evento | controle | **alpha** | t |
|---|---|---|---|---|
| 15 s | +5,6 | +2,4 | +3,2 | +1,03 |
| 30 s | +12,0 | +3,5 | +8,5 | +1,92 |
| **60 s** | +17,5 | +5,9 | **+11,6** | **+2,12** |
| 180 s | +2,0 | +13,2 | −11,2 | −0,93 |

**Sobrevive em 30 s e 60 s.** O t=2,12 em 60 s é o único resultado desta sessão
que cruza o limiar convencional com amostra razoável.

### ABSORÇÃO DE VENDA (n=108)

| horizonte | evento | controle | alpha | t |
|---|---|---|---|---|
| 15 s | +3,1 | +1,1 | +2,0 | +0,51 |
| 30 s | +9,9 | +3,2 | +6,7 | +1,39 |
| 60 s | +0,5 | +4,9 | −4,4 | −0,45 |
| 180 s | +2,5 | +9,4 | −7,0 | −0,56 |

`NÃO SOBREVIVE.` Inverte o sinal em 60 s e 180 s.

### EXAUSTÃO DE ALTA (n=11)

| horizonte | evento | controle | **alpha** | t |
|---|---|---|---|---|
| 15 s | +17,7 | +0,1 | +17,6 | +1,78 |
| **30 s** | +22,7 | +1,1 | **+21,7** | **+2,12** |
| **60 s** | +51,8 | −0,2 | **+52,1** | **+2,69** |
| 180 s | +45,0 | +13,1 | +31,9 | +0,66 |

Magnitude enorme e t alto — **mas n=11**. Cinco eventos carregam a média.

### EXAUSTÃO DE BAIXA (n=11)

| horizonte | evento | controle | alpha | t |
|---|---|---|---|---|
| 15 s | +9,5 | +0,8 | +8,7 | +0,92 |
| 30 s | +18,2 | −1,7 | +19,9 | +1,08 |
| 60 s | +6,4 | −4,6 | +10,9 | +0,32 |
| 180 s | +69,5 | −3,3 | +72,8 | +1,47 |

Positivo em todos os horizontes, **nenhum com t ≥ 2**. Não conclusivo.

---

## Recorte por Value Area — AQUI ESTÁ O ACHADO

### Absorção de compra — DENTRO da VA (n=53)

| horizonte | alpha | t |
|---|---|---|
| 15 s | +0,3 | +0,12 |
| 30 s | −0,1 | −0,03 |
| 60 s | +1,9 | +0,54 |
| 180 s | −4,3 | −0,35 |

**ZERO.** Dentro da Value Area o detector não acerta mais que o acaso.

### Absorção de compra — FORA da VA (n=13)

| horizonte | evento | controle | **alpha** | t |
|---|---|---|---|---|
| 15 s | +23,5 | +8,5 | +15,0 | +1,31 |
| **30 s** | +53,8 | +10,3 | **+43,5** | **+3,00** |
| **60 s** | +62,3 | +10,9 | **+51,4** | **+2,42** |
| 180 s | −12,3 | +26,7 | −39,0 | −1,15 |

**Todo o efeito vem do regime de ROMPIMENTO.** Fora da VA, alpha de +43,5 pts
em 30 s com t=3,00.

O mesmo padrão em absorção de venda fora da VA (n=27): +26,2 pts em 15 s
(t=2,57), +22,7 em 30 s (t=2,07).

Mecanismo plausível: fora da Value Area o preço está em descoberta. Uma
absorção ali significa que a iniciativa bateu em alguém grande — e o preço
volta com força. Dentro da VA é ruído de balanço.

### MAS: o resultado não é robusto — testei

`n=13`. Fui olhar o que sustenta a média:

```
evento 1: +110,0 pts   evento 4: +80,0 pts
evento 2:  +95,0 pts   evento 5: +75,0 pts
evento 3:  +85,0 pts
```

**Os 5 maiores valem +110, +95, +85, +80, +75.** A média de +43,5 é esses cinco.

Removendo os **3 maiores** (leave-3-out, n=10):

| horizonte | alpha (n=13) | alpha (n=10, sem os 3 maiores) | IC 95% |
|---|---|---|---|
| 30 s | +43,5 | **+25,5** | [−1,8; +52,9] → **cruza zero** |
| 60 s | +51,4 | **+29,1** | [−16,5; +74,7] → **cruza zero** |

**Três eventos derrubam a significância.** Isso é o mesmo padrão que matou o
+6,71 da etapa 9 — e é razão suficiente para NÃO tratar como achado.

Por dia, o n é ainda menor: 16/11 tem 5 eventos (alpha +10,3), 17/11 tem 2
(+59,6), 18/11 tem 6 (+65,8). Um dia com dois eventos não é amostra.

---

## Recorte por confluência (OFI + microprice)

### Absorção de compra com confluência (n=25)

| horizonte | alpha | t |
|---|---|---|
| 15 s | +4,6 | +0,76 |
| 30 s | +13,1 | +1,93 |
| 60 s | +9,8 | +1,07 |
| 180 s | +9,9 | +0,45 |

Melhora o alpha em 30 s (+8,5 → +13,1) mas **reduz n de 66 para 25** e o t não
passa de 1,93.

### Absorção de venda com confluência (n=15)

| horizonte | alpha | t |
|---|---|---|
| 15 s | +9,0 | +1,70 |
| 30 s | +10,0 | +1,10 |
| 60 s | −4,2 | −0,18 |
| **180 s** | **−70,7** | **−2,32** |

Vira **negativo forte** em 180 s. O filtro piora o resultado em vez de melhorar.

---

## Veredito

| hipótese | sobrevive ao controle? |
|---|---|
| Absorção de compra, **fora da VA**, 30-60 s | **NÃO ROBUSTO** — alpha cai para +25,5 e cruza zero sem 3 eventos |
| Absorção de compra, geral, 60 s | **FRACO** — t=2,12, é a média de dentro+fora |
| Absorção de compra **dentro da VA** | **NÃO** — zero |
| Absorção de venda | **NÃO** — inverte |
| Exaustão de alta | **INCONCLUSIVO** — sinal forte, n=11 |
| Exaustão de baixa | **INCONCLUSIVO** — t < 2 em tudo |
| Filtro de confluência | **NÃO AJUDA** — reduz n e piora a venda |

**Nenhum detector sobrevive ao controle de forma robusta.**

---

## O que impede tratar isso como edge

1. **n=13.** Absorção fora da VA ocorreu 13 vezes em 3 dias. t=3,00 com n=13 é
   frágil: um evento extremo move a média.
2. **3 dias de um único ativo.** Não generaliza.
3. **`flags_tick = 0` em tudo.** A absorção é detectada sobre lado INFERIDO.
   Se a inferência erra nos rompimentos (que é onde o book cruza mais), o
   efeito pode ser artefato.
4. **Custo.** +43,5 pts brutos com custo de 7,6–22,6 ainda sobra. Mas o
   intervalo de confiança com n=13 provavelmente cruza zero no cenário
   pessimista.
5. **`alpha` 180 s é negativo em todos os cortes.** O sinal não é de reversão
   duradoura — é um repique e volta.

---

## O próximo teste honesto

O achado é **"absorção fora da Value Area em rompimento"**, não "absorção".
Repetir com:

- ≥10 dias de coleta (n esperado: 40-50 eventos fora da VA);
- `flags_tick` preenchido (medir, não inferir);
- split treino/teste por dia.

Sem isso, tratar +43 pts como edge é o mesmo erro do +6,71 da etapa 9.

---

## Como reproduzir

```bash
cd ~/Projetos/winbooklab
env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \
    scripts/controle_pareado_microestrutura.py --dias 16,17,18 \
    --json /tmp/pareado.json
```
